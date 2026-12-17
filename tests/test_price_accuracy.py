"""Tests for price_accuracy: loaders, flyer windows, the five
checks, cure proof, claim matching, chase staging, a clean
book and the demo figures."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from price_accuracy.analyze import (CHASE_ESCALATION_DAYS,
                                    CHASE_REMINDER_DAYS,
                                    CLAIM_WINDOW_DAYS, analyze_chain)
from price_accuracy.model import (FlyerIndex, capture_from_row,
                                  claim_from_row, flyer_from_row,
                                  load_captures, load_flyer,
                                  till_from_row)

TODAY = date(2027, 1, 21)
CHAIN = "Test Chain"


def flyer(sku="SKU-1", price=5.00, start="2027-01-07",
          end="2027-01-13", scope="all", regular=6.50):
    return flyer_from_row({
        "chain": CHAIN, "sku": sku, "description": "item",
        "flyer_price": str(price), "regular_price": str(regular),
        "flyer_start": start, "flyer_end": end,
        "store_scope": scope}, 1)


def capture(store="Laval", sku="SKU-1", price=5.00,
            on="2027-01-08", cid="C-1"):
    return capture_from_row({
        "chain": CHAIN, "capture_id": cid, "store": store,
        "sku": sku, "shelf_price": str(price),
        "capture_date": on, "photo_ref": "PH-1"}, 1)


def till(store="Laval", sku="SKU-1", price=5.00, on="2027-01-08"):
    return till_from_row({
        "chain": CHAIN, "store": store, "sku": sku,
        "till_date": on, "till_price": str(price)}, 1)


def claim(store="Laval", sku="SKU-1", on="2027-01-08",
          amount=5.00, status="paid", cid="CLM-1"):
    return claim_from_row({
        "chain": CHAIN, "claim_id": cid, "store": store,
        "sku": sku, "claim_date": on, "amount": str(amount),
        "status": status}, 1)


def run(flyer_rows, captures=(), tills=(), claims=(), today=TODAY):
    return analyze_chain(CHAIN, list(flyer_rows), list(captures),
                         list(tills), list(claims), today)


class FlyerWindowTests(unittest.TestCase):
    def test_price_in_force_inside_window(self):
        index = FlyerIndex([flyer()])
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 10)),
            5.00)

    def test_start_and_end_days_are_in_force(self):
        index = FlyerIndex([flyer()])
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 7)),
            5.00)
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 13)),
            5.00)

    def test_day_before_and_after_have_no_price(self):
        index = FlyerIndex([flyer()])
        self.assertIsNone(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 6)))
        self.assertIsNone(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 14)))

    def test_regular_price_is_never_the_price_in_force(self):
        index = FlyerIndex([flyer()])
        self.assertIsNone(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 20)))

    def test_scope_excludes_other_stores(self):
        index = FlyerIndex([flyer(scope="Laval; Longueuil")])
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 8)),
            5.00)
        self.assertIsNone(index.price_in_force(
            "Sherbrooke", "SKU-1", date(2027, 1, 8)))

    def test_blank_scope_covers_every_store(self):
        index = FlyerIndex([flyer(scope="")])
        self.assertEqual(index.price_in_force(
            "Sherbrooke", "SKU-1", date(2027, 1, 8)), 5.00)

    def test_later_start_governs_an_overlap(self):
        rows = [flyer(price=5.00),
                flyer(price=4.50, start="2027-01-10")]
        index = FlyerIndex(rows)
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 9)),
            5.00)
        self.assertEqual(
            index.price_in_force("Laval", "SKU-1", date(2027, 1, 11)),
            4.50)


class TagCheckTests(unittest.TestCase):
    def test_tag_above_flyer_flags(self):
        report = run([flyer()], captures=[capture(price=5.70)])
        flags = report.flags_of("tag_mismatch")
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].dollars, 0.70)
        self.assertIn("above", flags[0].evidence)

    def test_tag_below_flyer_flags(self):
        report = run([flyer()], captures=[capture(price=4.50)])
        flags = report.flags_of("tag_mismatch")
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].dollars, 0.50)
        self.assertIn("below", flags[0].evidence)

    def test_tag_at_flyer_price_is_silent(self):
        report = run([flyer()], captures=[capture(price=5.00)])
        self.assertEqual(report.flags, [])
        self.assertEqual(report.not_checked, [])

    def test_capture_on_first_and_last_day_is_judged(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-07", cid="C-A"),
            capture(price=5.70, on="2027-01-13", cid="C-B")])
        self.assertEqual(len(report.flags_of("tag_mismatch")), 2)

    def test_capture_outside_window_is_not_checked(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-06", cid="C-A"),
            capture(price=5.70, on="2027-01-14", cid="C-B")])
        self.assertEqual(report.flags, [])
        self.assertEqual(len(report.not_checked), 2)

    def test_capture_at_excluded_store_is_not_checked(self):
        report = run([flyer(scope="Laval")],
                     captures=[capture(store="Sherbrooke",
                                       price=5.70)])
        self.assertEqual(report.flags, [])
        self.assertEqual(len(report.not_checked), 1)

    def test_capture_without_price_is_not_checked(self):
        bad = capture_from_row({
            "chain": CHAIN, "capture_id": "C-X", "store": "Laval",
            "sku": "SKU-1", "shelf_price": "",
            "capture_date": "2027-01-08", "photo_ref": ""}, 1)
        report = run([flyer()], captures=[bad])
        self.assertEqual(report.flags, [])
        self.assertEqual(len(report.not_checked), 1)


class TillCheckTests(unittest.TestCase):
    def test_overcharge_flags_the_difference(self):
        report = run([flyer()], tills=[till(price=5.60)])
        flags = report.flags_of("till_overcharge")
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].dollars, 0.60)
        self.assertEqual(report.overcharge_dollars(), 0.60)

    def test_undercharge_is_noted_apart(self):
        report = run([flyer()], tills=[till(price=4.70)])
        self.assertEqual(len(report.flags_of("till_undercharge")), 1)
        self.assertEqual(report.margin_leaked_dollars(), 0.30)
        self.assertEqual(report.overcharge_dollars(), 0.0)

    def test_undercharge_never_enters_claim_dollars(self):
        report = run([flyer()], tills=[till(price=4.70)],
                     claims=[claim(on="2027-01-08")])
        # the claim answers no overcharge; the undercharge is
        # not a mismatch a claim can answer, and the claim is
        # not flagged either: a mismatch (the undercharge)
        # stands in the records that day
        self.assertEqual(report.flags_of("claim_without_cause"), [])
        self.assertEqual(report.overcharge_dollars(), 0.0)

    def test_till_at_flyer_price_is_silent(self):
        report = run([flyer()], tills=[till(price=5.00)])
        self.assertEqual(report.flags, [])

    def test_till_outside_window_is_not_checked(self):
        report = run([flyer()], tills=[till(price=9.99,
                                            on="2027-01-18")])
        self.assertEqual(report.flags, [])
        self.assertEqual(len(report.not_checked), 1)


class CureTests(unittest.TestCase):
    def test_tag_cured_by_later_capture_at_flyer_price(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-08", cid="C-1"),
            capture(price=5.00, on="2027-01-10", cid="C-2")])
        flags = report.flags_of("tag_mismatch")
        self.assertEqual(len(flags), 1)
        self.assertTrue(flags[0].cured)
        self.assertIn("C-2", flags[0].cure_evidence)

    def test_later_capture_still_wrong_does_not_cure(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-08", cid="C-1"),
            capture(price=5.60, on="2027-01-10", cid="C-2")])
        first = report.flags_of("tag_mismatch")[0]
        self.assertFalse(first.cured)

    def test_capture_before_the_flag_cannot_cure(self):
        report = run([flyer()], captures=[
            capture(price=5.00, on="2027-01-07", cid="C-0"),
            capture(price=5.70, on="2027-01-08", cid="C-1")])
        self.assertFalse(report.flags_of("tag_mismatch")[0].cured)

    def test_capture_at_another_store_cannot_cure(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-08", cid="C-1"),
            capture(store="Longueuil", price=5.00,
                    on="2027-01-10", cid="C-2")])
        self.assertFalse(report.flags_of("tag_mismatch")[0].cured)

    def test_capture_outside_window_cannot_cure(self):
        report = run([flyer()], captures=[
            capture(price=5.70, on="2027-01-12", cid="C-1"),
            capture(price=5.00, on="2027-01-15", cid="C-2")])
        self.assertFalse(report.flags_of("tag_mismatch")[0].cured)

    def test_till_cured_by_later_record_at_flyer_price(self):
        report = run([flyer()], tills=[
            till(price=5.60, on="2027-01-08"),
            till(price=5.00, on="2027-01-11")])
        self.assertTrue(report.flags_of("till_overcharge")[0].cured)

    def test_till_still_wrong_later_does_not_cure(self):
        report = run([flyer()], tills=[
            till(price=5.60, on="2027-01-08"),
            till(price=5.60, on="2027-01-11")])
        self.assertFalse(report.flags_of("till_overcharge")[0].cured)

    def test_undercharge_cured_by_later_correct_record(self):
        report = run([flyer()], tills=[
            till(price=4.70, on="2027-01-08"),
            till(price=5.00, on="2027-01-11")])
        self.assertTrue(report.flags_of("till_undercharge")[0].cured)


class ClaimTests(unittest.TestCase):
    def test_claim_matched_to_same_day_overcharge(self):
        report = run([flyer()], tills=[till(price=5.60)],
                     claims=[claim(on="2027-01-08")])
        self.assertEqual(len(report.matched_claims()), 1)
        self.assertEqual(report.flags_of("open_exposure"), [])
        self.assertEqual(report.flags_of("claim_without_cause"), [])

    def test_claim_matched_inside_the_window(self):
        report = run([flyer()], tills=[till(price=5.60)],
                     claims=[claim(on="2027-01-08")])
        late = run([flyer()], tills=[till(price=5.60)],
                   claims=[claim(on="2027-02-05")])
        # 2027-02-05 is 28 days after 2027-01-08: inside 30
        self.assertEqual(len(late.matched_claims()), 1)

    def test_claim_outside_the_window_leaves_exposure_open(self):
        report = run([flyer()], tills=[till(price=5.60)],
                     claims=[claim(on="2027-02-10")])
        # 33 days after the overcharge: outside the window
        self.assertEqual(len(report.matched_claims()), 0)
        exposures = report.flags_of("open_exposure")
        self.assertEqual(len(exposures), 1)
        self.assertEqual(exposures[0].dollars, 0.60)

    def test_overcharge_with_no_claim_is_open_exposure(self):
        report = run([flyer()], tills=[till(price=5.60)])
        self.assertEqual(len(report.flags_of("open_exposure")), 1)
        self.assertEqual(report.exposure_dollars(), 0.60)
        # exposure dollars never double the overcharge total
        self.assertEqual(report.overcharge_dollars(), 0.60)

    def test_claim_matched_to_tag_mismatch_same_day(self):
        report = run([flyer()], captures=[capture(price=5.70)],
                     claims=[claim(on="2027-01-08")])
        self.assertEqual(len(report.matched_claims()), 1)
        self.assertEqual(report.flags_of("claim_without_cause"), [])

    def test_paid_claim_with_clean_records_is_flagged(self):
        report = run([flyer()], tills=[till(price=5.00)],
                     claims=[claim(on="2027-01-08", amount=5.00)])
        flags = report.flags_of("claim_without_cause")
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0].dollars, 5.00)
        self.assertIn("accuses nobody", flags[0].evidence)

    def test_paid_claim_with_no_records_is_not_checked(self):
        report = run([flyer()], claims=[claim(on="2027-01-08")])
        self.assertEqual(report.flags_of("claim_without_cause"), [])
        self.assertEqual(len(report.not_checked), 1)

    def test_unpaid_claim_is_never_flagged_without_cause(self):
        report = run([flyer()], tills=[till(price=5.00)],
                     claims=[claim(on="2027-01-08", status="open")])
        self.assertEqual(report.flags_of("claim_without_cause"), [])

    def test_claim_for_another_store_does_not_answer(self):
        report = run([flyer()], tills=[till(price=5.60)],
                     claims=[claim(store="Longueuil",
                                   on="2027-01-08")])
        self.assertEqual(len(report.flags_of("open_exposure")), 1)

    def test_claim_window_constant(self):
        self.assertEqual(CLAIM_WINDOW_DAYS, 30)


class ChaseTests(unittest.TestCase):
    def _report(self, opened_on, today):
        return run([flyer(end="2027-01-31")],
                   captures=[capture(price=5.70, on=opened_on)],
                   today=today)

    def test_inside_correction_window_not_chased(self):
        report = self._report("2027-01-08", date(2027, 1, 12))
        self.assertEqual(report.chase_due(date(2027, 1, 12)), [])

    def test_reminder_at_the_first_boundary(self):
        day = date(2027, 1, 8) + _days(CHASE_REMINDER_DAYS)
        report = self._report("2027-01-08", day)
        due = report.chase_due(day)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0][2], 1)

    def test_reminder_until_the_escalation_boundary(self):
        day = date(2027, 1, 8) + _days(CHASE_ESCALATION_DAYS - 1)
        report = self._report("2027-01-08", day)
        self.assertEqual(report.chase_due(day)[0][2], 1)

    def test_escalation_at_its_boundary(self):
        day = date(2027, 1, 8) + _days(CHASE_ESCALATION_DAYS)
        report = self._report("2027-01-08", day)
        self.assertEqual(report.chase_due(day)[0][2], 2)

    def test_cured_items_are_not_chased(self):
        report = run([flyer(end="2027-01-31")], captures=[
            capture(price=5.70, on="2027-01-08", cid="C-1"),
            capture(price=5.00, on="2027-01-10", cid="C-2")],
            today=date(2027, 1, 25))
        self.assertEqual(report.chase_due(date(2027, 1, 25)), [])

    def test_undercharges_are_not_chased(self):
        report = run([flyer(end="2027-01-31")],
                     tills=[till(price=4.70, on="2027-01-08")],
                     today=date(2027, 1, 25))
        self.assertEqual(report.chase_due(date(2027, 1, 25)), [])


def _days(n):
    from datetime import timedelta
    return timedelta(days=n)


class CleanBookTests(unittest.TestCase):
    def test_clean_book_produces_zero_findings(self):
        report = run(
            [flyer()],
            captures=[capture(price=5.00)],
            tills=[till(price=5.00)])
        self.assertEqual(report.flags, [])
        self.assertEqual(report.not_checked, [])
        self.assertEqual(report.overcharge_dollars(), 0.0)


class LoaderTests(unittest.TestCase):
    def test_missing_column_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.csv"
            bad.write_text("chain,sku\nX,SKU-1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_flyer(bad)

    def test_sample_files_load(self):
        samples = Path(__file__).resolve().parent.parent / "samples"
        self.assertEqual(len(load_flyer(samples / "flyer-sample.csv")), 12)
        self.assertEqual(
            len(load_captures(samples / "captures-sample.csv")), 12)


class DemoTests(unittest.TestCase):
    """The demo figures in the README, asserted from the
    shipped samples so the two can never drift apart."""

    @classmethod
    def setUpClass(cls):
        from price_accuracy.model import (load_claims,
                                          load_till_records)
        samples = Path(__file__).resolve().parent.parent / "samples"
        cls.report = analyze_chain(
            "Marché Verger",
            load_flyer(samples / "flyer-sample.csv"),
            load_captures(samples / "captures-sample.csv"),
            load_till_records(samples / "till-sample.csv"),
            load_claims(samples / "claims-sample.csv"),
            date(2027, 1, 21))

    def test_demo_reads(self):
        self.assertEqual(len(self.report.captures), 12)
        self.assertEqual(len(self.report.till_records), 14)
        self.assertEqual(len(self.report.claim_records), 3)
        self.assertEqual(len(self.report.stores_watched()), 3)
        self.assertEqual(len(self.report.skus_watched()), 12)

    def test_demo_flags_by_type(self):
        counts = {kind: len(self.report.flags_of(kind))
                  for kind in ("tag_mismatch", "till_overcharge",
                               "till_undercharge",
                               "claim_without_cause", "open_exposure")}
        self.assertEqual(counts, {
            "tag_mismatch": 3, "till_overcharge": 2,
            "till_undercharge": 1, "claim_without_cause": 1,
            "open_exposure": 1})

    def test_demo_dollars(self):
        self.assertEqual(self.report.overcharge_dollars(), 1.60)
        self.assertEqual(self.report.margin_leaked_dollars(), 0.30)
        self.assertEqual(self.report.exposure_dollars(), 1.00)
        self.assertEqual(self.report.claims_paid_dollars(), 15.57)

    def test_demo_claims_cures_and_not_checked(self):
        self.assertEqual(len(self.report.matched_claims()), 1)
        self.assertEqual(len(self.report.cures_confirmed()), 2)
        self.assertEqual(len(self.report.not_checked), 4)

    def test_demo_chases(self):
        due = self.report.chase_due(date(2027, 1, 21))
        self.assertEqual(len(due), 3)
        stages = sorted(entry[2] for entry in due)
        self.assertEqual(stages, [1, 2, 2])


if __name__ == "__main__":
    unittest.main()
