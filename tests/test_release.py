import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from rena_watch.dashboard import render
from rena_watch.verify import check

root = Path(__file__).resolve().parents[1]


def read(path):
    with (root / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


class Release(unittest.TestCase):
    def test_aggregates(self):
        self.assertEqual(check(root), (27, 326299, 5))

    def test_data_not_code(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "data.json"
            dst = Path(d) / "demo.html"
            src.write_text(json.dumps(["</script><script>1</script>"]))
            render(src, dst)
            self.assertNotIn("</script><script>1", dst.read_text())

    def test_legal_grid(self):
        rows = read("legal_rules.csv")
        self.assertEqual(len(rows), len({r["rule_id"] for r in rows}))
        self.assertEqual(len(rows), 126)
        for r in rows:
            self.assertTrue(r["source_url"].startswith("https://"), r["rule_id"])
            self.assertLessEqual(
                date.fromisoformat(r["effective_start_date"]),
                date.fromisoformat(r["effective_end_date"]),
            )
        for r in read("docs/legal_calendar_checks.csv"):
            self.assertEqual(int(r["days_with_gap"]) + int(r["days_with_overlap"]), 0)

    def test_legal_change(self):
        calendar = {
            r["rule_id"]: (r["effective_start_date"], r["effective_end_date"])
            for r in read("legal_rules.csv")
        }
        self.assertEqual(calendar["OLD-BAR"][1], "2022-06-01")
        self.assertEqual(calendar["REN-BAR"][0], "2022-06-02")
        self.assertEqual(calendar["REN-DEFAULT-2"][0], "2022-12-02")

    def test_disjoint_totals(self):
        data = json.loads((root / "reports/data/aggregate.json").read_text())
        t = data["totals"][0]
        self.assertEqual((t["direct"], t["change_hits"], t["deadline_hits"]), (5, 11, 12))
        self.assertEqual(
            t["supported_neq"],
            sum(
                x["n"]
                for x in data["method"]
                if x["label"] in ("reported NEQ", "supported renewed FO", "legacy concordance")
            ),
        )
        self.assertLessEqual(t["direct"], t["exact_awards"])
        self.assertLessEqual(t["exact_awards"], t["any_awards"])
        self.assertEqual(len(data["lenses"]), 11)
        self.assertNotIn("02_drop_amount_is_id", {x["label"] for x in data["lenses"]})
        # A one-row deletion paired with a total can expose the removed identifier.
        self.assertFalse(any(abs(x["n"] - y["n"]) == 1 for x in data["lenses"] for y in data["lenses"]))
        self.assertEqual(
            next(x for x in data["lenses"] if x["label"] == "contract_clock")["direct_lines"], 1
        )

    def test_contained(self):
        data = json.loads((root / "reports/data/aggregate.json").read_text())
        for part in data.values():
            for row in part:
                self.assertFalse(
                    {
                        "name",
                        "neq",
                        "buyer",
                        "url",
                        "seao",
                        "raw_id",
                        "supplier",
                        "excerpt",
                        "reference",
                        "ocid",
                        "period_id",
                    }
                    & row.keys()
                )
                for value in row.values():
                    if isinstance(value, str):
                        self.assertNotRegex(value, r"https?://|/Users/|@|\d{7,}|^[-=@+]")


if __name__ == "__main__":
    unittest.main()
