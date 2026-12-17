"""Price-accuracy engine: a flyer, shelf captures, till
records and claims in, flags, claim matches, cures and chase
stages out.

The five checks, each flag carrying its store and sku:

  1. tag_mismatch: a shelf capture whose tag price differs
     from the flyer price in force at that store on the
     capture date. The tag was never changed, or changed
     wrong; the evidence states which way and by how much.
  2. till_overcharge: a till record whose charged price is
     above the flyer price in force that day. The flag is the
     difference: dollars a shopper was overcharged, proven
     from the chain's own flyer and till records.
  3. till_undercharge: a till record below the flyer price in
     force. The chain is leaking margin. These dollars are
     totalled on their own line, never mixed into the
     overcharge or claim dollars.
  4. claim_without_cause: a claim recorded as paid on a store
     and sku whose records for the claim date show captures
     or till records and no mismatch in any of them. Flagged
     for human review, never accused: the register states
     what the records show and stops there.
  5. open_exposure: a proven till overcharge that no claim
     recorded for the same store and sku answers inside the
     claim window (CLAIM_WINDOW_DAYS from the overcharge
     date). The dollars are the overcharge's own dollars,
     reported as exposure still open, never added to the
     overcharge total a second time.

Correction proof: a tag flag is cured only when a later
capture at the same store, for the same sku, shows the tag at
the flyer price in force on that later date. A till flag
(overcharge or undercharge) is cured only when a later till
record at the same store, for the same sku, charges the
flyer price in force on that later date. A later record
outside every flyer window proves nothing and cures nothing.

Claim log: a claim is matched to its proven mismatch when a
till overcharge for the same store and sku falls inside the
claim window ending on the claim date, or when a tag
mismatch stands at the same store and sku on the claim date
itself. A paid claim with no match and no records on its
date is not checked. A paid claim with no match and records
that show no mismatch is check 4.

No-invention discipline: a record the flyer cannot price is
reported as not checked, never flagged. A capture or till
record outside every flyer window for its sku, a capture at
a store the flyer row's scope excludes, a record with no
price or no date: each lands in the not-checked list with
its reason, and a human reviews that list before any
correction or claim response is approved.

Chase staging counts from the date an item opened (the
capture date for a tag flag, the overcharge date for an
exposure): under CHASE_REMINDER_DAYS the item sits inside
the correction window and is not chased; from there to
CHASE_ESCALATION_DAYS minus one is stage 1, reminder; from
CHASE_ESCALATION_DAYS on is stage 2, escalation. Chased
items are the uncured tag mismatches and the open exposures,
grouped per store. Cured items and undercharges are not
chased: the undercharge line belongs to head office, not to
a store chase.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .model import (Capture, ClaimRecord, FlyerIndex, FlyerRow,
                    TillRecord)

CENT = 0.005  # half a cent: below this, prices read as equal
CLAIM_WINDOW_DAYS = 30
CHASE_REMINDER_DAYS = 5
CHASE_ESCALATION_DAYS = 10

CHECK_LABELS = {
    "tag_mismatch": "Shelf tag differs from the flyer price in force",
    "till_overcharge": "Till charged above the flyer price in force",
    "till_undercharge": "Till charged below the flyer price in force (margin leaking)",
    "claim_without_cause": "Claim paid with no mismatch in the records for that day",
    "open_exposure": "Proven overcharge with no claim inside the claim window",
}

CHECK_ORDER = [
    "tag_mismatch", "till_overcharge", "till_undercharge",
    "claim_without_cause", "open_exposure",
]


@dataclass
class Flag:
    store: str
    sku: str
    check_type: str
    opened: date | None  # the date the mismatch stands on
    dollars: float | None
    evidence: str
    cured: bool = False
    cure_evidence: str = ""
    capture: Capture | None = None
    till: TillRecord | None = None
    claim: ClaimRecord | None = None

    @property
    def label(self) -> str:
        return CHECK_LABELS[self.check_type]

    def days_open(self, today: date) -> int | None:
        if self.opened is None:
            return None
        return (today - self.opened).days

    def chase_stage(self, today: date) -> tuple[int, str] | None:
        """(stage, label) when the item is due a chase, else
        None: cured, not a chased check type, or still inside
        the correction window."""
        if self.cured:
            return None
        if self.check_type not in ("tag_mismatch", "open_exposure"):
            return None
        days = self.days_open(today)
        if days is None or days < CHASE_REMINDER_DAYS:
            return None
        if days < CHASE_ESCALATION_DAYS:
            return 1, "reminder"
        return 2, "escalation"


@dataclass
class NotChecked:
    subject: str  # capture id, store/sku line or claim id
    check: str  # the check that could not judge
    reason: str


@dataclass
class ClaimMatch:
    """One claim record, and the proven mismatch behind it
    when one exists."""
    claim: ClaimRecord
    flag: Flag | None = None  # the mismatch the claim answers

    @property
    def matched(self) -> bool:
        return self.flag is not None


@dataclass
class ChainReport:
    chain: str
    flyer: list[FlyerRow]
    captures: list[Capture]
    till_records: list[TillRecord]
    claim_records: list[ClaimRecord]
    flags: list[Flag] = field(default_factory=list)
    not_checked: list[NotChecked] = field(default_factory=list)
    claim_matches: list[ClaimMatch] = field(default_factory=list)

    def flags_of(self, check_type: str) -> list[Flag]:
        return [f for f in self.flags if f.check_type == check_type]

    def stores_watched(self) -> list[str]:
        stores = {c.store for c in self.captures if c.store}
        stores |= {t.store for t in self.till_records if t.store}
        stores |= {c.store for c in self.claim_records if c.store}
        return sorted(stores)

    def skus_watched(self) -> list[str]:
        return sorted({row.sku for row in self.flyer if row.sku})

    def overcharge_dollars(self) -> float:
        """Proven overcharges only: check 2. Exposure dollars
        are these same dollars on the unclaimed subset and are
        never added here a second time."""
        return round(sum(f.dollars for f in
                         self.flags_of("till_overcharge")
                         if f.dollars is not None), 2)

    def margin_leaked_dollars(self) -> float:
        """Undercharges, totalled apart from every claim and
        overcharge figure."""
        return round(sum(f.dollars for f in
                         self.flags_of("till_undercharge")
                         if f.dollars is not None), 2)

    def exposure_dollars(self) -> float:
        return round(sum(f.dollars for f in
                         self.flags_of("open_exposure")
                         if f.dollars is not None), 2)

    def claims_paid_dollars(self) -> float:
        return round(sum(c.amount for c in self.claim_records
                         if c.paid and c.amount is not None), 2)

    def matched_claims(self) -> list[ClaimMatch]:
        return [m for m in self.claim_matches if m.matched]

    def cures_confirmed(self) -> list[Flag]:
        return [f for f in self.flags if f.cured]

    def counts_by_type(self) -> list[tuple[str, int, float]]:
        rows = []
        for check_type in CHECK_ORDER:
            flags = self.flags_of(check_type)
            if flags:
                rows.append((check_type, len(flags), round(
                    sum(f.dollars for f in flags
                        if f.dollars is not None), 2)))
        return rows

    def chase_due(self, today: date) -> list[tuple[str, Flag, int, str, int]]:
        """(store, flag, stage, stage label, days open) for
        every item due a chase, grouped by store then oldest
        first."""
        due = []
        for flag in self.flags:
            stage = flag.chase_stage(today)
            if stage is not None:
                due.append((flag.store, flag, stage[0], stage[1],
                            flag.days_open(today) or 0))
        due.sort(key=lambda row: (row[0], -row[4]))
        return due


def _money(value: float | None) -> str:
    return f"${value:,.2f}" if value is not None else "unknown"


def _same(store_a: str, store_b: str) -> bool:
    return store_a.strip().lower() == store_b.strip().lower()


def analyze_chain(chain: str, flyer_rows: list[FlyerRow],
                  captures: list[Capture],
                  till_records: list[TillRecord],
                  claim_records: list[ClaimRecord],
                  today: date) -> ChainReport:
    report = ChainReport(chain=chain, flyer=list(flyer_rows),
                         captures=list(captures),
                         till_records=list(till_records),
                         claim_records=list(claim_records))
    index = FlyerIndex(report.flyer)
    _check_captures(report, index)
    _check_till(report, index)
    _prove_cures(report, index)
    _match_claims(report, index)
    _open_exposures(report)
    return report


def _check_captures(report: ChainReport, index: FlyerIndex) -> None:
    for capture in report.captures:
        subject = capture.capture_id or f"capture row {capture.source_row}"
        if capture.capture_date is None or capture.shelf_price is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="tag_mismatch",
                reason="the capture states no date or no shelf "
                       "price; the tag cannot be judged"))
            continue
        row = index.row_in_force(capture.store, capture.sku,
                                 capture.capture_date)
        if row is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="tag_mismatch",
                reason=(f"no flyer price in force at "
                        f"{capture.store or 'an unnamed store'} "
                        f"for {capture.sku} on "
                        f"{capture.capture_date.isoformat()}: the "
                        f"date sits outside every flyer window "
                        f"for the sku, or the flyer scope does "
                        f"not cover the store; the tag is not "
                        f"judged against the regular price")))
            continue
        if row.flyer_price is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="tag_mismatch",
                reason="the flyer row in force states no flyer "
                       "price; the tag cannot be judged"))
            continue
        difference = round(capture.shelf_price - row.flyer_price, 2)
        if abs(difference) > CENT:
            direction = "above" if difference > 0 else "below"
            report.flags.append(Flag(
                store=capture.store, sku=capture.sku,
                check_type="tag_mismatch",
                opened=capture.capture_date,
                dollars=round(abs(difference), 2),
                capture=capture,
                evidence=(
                    f"capture {capture.capture_id} at "
                    f"{capture.store} on "
                    f"{capture.capture_date.isoformat()} reads "
                    f"the tag at {_money(capture.shelf_price)} "
                    f"against a flyer price in force of "
                    f"{_money(row.flyer_price)}: the tag stands "
                    f"{_money(abs(difference))} {direction} the "
                    f"flyer price (photo "
                    f"{capture.photo_ref or 'no reference'})")))


def _check_till(report: ChainReport, index: FlyerIndex) -> None:
    for record in report.till_records:
        subject = (f"till {record.store}/{record.sku} "
                   f"row {record.source_row}")
        if record.till_date is None or record.till_price is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="till price",
                reason="the till record states no date or no "
                       "price charged; the charge cannot be "
                       "judged"))
            continue
        row = index.row_in_force(record.store, record.sku,
                                 record.till_date)
        if row is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="till price",
                reason=(f"no flyer price in force at "
                        f"{record.store or 'an unnamed store'} "
                        f"for {record.sku} on "
                        f"{record.till_date.isoformat()}: the "
                        f"date sits outside every flyer window "
                        f"for the sku, or the flyer scope does "
                        f"not cover the store; the charge is not "
                        f"judged")))
            continue
        if row.flyer_price is None:
            report.not_checked.append(NotChecked(
                subject=subject, check="till price",
                reason="the flyer row in force states no flyer "
                       "price; the charge cannot be judged"))
            continue
        difference = round(record.till_price - row.flyer_price, 2)
        if difference > CENT:
            report.flags.append(Flag(
                store=record.store, sku=record.sku,
                check_type="till_overcharge",
                opened=record.till_date, dollars=difference,
                till=record,
                evidence=(
                    f"the till at {record.store} charged "
                    f"{_money(record.till_price)} for "
                    f"{record.sku} on "
                    f"{record.till_date.isoformat()} against a "
                    f"flyer price in force of "
                    f"{_money(row.flyer_price)}: a proven "
                    f"overcharge of {_money(difference)}")))
        elif difference < -CENT:
            report.flags.append(Flag(
                store=record.store, sku=record.sku,
                check_type="till_undercharge",
                opened=record.till_date,
                dollars=round(abs(difference), 2),
                till=record,
                evidence=(
                    f"the till at {record.store} charged "
                    f"{_money(record.till_price)} for "
                    f"{record.sku} on "
                    f"{record.till_date.isoformat()} against a "
                    f"flyer price in force of "
                    f"{_money(row.flyer_price)}: "
                    f"{_money(abs(difference))} of margin "
                    f"leaked, noted apart from the overcharge "
                    f"dollars")))


def _prove_cures(report: ChainReport, index: FlyerIndex) -> None:
    """A correction counts only when a later record proves it:
    a later capture at the flyer price in force that day for a
    tag flag, a later till record at the flyer price in force
    that day for a till flag."""
    for flag in report.flags:
        if flag.check_type == "tag_mismatch" and flag.capture is not None:
            for later in report.captures:
                if later is flag.capture:
                    continue
                if not _same(later.store, flag.store) \
                        or later.sku != flag.sku:
                    continue
                if later.capture_date is None or flag.opened is None \
                        or later.capture_date <= flag.opened:
                    continue
                price = index.price_in_force(
                    later.store, later.sku, later.capture_date)
                if price is not None and later.shelf_price is not None \
                        and abs(later.shelf_price - price) <= CENT:
                    flag.cured = True
                    flag.cure_evidence = (
                        f"capture {later.capture_id} at "
                        f"{later.store} on "
                        f"{later.capture_date.isoformat()} reads "
                        f"the tag at {_money(later.shelf_price)}, "
                        f"the flyer price in force that day")
                    break
        elif flag.check_type in ("till_overcharge", "till_undercharge") \
                and flag.till is not None:
            for later in report.till_records:
                if later is flag.till:
                    continue
                if not _same(later.store, flag.store) \
                        or later.sku != flag.sku:
                    continue
                if later.till_date is None or flag.opened is None \
                        or later.till_date <= flag.opened:
                    continue
                price = index.price_in_force(
                    later.store, later.sku, later.till_date)
                if price is not None and later.till_price is not None \
                        and abs(later.till_price - price) <= CENT:
                    flag.cured = True
                    flag.cure_evidence = (
                        f"a till record at {later.store} on "
                        f"{later.till_date.isoformat()} charges "
                        f"{_money(later.till_price)}, the flyer "
                        f"price in force that day")
                    break


def _records_on(report: ChainReport, store: str, sku: str,
                on_date: date) -> tuple[bool, bool]:
    """(any record that day, any mismatch that day) across the
    captures and till records for one store and sku."""
    any_record = False
    any_mismatch = False
    for flag in report.flags:
        if flag.check_type in ("tag_mismatch", "till_overcharge",
                               "till_undercharge"):
            if _same(flag.store, store) and flag.sku == sku \
                    and flag.opened == on_date:
                any_record = True
                any_mismatch = True
    for capture in report.captures:
        if _same(capture.store, store) and capture.sku == sku \
                and capture.capture_date == on_date:
            any_record = True
    for record in report.till_records:
        if _same(record.store, store) and record.sku == sku \
                and record.till_date == on_date:
            any_record = True
    return any_record, any_mismatch


def _match_claims(report: ChainReport, index: FlyerIndex) -> None:
    overcharges = report.flags_of("till_overcharge")
    tag_flags = report.flags_of("tag_mismatch")
    for claim in report.claim_records:
        match = ClaimMatch(claim=claim)
        report.claim_matches.append(match)
        if claim.claim_date is None:
            report.not_checked.append(NotChecked(
                subject=claim.claim_id or "claim",
                check="claim matching",
                reason="the claim states no date; it cannot be "
                       "matched to a mismatch or judged"))
            continue
        for flag in overcharges:
            if _same(flag.store, claim.store) \
                    and flag.sku == claim.sku \
                    and flag.opened is not None \
                    and flag.opened <= claim.claim_date \
                    and (claim.claim_date - flag.opened).days \
                    <= CLAIM_WINDOW_DAYS:
                match.flag = flag
                break
        if match.flag is None:
            for flag in tag_flags:
                if _same(flag.store, claim.store) \
                        and flag.sku == claim.sku \
                        and flag.opened == claim.claim_date:
                    match.flag = flag
                    break
        if match.flag is not None:
            continue
        if not claim.paid:
            continue  # not paid out: nothing to answer for yet
        any_record, any_mismatch = _records_on(
            report, claim.store, claim.sku, claim.claim_date)
        if any_mismatch:
            continue  # a mismatch stands that day; cause is a
            # human review of the pairing, not a flag here
        if not any_record:
            report.not_checked.append(NotChecked(
                subject=claim.claim_id, check="claim_without_cause",
                reason=(f"the claim was paid on "
                        f"{claim.claim_date.isoformat()} and the "
                        f"input holds no capture and no till "
                        f"record at {claim.store} for "
                        f"{claim.sku} that day; whether a "
                        f"mismatch stood behind it cannot be "
                        f"judged")))
            continue
        report.flags.append(Flag(
            store=claim.store, sku=claim.sku,
            check_type="claim_without_cause",
            opened=claim.claim_date, dollars=claim.amount,
            claim=claim,
            evidence=(
                f"claim {claim.claim_id} paid out "
                f"{_money(claim.amount)} at {claim.store} for "
                f"{claim.sku} on "
                f"{claim.claim_date.isoformat()}; the records "
                f"for that store, sku and day show captures or "
                f"till records and no mismatch in any of them. "
                f"Flagged for review: the register states what "
                f"the records show and accuses nobody")))


def _open_exposures(report: ChainReport) -> None:
    exposures = []
    for flag in report.flags_of("till_overcharge"):
        answered = False
        for claim in report.claim_records:
            if claim.claim_date is None or flag.opened is None:
                continue
            if _same(claim.store, flag.store) \
                    and claim.sku == flag.sku \
                    and flag.opened <= claim.claim_date \
                    and (claim.claim_date - flag.opened).days \
                    <= CLAIM_WINDOW_DAYS:
                answered = True
                break
        if not answered:
            exposures.append(Flag(
                store=flag.store, sku=flag.sku,
                check_type="open_exposure",
                opened=flag.opened, dollars=flag.dollars,
                till=flag.till,
                evidence=(
                    f"the proven overcharge of "
                    f"{_money(flag.dollars)} at {flag.store} "
                    f"for {flag.sku} on "
                    f"{flag.opened.isoformat() if flag.opened else 'an unknown date'} "
                    f"has no claim recorded for the same store "
                    f"and sku inside the {CLAIM_WINDOW_DAYS}-day "
                    f"claim window; the exposure stands open")))
    report.flags.extend(exposures)
