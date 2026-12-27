"""Cross-foot the published release using the standard library only."""

import argparse
import csv
import json
import math
import tempfile
from decimal import Decimal
from pathlib import Path

from .dashboard import render


def check(root):
    root = Path(root)
    base = root / "reports/data"
    source = base / "aggregate.json"
    data = json.loads(source.read_text(encoding="utf-8"), parse_float=Decimal)
    labels = set(
        "stock snapshots history status year access sector tags method events coverage lenses actors graph retrieval validation primary_estimates primary_path primary_pretrend primary_sensitivity primary_all expanded_estimates expanded_path expanded_pretrend expanded_sensitivity expanded_all totals".split()
    )
    if set(data) != labels or {f.stem for f in base.glob("*.csv")} != labels:
        raise ValueError("Unexpected publication table")

    def require(test, what):
        if not test:
            raise ValueError(what)

    for k in sorted(labels):
        with (base / (k + ".csv")).open(encoding="utf-8", newline="") as f:
            expected = list(csv.DictReader(f))
        for a, b in zip(data[k], expected, strict=True):
            require(set(a) == set(b), k + " columns")
            for key, x in a.items():
                y = b[key]
                if x is None:
                    ok = y == ""
                elif isinstance(x, bool):
                    ok = str(x).lower() == y.lower()
                elif isinstance(x, str):
                    ok = x == y
                else:
                    ok = Decimal(y) == x and math.isfinite(x)
                require(ok, f"{k}.{key} differs between JSON and CSV")
    totals = data["totals"][0]

    def total(t, key):
        return sum(r[key] for r in data[t])

    for name in ("year", "access", "sector", "method", "coverage"):
        require(total(name, "records" if name == "coverage" else "n") == totals["n"], name + " lines")
    for name in ("year", "access", "sector"):
        for col, key in [
            ("explicit", "coverage_neq"),
            ("supported", "supported_neq"),
            ("priced", "prices"),
            ("cad", "nominal"),
        ]:
            diff = abs(total(name, col) - totals[key])
            require(diff <= (Decimal(".10") if col == "cad" else 0), name + " " + col + " rollup")
    require(total("actors", "award_lines") == totals["n"], "buyer lines")
    require(total("snapshots", "n") == totals["snapshot_rows"], "register observations")
    for key, k in [
        ("screened", "direct"),
        ("amendments", "change_hits"),
        ("deadlines", "deadline_hits"),
    ]:
        require(total("events", key) == totals[k], "event counts " + key)
    for name in ("primary", "expanded"):
        for r in data[name + "_estimates"]:
            require(
                abs(r["anchor"] - r["control"] - r["delta"]) < Decimal(".0000001"), "paired arithmetic"
            )
            require(0 <= r["sign_p"] <= r["q_BH"] <= 1, "multiplicity")
            require(r["ci_low"] <= r["ci_high"], "bootstrap range")
            if r["measure"] == "any":
                for f in ("anchor", "control"):
                    num = r["n"] * r[f]
                    require(
                        abs(num - round(num)) < Decimal(".0001") and 0 <= num <= r["n"],
                        "paired numerator",
                    )
    for r in data["validation"]:
        require(
            r["tp"] + r["fp"] == r["n"] and r["tp"] + r["missed"] == r["positives"], "identity benchmark"
        )
    for r in data["retrieval"]:
        require(0 <= r["k5"] <= r["k10"] <= r["k30"] <= r["tests"], "retrieval benchmark")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "dashboard.html"
        render(source, path)
        require(
            path.read_bytes() == (root / "reports/dashboard.html").read_bytes(), "regenerate dashboard"
        )
    return len(labels), totals["n"], totals["direct"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    print(
        "Checked %d tables, %d award lines, %d direct signals and the offline dashboard."
        % check(ap.parse_args().root)
    )


if __name__ == "__main__":
    main()
