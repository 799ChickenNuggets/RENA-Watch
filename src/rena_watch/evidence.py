"""Read a curated TSV of public-source URLs into the offline evidence cache."""

import csv
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __package__:
    from .fetch import fetch, now
else:
    from fetch import fetch, now


def collect(root, listing):
    def one(row):
        if not row or row[0].startswith("#"):
            return
        path, url, *desc = row
        p = root / path
        if not p.resolve().is_relative_to(root.resolve()):
            raise ValueError(path)
        try:
            v = fetch(
                url,
                p,
                meta={
                    "dataset": path.split("/")[0],
                    "name": desc[0] if desc else path,
                    "license": desc[1] if len(desc) > 1 else "check terms, private evidence only",
                },
            )
            print(path, v["bytes"], flush=True)
        except Exception as e:
            print("FAILED", now(), path, str(e)[:230], flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(one, csv.reader(listing.open(), delimiter="\t")))


if __name__ == "__main__":
    collect(Path(sys.argv[1]), Path(sys.argv[2]))
