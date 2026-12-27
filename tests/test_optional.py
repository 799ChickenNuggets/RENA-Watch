"""Integration checks with the optional research stack. No network or private database."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rena_watch.fetch import fetch


class Fetch(unittest.TestCase):
    def test_cache(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "test.json"
            target.write_text("{}")
            info = {"url": "https://example.invalid/x", "bytes": 2}
            Path(str(target) + ".receipt").write_text(json.dumps(info))
            with patch("subprocess.run", side_effect=AssertionError("unexpected network")):
                self.assertEqual(fetch(info["url"], target), info)
                with self.assertRaises(RuntimeError):
                    fetch(info["url"] + "y", target)

    def test_no_cleartext_download(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                fetch("http://example.invalid", Path(td) / "d.json")


def full():
    return all(
        importlib.util.find_spec(m) for m in ["duckdb", "numpy", "pyarrow", "scipy", "lxml", "orjson"]
    )


@unittest.skipUnless(full(), "optional research dependencies required")
class Stack(unittest.TestCase):
    def test_sql(self):
        import duckdb

        from rena_watch.identity import macros, normalize_neq

        with duckdb.connect() as con:
            macros(con)
            for test in ("00 0000 01-23", "AB 123", "0000000000", None):
                self.assertEqual(
                    con.execute("SELECT neq_id(?::varchar)", [test]).fetchone()[0], normalize_neq(test)
                )
            self.assertEqual(
                con.execute("select block_key('Œuvre & Élan')").fetchone()[0], "oeuvre et elan"
            )

    def test_dates(self):
        from rena_watch.seao import day, fsa

        self.assertEqual(day("2024-01-03T23:59:59-05:00"), "2024-01-03")
        self.assertIsNone(day(None))
        self.assertEqual(fsa("X1x 1x1"), "X1X")
        self.assertIsNone(fsa("X1X"))

    def test_temporal_join_in_duckdb(self):
        from importlib.resources import files

        import duckdb

        with duckdb.connect() as con:
            con.execute(
                "CREATE TABLE periods AS SELECT 'A' firm, date '2024-01-01' since, date '2024-01-02' through, 0 provisional"
            )
            con.execute("""CREATE TABLE acts AS SELECT * FROM (VALUES
           ('1',1,'A','new',date '2024-01-02',null),('1',2,'A','new',date '2023-12-01',null),
           ('2',1,'A','bid',date '2024-01-01',null),('3',1,'A','new',date '2024-01-02',null),
           ('4',1,'B','new',date '2024-01-02',null)) t(record_key,revision,firm,event,day,award)""")
            rows = con.execute(files("rena_watch").joinpath("example.sql").read_text()).fetchall()
            self.assertEqual([r[0] for r in rows if r[4]], ["2", "3"])

    def test_stats(self):
        import numpy as np

        from rena_watch.statistics import fdr, inference

        np.testing.assert_allclose(fdr([0.04, 0.02, 0.9]), [0.06, 0.06, 0.9])
        r = inference([0] * 5, np.random.default_rng(42))
        self.assertEqual((r["ci_low"], r["ci_high"], r["sign_p"]), (0, 0, 1))
        self.assertIsNone(inference([1], np.random.default_rng(42))["sign_p"])
        self.assertEqual(inference([1] * 4, np.random.default_rng(42))["sign_p"], 0.125)
