"""Fictional parties. None of the exemplars represents an investigated enterprise."""

import unittest
from datetime import date

from rena_watch.eligibility import (
    Evidence,
    Permission,
    Status,
    applies_alias,
    assess,
    matching_intervals,
    month_shift,
    pick_latest,
    review_day,
    same_entity,
    scope_of_event,
)
from rena_watch.example import replay
from rena_watch.identity import address_key, consortium, loose_key, name_key, normalize_neq

d = date.fromisoformat
start = d("2024-01-01")
end = d("2024-06-30")
event = d("2024-01-14")
before = d("2023-10-25")
facts = Evidence(start, end, event, "definitive")
permit = Permission("lot_1", "Firm_A", "performance", event, end, True)


class History(unittest.TestCase):
    def test_both_ends_inclusive(self):
        for day, n in [(start, 1), (end, 1), (before, 0), (d("2024-07-01"), 0)]:
            self.assertEqual(len(matching_intervals(day, [(start, end)])), n)

    def test_day60_not_day61(self):
        self.assertEqual(review_day(start), d("2024-03-02"))
        self.assertEqual(scope_of_event(d("2024-03-01"), before, start, "performance"), "transition")
        self.assertEqual(
            scope_of_event(d("2024-03-02"), before, start, "performance"), "continuation review"
        )

    def test_provisional(self):
        self.assertEqual(assess(event, Evidence(start, end, event, "provisional")), Status.PROVISIONAL)
        self.assertIsNone(review_day(start, False))
        self.assertEqual(scope_of_event(end, before, start, "performance", True), "temporary regime")

    def test_early_restoration(self):
        snap = Evidence(start, end, event, "definitive", d("2024-01-15"))
        self.assertEqual(assess(event, snap), Status.DEFINITIVE)
        self.assertEqual(assess(d("2024-01-15"), snap), Status.CLEAR)
        self.assertEqual(assess(end, snap), Status.UNCERTAIN)

    def test_no_assumed_restoration(self):
        self.assertEqual(assess(d("2024-07-01"), facts), Status.UNKNOWN)
        self.assertEqual(assess(start, facts), Status.UNCERTAIN)

    def test_contradiction(self):
        self.assertEqual(
            assess(event, Evidence(start, end, event, "definitive", conflicting=True)), Status.UNCERTAIN
        )

    def test_scoped_permission(self):
        self.assertEqual(
            assess(event, facts, "Firm_A", "lot_1", "performance", permit), Status.EXCEPTION
        )
        for x in [
            ("Firm_A", "lot_2", "performance"),
            ("Firm_B", "lot_1", "performance"),
            ("Firm_A", "lot_1", "bid"),
        ]:
            self.assertEqual(assess(event, facts, *x, permit), Status.DEFINITIVE)
        self.assertFalse(permit.applies("Firm_A", "lot_1", "performance", start))
        self.assertFalse(
            Permission("lot_1", "Firm_A", "performance", event, end, False).applies(
                "Firm_A", "lot_1", "performance", event
            )
        )

    def test_judicial_stay(self):
        self.assertEqual(assess(event, facts, stays=[(event, end)]), Status.UNCERTAIN)

    def test_missing_dates(self):
        for x in [None, start]:
            self.assertEqual(assess(x, Evidence()), Status.UNKNOWN)
        self.assertIsNone(review_day(None))
        self.assertEqual(matching_intervals(event, [(None, end), (start, None)]), [])

    def test_separate_intervals(self):
        periods = [(before, d("2023-11-30")), (start, end)]
        self.assertEqual(matching_intervals(event, periods), [periods[1]])
        self.assertFalse(matching_intervals(d("2023-12-01"), periods))

    def test_leap_month(self):
        self.assertEqual(month_shift(d("2024-01-31"), 1), d("2024-02-29"))


class Identity(unittest.TestCase):
    def test_formatted_id(self):
        self.assertEqual(normalize_neq(" 000 012-3456 "), "0000123456")
        for v in ("1234", "A000000001", "0000000000", None):
            self.assertIsNone(normalize_neq(v))

    def test_historical_name_end(self):
        self.assertTrue(applies_alias(event, before, event))
        self.assertFalse(applies_alias(end, before, event))
        self.assertFalse(applies_alias(end, None, event))

    def test_bilingual_keys(self):
        self.assertEqual(loose_key("Équipe & Œuvre ltée"), loose_key("Equipe and Oeuvre Ltd."))
        self.assertEqual(name_key("0000-0001 Québec"), name_key("00000001 Quebec"))
        self.assertTrue(consortium("Groupement de test"))
        self.assertEqual(address_key("2 boul. Essai Ouest"), address_key("2 boulevard Essai West"))

    def test_merger_keeps_distinct_ids(self):
        self.assertFalse(same_entity("OLD", "NEW"))
        self.assertFalse(same_entity(None, None))
        self.assertTrue(same_entity("NEW", "NEW"))
        self.assertEqual(replay()[9]["review"], "unmatched or undated")


class Clock(unittest.TestCase):
    def test_late_publication(self):
        self.assertEqual(scope_of_event(end, before, start, "release"), "administrative evidence only")

    def test_payment_cannot_date_work(self):
        for kind in ("invoice", "payment", "closeout"):
            self.assertEqual(scope_of_event(end, before, start, kind), "administrative evidence only")

    def test_amendment_needs_instrument(self):
        for kind in ("amendment", "extension", "option"):
            self.assertEqual(scope_of_event(end, before, start, kind), "classify instrument")

    def test_bid_deadline_and_receipt(self):
        self.assertEqual(scope_of_event(event, None, start, "bid_deadline"), "obtain submission time")
        self.assertEqual(scope_of_event(event, None, start, "bid"), "new-act review")

    def test_same_day_is_unordered(self):
        self.assertEqual(scope_of_event(start, None, start, "new"), "order unknown")
        self.assertEqual(scope_of_event(None, None, start, "new"), "undated")

    def test_subcontract(self):
        self.assertEqual(scope_of_event(event, None, start, "subcontract"), "new-act review")

    def test_duplicate_events(self):
        a = dict(era="legacy", ocid="a", cid="x", extract_end="2024-06-01", amt=1)
        b = dict(a, extract_end="2024-06-02", amt=2)
        c = dict(a, era="renewed", cid="new", amt=3)
        self.assertEqual(pick_latest([b, a, a]), [b])
        self.assertEqual(pick_latest([b, c, a]), [c])
        self.assertEqual(len(pick_latest([b, c, a, dict(c, cid="other_lot")])), 2)

    def test_sql_demo(self):
        data = replay()
        self.assertEqual(len(data), 11)
        self.assertEqual(
            [x["review"] for x in data[:7]],
            [
                "unmatched or undated",
                "administrative evidence only",
                "continuation review",
                "obtain submission time",
                "classify instrument",
                "unmatched or undated",
                "temporary regime",
            ],
        )


if __name__ == "__main__":
    unittest.main()
