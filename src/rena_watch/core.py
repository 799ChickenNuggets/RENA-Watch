"""Verify the frozen public-source screen without corporate data, case annotations, NLP or private labels."""

import argparse
import csv
import hashlib
import json
import os
import time
from pathlib import Path
from .archival import restore

PINS = "6a87423ad2d0f6ea389cb7e0ebcfab5a894e1f14efbf97860e13c5debd1051ea"
REFERENCE = dict(
    snapshots=26,
    observed_rows=46371,
    register_periods_in_window=3977,
    award_lines=326299,
    explicit=278593,
    explicit_join=937,
    date_screen=5,
    date_screen_cad="594429.10",
    bid_closing=8,
    amendment=11,
    amended_keys=4,
)


def catalogue(control):
    if hashlib.sha256(control.read_bytes()).hexdigest() != PINS:
        raise ValueError("Source index changed")
    with control.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 452 or len({(r["dataset"], r["filename"]) for r in rows}) != 452:
        raise ValueError("Resource count")
    return rows


def assemble(home, cache, info, online, archives_only):
    from .fetch import fetch

    raw = home / "01_raw_sources"
    entries = catalogue(info / "register_procurement_sources.csv")
    restore(
        info / "archive_sources.csv",
        cache / "archive/cache",
        raw / "archive/historical_rena.csv",
        online,
    )
    done = 0
    for row in entries:
        group, name = row["dataset"], row["filename"]
        if group != "seao" and archives_only:
            continue
        rel = Path(group) / name
        source = cache / rel
        if not source.exists() and online:
            fetch(row["url"], source, meta=dict(dataset=group))
            time.sleep(0.45)
        if not source.is_file():
            raise FileNotFoundError(f"Missing frozen resource {rel}")
        with source.open("rb") as f:
            ident = hashlib.file_digest(f, "sha256").hexdigest()
        if ident != row["sha256"] or source.stat().st_size != int(row["bytes"]):
            raise ValueError(f"{rel} changed. Do not mix vintages. See docs/REPLAY.md.")
        path = raw / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink() and path.resolve() != source.resolve():
            raise FileExistsError(path)
        if not path.is_symlink():
            path.symlink_to(source.resolve())
        receipt = path.with_name(path.name + ".receipt")
        data = (json.dumps(row, ensure_ascii=False, indent=2) + "\n").encode()
        if receipt.exists():
            if receipt.read_bytes() != data:
                raise ValueError(f"Changed receipt {rel}")
        else:
            with receipt.open("xb") as f:
                f.write(data)
        done += 1
    print("Verified", done, "source files and register archive", flush=True)


def evaluate(d):
    def one(sql):
        return d.execute(sql).fetchone()[0]

    direct = """
        select a.* from scope a semi join eligible_screen e
        on a.neq=e.neq and a.award_on between e.listed and e.screen_end"""
    changes = """
        select c.raw_id from change_scope c join contracts t using(raw_id)
        semi join eligible_screen e on e.neq=t.neq and c.changed_on between e.listed and e.screen_end
        where c.nature='amendment'"""
    return dict(
        snapshots=one("select count(*) from snapshots"),
        observed_rows=one("select count(*) from observations"),
        register_periods_in_window=one("select count(*) from eligible_screen"),
        award_lines=one("select count(*) from scope"),
        explicit=one("select count(neq) from scope"),
        explicit_join=one("select count(*) from scope a semi join eligible_screen e on e.neq=a.neq"),
        date_screen=one(f"select count(*) from ({direct})"),
        date_screen_cad=str(one(f"select round(sum(amount),2) from ({direct})")),
        bid_closing=one("""select count(*) from bid_scope b semi join eligible_screen e on e.neq=b.neq
            and b.close_day between e.listed and e.screen_end where b.evidence='bid'"""),
        amendment=one(f"select count(*) from ({changes})"),
        amended_keys=one(f"select count(distinct raw_id) from ({changes})"),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--home", required=True, type=Path, help="New analysis directory, outside the checkout and cache"
    )
    parser.add_argument(
        "--cache", required=True, type=Path, help="Read-only cache by default. See docs/REPLAY.md"
    )
    parser.add_argument("--index", type=Path, default=Path("benchmark"))
    parser.add_argument(
        "--archives-only",
        action="store_true",
        help="Omit November and December live lists, record different coverage",
    )
    parser.add_argument(
        "--online",
        action="store_true",
        help="Download missing pinned inputs into cache. Reuse subject to terms.",
    )
    a = parser.parse_args()
    home = a.home.resolve()
    cache = a.cache.resolve()
    begin = time.monotonic()
    if home.is_relative_to(cache) or cache.is_relative_to(home):
        parser.error("Keep cache and analysis separate")
    base = a.index.resolve().parent
    if home.is_relative_to(base) or cache.is_relative_to(base):
        parser.error("Keep the cache and outputs outside the checkout")
    marker = home / "core-replay-mode.txt"
    mode = "archives" if a.archives_only else "full"
    if home.exists() and any(home.iterdir()) and (not marker.exists() or marker.read_text() != mode):
        parser.error("Choose an empty analysis home or a matching prior core replay")
    home.mkdir(exist_ok=True, parents=True)
    if not marker.exists():
        marker.write_text(mode)
    os.environ["RENA_HOME"] = str(home)
    from . import common, seao, history, lifecycle

    if common.ROOT != home:
        raise ValueError("Run as a standalone module")
    assemble(home, cache, a.index, a.online, a.archives_only)
    seao.run()
    history.run(archives_only=a.archives_only)
    lifecycle.main()
    d = common.connect()
    try:
        out = evaluate(d)
    finally:
        d.close()
    if not a.archives_only and out != REFERENCE:
        raise AssertionError(out)
    common.save_json(home / "core-results.json", dict(mode=mode, values=out))
    common.checkpoint(
        "core_result", dict(mode=mode, values=out, elapsed=round(time.monotonic() - begin, 2))
    )


if __name__ == "__main__":
    main()
