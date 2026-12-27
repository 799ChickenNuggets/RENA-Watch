"""Build the stand-alone publication copy from reviewed aggregate tables, never from row-level files."""

import argparse
import json
from importlib.resources import files
from pathlib import Path


def render(source, dest):
    js = json.loads(Path(source).read_text(encoding="utf-8"))
    data = (
        json.dumps(js, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    frame = files("rena_watch").joinpath("dashboard.html").read_text(encoding="utf-8")
    if frame.count("@@DATA@@") != 1:
        raise ValueError("Template integrity")
    dest = Path(dest)
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(frame.replace("@@DATA@@", data), encoding="utf-8")


def main():
    arg = argparse.ArgumentParser()
    arg.add_argument("--source", default="reports/data/aggregate.json")
    arg.add_argument("--dest", default="reports/dashboard.html")
    a = arg.parse_args()
    render(a.source, a.dest)


if __name__ == "__main__":
    main()
