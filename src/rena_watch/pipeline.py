"""Replay a pinned local input set. No source requests. No public files are written."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

STEPS = (
    "req seao history lifecycle match additional documents screen audit similarity overlay reconcile "
    "permission_checks lots networks review statistics authorities linked_activity financial rosters "
    "supplement municipal calendar_audit holdout undated aggregate"
).split()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--home", type=Path, required=True, help="Isolated output with a populated 01_raw_sources"
    )
    ap.add_argument("--start", choices=STEPS, default=STEPS[0])
    ap.add_argument("--through", choices=STEPS, default=STEPS[-1])
    ap.add_argument("--model", type=Path, help="Local pinned ONNX and tokenizer directory")
    ap.add_argument(
        "--reuse-documents", action="store_true", help="Use frozen page and embedding derivatives"
    )
    a = ap.parse_args()
    home = a.home.resolve()
    pack = Path(__file__).resolve().parents[2]
    if pack.name == "RENA-Watch" and home.is_relative_to(pack):
        ap.error("Use a data directory outside the public repository")
    if not (home / "01_raw_sources/seao").is_dir():
        ap.error("Missing SEAO snapshot under 01_raw_sources. Read docs/REPLAY.md first.")
    if STEPS.index(a.start) > STEPS.index(a.through):
        ap.error("Reversed step order")
    env = dict(os.environ, RENA_HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
    logdir = home / "checkpoints/runs"
    logdir.mkdir(parents=True, exist_ok=True)
    tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for name in STEPS[STEPS.index(a.start) : STEPS.index(a.through) + 1]:
        cmd = [sys.executable, "-m", "rena_watch." + name]
        if name == "documents":
            if a.reuse_documents:
                for f in ("pages", "retrieval", "semantic_scores", "inventory"):
                    if not (home / f"02_normalized_data/documents/{f}.parquet").is_file():
                        ap.error("No cached " + f)
                continue
            if not a.model:
                ap.error("Specify --model or --reuse-documents for the curated evidence branch")
            cmd += ["--model", str(a.model.resolve())]
        print("Running", name, flush=True)
        started = time.monotonic()
        path = logdir / (tag + "-" + name + ".log")
        with path.open("w") as stream:
            result = subprocess.run(cmd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        elapsed = round(time.monotonic() - started, 2)
        rec = dict(
            step=name,
            source_log=path.name,
            finished=datetime.now(timezone.utc).isoformat(),
            exit_code=result.returncode,
            wall_seconds=elapsed,
        )
        with (logdir / "steps.jsonl").open("a") as log:
            log.write(json.dumps(rec) + "\n")
        if result.returncode:
            print("Stopped at", name, "see", path, file=sys.stderr)
            raise SystemExit(result.returncode)
        print(name, elapsed, "seconds", flush=True)


if __name__ == "__main__":
    main()
