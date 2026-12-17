"""Input records: CSV rows in, typed objects out. Pure stdlib.

Flyer CSV columns (header row required):

    chain, sku, description, flyer_price, regular_price,
    flyer_start, flyer_end, store_scope

    chain        the retail chain whose book this is; rows are
                 grouped by it
    sku          the product's own identifier, as written on
                 the shelf and in the till file
    flyer_price  the advertised price in force from flyer_start
                 to flyer_end, both days included
    regular_price
                 the everyday price outside the flyer window;
                 recorded for context, never used as the price
                 in force inside a window
    store_scope  the stores the flyer row covers: "all" or
                 blank for every store in the chain, otherwise
                 store names separated by ";", for example
                 "Laval; Longueuil". A capture or till record
                 at a store outside the scope has no flyer
                 price in force and is not checked.

Shelf captures CSV columns (header row required):

    chain, capture_id, store, sku, shelf_price, capture_date,
    photo_ref

    shelf_price  the price on the shelf-edge tag the capture
                 read, as a number
    photo_ref    the reference of the photograph the capture
                 came from; v1 reads the row, never the photo

Till records CSV columns (header row required):

    chain, store, sku, till_date, till_price

    till_price   the price the till actually charged for the
                 item on that record

Claims CSV columns (header row required, the file itself is
optional):

    chain, claim_id, store, sku, claim_date, amount, status

    amount       the amount paid out under the scanning code
                 on that claim, as recorded
    status       as recorded by the chain (for example paid,
                 open, denied); any value is kept as written.
                 Only a claim whose status reads "paid" can be
                 flagged as paid without a proven cause.

The flyer price in force on a date, for a store and a sku, is
the flyer price of the row whose window covers the date (both
boundary days included) and whose scope covers the store.
When two rows for the same sku cover the same date and store,
the row with the later flyer_start governs. When no row
covers, there is no price in force: the record that needed it
is not checked, never judged against the regular price.

No-invention rule: a field the input leaves blank stays None
or empty on the record. Analysis never fills a gap with an
assumed value: a capture outside every flyer window is not
checked, never flagged, and a claim on a day the records do
not cover is listed as not checked, never accused.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

FLYER_COLUMNS = [
    "chain", "sku", "description", "flyer_price",
    "regular_price", "flyer_start", "flyer_end", "store_scope",
]

CAPTURE_COLUMNS = [
    "chain", "capture_id", "store", "sku", "shelf_price",
    "capture_date", "photo_ref",
]

TILL_COLUMNS = [
    "chain", "store", "sku", "till_date", "till_price",
]

CLAIM_COLUMNS = [
    "chain", "claim_id", "store", "sku", "claim_date",
    "amount", "status",
]


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _number_or_none(value: str | None) -> float | None:
    raw = _clean(value).replace("$", "").replace(",", "")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _money_or_none(value: str | None) -> float | None:
    number = _number_or_none(value)
    return round(number, 2) if number is not None else None


def _date_or_none(value: str | None) -> date | None:
    raw = _clean(value)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def parse_scope(raw: str | None) -> list[str]:
    """Store names a flyer row covers, lower-cased, in the
    order written. An empty list means every store ("all" or
    blank in the file)."""
    text = _clean(raw)
    if not text or text.lower() == "all":
        return []
    return [part.strip().lower() for part in text.split(";")
            if part.strip()]


@dataclass
class FlyerRow:
    chain: str
    sku: str
    source_row: int  # 1-based data row in the source file
    description: str = ""
    flyer_price: float | None = None
    regular_price: float | None = None
    flyer_start: date | None = None
    flyer_end: date | None = None
    scope: list[str] = field(default_factory=list)

    def covers(self, store: str, on_date: date | None) -> bool:
        """True when this row's window covers the date (both
        boundary days included) and its scope covers the
        store."""
        if on_date is None or self.flyer_start is None \
                or self.flyer_end is None:
            return False
        if not (self.flyer_start <= on_date <= self.flyer_end):
            return False
        if self.scope and store.strip().lower() not in self.scope:
            return False
        return True


@dataclass
class Capture:
    chain: str
    capture_id: str
    source_row: int
    store: str = ""
    sku: str = ""
    shelf_price: float | None = None
    capture_date: date | None = None
    photo_ref: str = ""


@dataclass
class TillRecord:
    chain: str
    source_row: int
    store: str = ""
    sku: str = ""
    till_date: date | None = None
    till_price: float | None = None


@dataclass
class ClaimRecord:
    chain: str
    claim_id: str
    source_row: int
    store: str = ""
    sku: str = ""
    claim_date: date | None = None
    amount: float | None = None
    status: str = ""  # as recorded, lower-cased

    @property
    def paid(self) -> bool:
        return self.status == "paid"


def flyer_from_row(row: dict, source_row: int) -> FlyerRow:
    return FlyerRow(
        chain=_clean(row.get("chain")),
        sku=_clean(row.get("sku")),
        source_row=source_row,
        description=_clean(row.get("description")),
        flyer_price=_money_or_none(row.get("flyer_price")),
        regular_price=_money_or_none(row.get("regular_price")),
        flyer_start=_date_or_none(row.get("flyer_start")),
        flyer_end=_date_or_none(row.get("flyer_end")),
        scope=parse_scope(row.get("store_scope")),
    )


def capture_from_row(row: dict, source_row: int) -> Capture:
    return Capture(
        chain=_clean(row.get("chain")),
        capture_id=_clean(row.get("capture_id")),
        source_row=source_row,
        store=_clean(row.get("store")),
        sku=_clean(row.get("sku")),
        shelf_price=_money_or_none(row.get("shelf_price")),
        capture_date=_date_or_none(row.get("capture_date")),
        photo_ref=_clean(row.get("photo_ref")),
    )


def till_from_row(row: dict, source_row: int) -> TillRecord:
    return TillRecord(
        chain=_clean(row.get("chain")),
        source_row=source_row,
        store=_clean(row.get("store")),
        sku=_clean(row.get("sku")),
        till_date=_date_or_none(row.get("till_date")),
        till_price=_money_or_none(row.get("till_price")),
    )


def claim_from_row(row: dict, source_row: int) -> ClaimRecord:
    return ClaimRecord(
        chain=_clean(row.get("chain")),
        claim_id=_clean(row.get("claim_id")),
        source_row=source_row,
        store=_clean(row.get("store")),
        sku=_clean(row.get("sku")),
        claim_date=_date_or_none(row.get("claim_date")),
        amount=_money_or_none(row.get("amount")),
        status=_clean(row.get("status")).lower(),
    )


def _load_csv(path: Path, required: list[str], factory):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in required
                   if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"{path.name}: missing required column(s): "
                f"{', '.join(missing)}")
        return [factory(row, i + 1)
                for i, row in enumerate(reader) if any(row.values())]


def load_flyer(path: Path) -> list[FlyerRow]:
    return _load_csv(path, FLYER_COLUMNS, flyer_from_row)


def load_captures(path: Path) -> list[Capture]:
    return _load_csv(path, CAPTURE_COLUMNS, capture_from_row)


def load_till_records(path: Path) -> list[TillRecord]:
    return _load_csv(path, TILL_COLUMNS, till_from_row)


def load_claims(path: Path) -> list[ClaimRecord]:
    return _load_csv(path, CLAIM_COLUMNS, claim_from_row)


class FlyerIndex:
    """The flyer rows of one chain, by sku, answering the one
    question every check asks: what price was in force at this
    store, for this sku, on this date?"""

    def __init__(self, rows: list[FlyerRow]):
        self.rows = list(rows)
        self._by_sku: dict[str, list[FlyerRow]] = {}
        for row in self.rows:
            self._by_sku.setdefault(row.sku, []).append(row)

    def skus(self) -> list[str]:
        return sorted(self._by_sku)

    def row_in_force(self, store: str, sku: str,
                     on_date: date | None) -> FlyerRow | None:
        """The governing flyer row, or None when no row covers
        the store and date: there is then no price in force
        and the record needing it is not checked. When two
        rows cover, the later flyer_start governs."""
        covering = [row for row in self._by_sku.get(sku, [])
                    if row.covers(store, on_date)]
        if not covering:
            return None
        covering.sort(key=lambda row: row.flyer_start
                      or date.min)
        return covering[-1]

    def price_in_force(self, store: str, sku: str,
                       on_date: date | None) -> float | None:
        row = self.row_in_force(store, sku, on_date)
        return row.flyer_price if row is not None else None
