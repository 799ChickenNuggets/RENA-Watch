import hashlib
import json
import os
import resource
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(os.environ.get("RENA_HOME", "../rena-local")).resolve()
RAW = ROOT / "01_raw_sources"
NORMAL = ROOT / "02_normalized_data"
IDENTITY = ROOT / "03_entity_resolution"
HISTORY = ROOT / "04_temporal_eligibility"
LIFE = ROOT / "05_contract_lifecycles"
GRAPH = ROOT / "06_relationship_graph"
LEADS = ROOT / "07_candidate_findings"
VERIFIED = ROOT / "08_validated_findings"
RESULTS = ROOT / "09_public_research_outputs"
DB = ROOT / "rena_watch.duckdb"
START = "2021-12-27"
END = "2026-12-27"  # exclusive


def init():
    for path in (RAW, NORMAL, IDENTITY, HISTORY, LIFE, GRAPH, LEADS, VERIFIED, RESULTS):
        path.mkdir(parents=True, exist_ok=True)


def connect():
    init()
    db = duckdb.connect(str(DB))
    db.execute(
        "SET threads=4; SET memory_limit='4GB'; SET preserve_insertion_order=false; SET TimeZone='UTC'"
    )
    return db


def export(db, query, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    target = path.with_name(path.name + ".tmp")
    fmt = "parquet,compression zstd" if path.suffix == ".parquet" else "csv,header true"
    if " " not in query.strip():
        query = "from " + query
    db.execute(f"COPY ({query}) TO ? (FORMAT {fmt})", [str(target)])
    target.replace(path)


def filehash(f):
    with open(f, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_json(path, val):
    dest = Path(path)
    temp = dest.with_name(dest.name + ".tmp")
    temp.write_text(json.dumps(val, indent=2, ensure_ascii=False, default=str))
    temp.replace(dest)


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def checkpoint(stage, metrics):
    init()
    p = ROOT / "checkpoints"
    p.mkdir(exist_ok=True)
    rec = {
        "stage": stage,
        "at": stamp(),
        "cpu_seconds": round(time.process_time(), 2),
        "max_rss_native": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "metrics": metrics,
    }
    save_json(p / (stage + ".json"), rec)
    print(json.dumps(rec, ensure_ascii=False, default=str)[:800], flush=True)


def count(db, table):
    return db.sql("select count(*) from " + table).fetchall()[0][0]
