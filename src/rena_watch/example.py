"""Small, offline SQL example with invented identifiers, dates and values."""

import sqlite3
from datetime import date
from importlib.resources import files

from .eligibility import scope_of_event


def replay():
    con = sqlite3.connect(":memory:")
    try:
        con.execute(
            "CREATE TABLE acts(record_key TEXT, revision INT, firm TEXT, event TEXT, day TEXT, award TEXT, value_cents INT)"
        )
        con.execute("CREATE TABLE periods(firm TEXT, since TEXT, through TEXT, provisional INT)")
        con.executemany(
            "INSERT INTO periods VALUES (?,?,?,?)",
            [
                ("X", "2024-01-01", "2024-06-30", 0),
                ("X", "2025-01-07", "2025-01-10", 1),
                ("Y", None, None, 0),
            ],
        )
        con.executemany(
            "INSERT INTO acts VALUES (?,?,?,?,?,?,?)",
            [
                ("1", 1, "X", "new", "2024-01-03", "2024-01-03", 500),
                ("1", 2, "X", "new", "2023-12-15", "2023-12-15", 500),
                ("2", 1, "X", "release", "2024-01-03", "2023-12-15", None),
                ("3", 1, "X", "performance", "2024-03-02", "2023-12-15", None),
                ("4", 1, "X", "bid_deadline", "2024-01-01", None, None),
                ("5", 1, "X", "amendment", "2024-06-30", "2023-12-15", 100),
                ("6", 1, "X", "payment", "2024-07-01", "2023-12-15", 500),
                ("7", 1, "X", "performance", "2025-01-10", "2024-12-01", None),
                ("8", 1, "Y", "new", "2024-03-03", None, 500),
                ("9", 1, "X", "subcontract", "2024-02-13", None, None),
                ("10", 1, "X2", "new", "2024-02-13", None, None),
                ("11", 1, "X", "new", None, None, None),
            ],
        )

        def asdate(d):
            return date.fromisoformat(d) if d else None

        sql = files("rena_watch").joinpath("example.sql").read_text(encoding="utf-8")
        return [
            dict(
                row=k,
                kind=kind,
                event_date=d,
                period_start=since,
                review=scope_of_event(asdate(d), asdate(award), asdate(since), kind, bool(prov))
                if since
                else "unmatched or undated",
            )
            for k, kind, d, award, since, prov in con.execute(sql)
        ]
    finally:
        con.close()


def main():
    print("Synthetic clocks | an unmatched event has unknown eligibility")
    for row in replay():
        print(" | ".join(str(v or "—") for v in row.values()))


if __name__ == "__main__":
    main()
