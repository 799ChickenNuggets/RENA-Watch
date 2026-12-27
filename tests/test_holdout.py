import csv
import json
import unittest
from datetime import date
from pathlib import Path
from rena_watch.holdout import project, score, metrics, frames

base = Path(__file__).resolve().parents[1] / "benchmark"
start = date(2023, 1, 1)
mid = date(2023, 1, 20)
later = date(2023, 1, 27)
end = date(2023, 12, 31)


class SnapshotTest(unittest.TestCase):
    def test_partial_absence_has_no_vote(self):
        rows = [(start, "A", start, end)]
        self.assertIn(("A", start), project(rows, [start], later))
        self.assertNotIn(("A", start), project(rows, [start, mid], later))

    def test_temporal_separation(self):
        rows = [
            (start, "A", start, end),
            (mid, "A", start, end),
            (mid, "B", start, end),
            (later, "B", start, end),
        ]
        results = [r for r in frames(rows, [start, mid, later]) if r["target"] == mid.isoformat()]
        self.assertEqual((results[0]["tp"], results[1]["tp"]), (2, 1))
        self.assertEqual(
            (results[0]["absent_from_training"], results[1]["absent_from_training"]), (0, 1)
        )
        with self.assertRaises(AssertionError):
            project(rows, [start, later], mid)

    def test_censored_key_and_no_negative_frame(self):
        self.assertFalse(project([(start, "A", start, mid)], [start], later))
        res = metrics([score({"a"}, {"a"}, {"a"})])
        self.assertEqual(res["accuracy"], 1)
        self.assertIsNone(res["fpr"])

    def test_public_diagnostics(self):
        expected = json.loads((base / "holdouts.json").read_text())
        with (base / "snapshot_holdouts.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 36)
        for r in rows:
            for k in ["tp", "fp", "fn", "tn", "observed", "recreated"]:
                r[k] = int(r[k])
            self.assertEqual(r["tp"] + r["fn"], r["observed"])
            self.assertEqual(r["tp"] + r["fp"], r["recreated"])
        for method in ["retrospective", "past_only"]:
            sub = [r for r in rows if r["mode"] == method and "2021-12-27" <= r["target"] < "2026-12-27"]
            self.assertEqual(len(sub), expected[method]["snapshots"])
            for name, val in metrics(sub).items():
                self.assertEqual(val, expected[method][name])
        self.assertEqual(expected["award_masks"]["stable_base"], 2)
