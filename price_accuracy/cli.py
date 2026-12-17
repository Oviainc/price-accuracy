"""CLI: a flyer, shelf captures, till records and an optional
claims file in, one dated register and chase list per chain
out.

    python -m price_accuracy flyer.csv captures.csv till.csv \
        --claims claims.csv --out ./out --today 2027-01-21

--claims is optional; without it every proven overcharge
stands as open exposure. --today fixes the date stamped on
the outputs and used for the chase staging (default: the
real current date). Local only: nothing is sent anywhere, no
point-of-sale system is called, and no photo is read.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .analyze import analyze_chain
from .model import (load_captures, load_claims, load_flyer,
                    load_till_records)
from .report import write_outputs


def _group(records) -> dict[str, list]:
    grouped: dict[str, list] = {}
    for record in records:
        grouped.setdefault(record.chain, []).append(record)
    return grouped


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="price_accuracy")
    ap.add_argument("flyer_csv",
                    help="CSV of flyer rows (see README for format)")
    ap.add_argument("captures_csv",
                    help="CSV of shelf captures (see README)")
    ap.add_argument("till_csv",
                    help="CSV of till records (see README)")
    ap.add_argument("--claims", default=None,
                    help="CSV of scanning-code claims on record "
                         "(optional)")
    ap.add_argument("--out", default="price-accuracy-out",
                    help="output directory for registers")
    ap.add_argument("--today", default=None,
                    help="register date YYYY-MM-DD (default: today)")
    args = ap.parse_args(argv)

    if args.today:
        try:
            today = date.fromisoformat(args.today)
        except ValueError:
            print(f"invalid --today date: {args.today}",
                  file=sys.stderr)
            return 2
    else:
        today = date.today()

    try:
        flyer = load_flyer(Path(args.flyer_csv))
        captures = load_captures(Path(args.captures_csv))
        till = load_till_records(Path(args.till_csv))
        claims = (load_claims(Path(args.claims))
                  if args.claims else [])
    except (OSError, ValueError) as exc:
        print(f"cannot read inputs: {exc}", file=sys.stderr)
        return 2
    if not flyer:
        print("no flyer rows in input", file=sys.stderr)
        return 2

    flyer_by = _group(flyer)
    captures_by = _group(captures)
    till_by = _group(till)
    claims_by = _group(claims)
    out_dir = Path(args.out)
    for chain in sorted(flyer_by):
        report = analyze_chain(
            chain, flyer_by[chain], captures_by.get(chain, []),
            till_by.get(chain, []), claims_by.get(chain, []),
            today)
        write_outputs(report, out_dir, today)
        print(f"{chain}: {len(report.captures)} capture(s) and "
              f"{len(report.till_records)} till record(s) read, "
              f"{len(report.flags)} flag(s), "
              f"${report.overcharge_dollars():,.2f} overcharges "
              f"proven, {len(report.matched_claims())} claim(s) "
              f"matched, {len(report.cures_confirmed())} cure(s) "
              f"confirmed, {len(report.not_checked)} not checked "
              f"-> {out_dir}")
    return 0
