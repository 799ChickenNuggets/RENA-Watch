"""Build source-observed intervals. A projected end is never an observed legal reinstatement."""

import csv
import json
import re
from datetime import date
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from lxml import etree as ET

from .common import HISTORY, IDENTITY, RAW, checkpoint, connect, count, export, init
from .identity import macros, name_key, normalize_neq


def records(archives_only=False):
    hist = RAW / "archive/historical_rena.csv"
    if hist.exists():
        with hist.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)
    if archives_only:
        return
    for f, ident in [
        (RAW / "rena/rena.json", "quebec"),
        (RAW / "amp/liste.xml", "amp"),
    ]:
        u = json.loads(Path(str(f) + ".receipt").read_text())["url"]
        if f.suffix == ".json":
            j = json.loads(f.read_text())["rena"]
            dt = j["@attributes"]["date"]
            rows = j["inscription"]
            mirror = ET.parse(
                RAW / "rena/liste_xml.xml", parser=ET.XMLParser(resolve_entities=False, no_network=True)
            ).getroot()
            assert dt == mirror.get("date") and len(rows) == len(mirror)
            assert all(
                all(
                    (a[k] or "").strip() == (b.findtext(k) or "").strip()
                    for k in ("NEQ", "Nom_entreprise", "Inscription_registre", "Fin_inadmissibilite")
                )
                for a, b in zip(rows, mirror)
            )
        else:
            top = ET.parse(f, parser=ET.XMLParser(resolve_entities=False, no_network=True)).getroot()
            dt = top.get("date")
            rows = [{c.tag: c.text or "" for c in node} for node in top]
        for no, r in enumerate(rows, 1):
            yield dict(
                r,
                snapshot_id=ident + "-" + dt[:10].replace("-", ""),
                observed_date=dt[:10],
                partial="0",
                date_basis="embedded",
                row_number=str(no),
                page="",
                source_url=u,
            )


def parse_date(v):
    try:
        return date.fromisoformat(v)
    except (ValueError, TypeError):
        return None


def extract(archives_only=False):
    rows = []
    names = set()
    for r in records(archives_only):
        n = normalize_neq(r["NEQ"])
        name = r["Nom_entreprise"].strip()
        ek = n or "unresolved:" + name_key(name)
        reg = parse_date(r["Inscription_registre"])
        end = parse_date(r["Fin_inadmissibilite"])
        observed = parse_date(r["observed_date"])
        kind = (
            "provisional"
            if "provisoire" in (r["Decision_AMP"] + " " + r["Fin_inadmissibilite"]).lower()
            else "definitive"
            if end
            else "unknown"
        )
        labels = r["Informations_complementaires"].strip().splitlines()
        if labels and re.search(r"(?i)autre[s]? nom[s]? utilis", labels[0]):
            for label in labels[1:]:
                if label.strip():
                    names.add((ek, label.strip(), observed, "rena_other"))
        names.add((ek, name, observed, "rena_name"))
        rows.append(
            dict(
                entity=ek,
                neq=n,
                legal_name=name,
                listed=reg,
                projected_end=end,
                raw_end=r["Fin_inadmissibilite"],
                status=kind,
                reason=r["Decision_AMP"].strip(),
                offence=r["Infraction"].strip(),
                category=r["Categorie"],
                observed=observed,
                snapshot=r["snapshot_id"],
                partial=r["partial"] == "1",
                date_basis=r["date_basis"],
                source_url=r["source_url"],
                row_no=int(r["row_number"]),
                page=r.get("page", ""),
            )
        )
    pq.write_table(pa.Table.from_pylist(rows), HISTORY / "observations.parquet", compression="zstd")
    pq.write_table(
        pa.Table.from_pylist(
            [dict(entity=ek, name=n, observed=d, origin=o) for ek, n, d, o in sorted(names)]
        ),
        IDENTITY / "rena_names.parquet",
        compression="zstd",
    )


def run(archives_only=False):
    init()
    extract(archives_only)
    d = connect()
    macros(d)
    d.execute(
        "CREATE OR REPLACE TABLE observations AS SELECT * FROM read_parquet(?)",
        [str(HISTORY / "observations.parquet")],
    )
    d.execute(
        "CREATE OR REPLACE TABLE rena_names AS SELECT * FROM read_parquet(?)",
        [str(IDENTITY / "rena_names.parquet")],
    )
    d.execute("""
    CREATE OR REPLACE TABLE snapshots AS SELECT snapshot,observed,partial,date_basis,source_url,
      count(*) n_rows,count(distinct neq) valid_neq,count(*) filter(status='provisional') n_provisional
      FROM observations GROUP BY ALL;
    CREATE OR REPLACE TABLE periods AS
    WITH g AS (SELECT entity,neq,listed,
      first(legal_name ORDER BY observed DESC,snapshot DESC) legal_name,
      first(projected_end ORDER BY observed DESC,snapshot DESC) scheduled_end,
      min(projected_end) min_end,max(projected_end) max_end,
      min(observed) first_seen,max(observed) last_seen,count(distinct observed) observed_days,
      bool_or(status='provisional') ever_provisional,
      max(observed) filter(status='provisional') last_provisional,
      min(observed) filter(status='definitive') first_definitive,
      first(status ORDER BY observed DESC,snapshot DESC) latest_status,
      first(reason ORDER BY observed DESC,snapshot DESC) reason,
      first(category ORDER BY observed DESC,snapshot DESC) category,
      count(distinct projected_end) end_versions,
      bool_or(not partial) complete_source,
      bool_or(date_basis='embedded') has_embedded_date
      FROM observations GROUP BY entity,neq,listed),
    t AS (SELECT *, (SELECT min(observed) FROM snapshots s WHERE NOT s.partial AND s.observed>g.last_seen) next_full,
        EXISTS(SELECT 1 FROM snapshots s WHERE NOT s.partial AND s.observed BETWEEN g.listed AND g.last_seen
          AND NOT EXISTS(SELECT 1 FROM observations h WHERE h.entity=g.entity AND h.listed=g.listed AND h.observed=s.observed)) gap
      FROM g)
    SELECT *,entity||'/'||listed::varchar period_id,
      least(coalesce(scheduled_end,cast(listed+interval 3 month as date)),next_full-1,date '2026-12-26') screen_end,
      CASE WHEN latest_status='provisional' THEN 'provisional observation only'
           WHEN next_full<=scheduled_end THEN 'disappeared before projected end'
           WHEN next_full>scheduled_end THEN 'expiry compatible with next snapshot'
           ELSE 'right censored' END end_basis,
      null::date actual_termination
    FROM t;
    CREATE OR REPLACE TABLE eligible_screen AS
      SELECT * FROM periods WHERE listed<'2026-12-27' AND screen_end>='2021-12-27';
    CREATE OR REPLACE TABLE schedule_tails AS
      SELECT * FROM periods WHERE next_full<=scheduled_end AND scheduled_end>='2021-12-27';
    CREATE OR REPLACE TABLE overlap_periods AS
    SELECT a.period_id period_a,b.period_id period_b, a.neq,a.listed a_first,b.listed b_first,a.screen_end a_end,b.screen_end b_end
    FROM periods a JOIN periods b ON a.neq=b.neq AND a.listed<b.listed AND b.listed<=a.screen_end;
    """)
    for t in ["periods", "snapshots", "schedule_tails", "overlap_periods"]:
        export(d, f"select * from {t} order by 1,2", HISTORY / (t + ".csv"))
    export(d, "periods", HISTORY / "periods.parquet")
    checkpoint(
        "history",
        {
            t: count(d, t)
            for t in [
                "observations",
                "snapshots",
                "periods",
                "eligible_screen",
                "schedule_tails",
                "overlap_periods",
            ]
        }
        | {
            "in_window": d.execute(
                "select count(distinct neq),count(distinct entity),sum(gap),sum(ever_provisional),sum(end_versions>1) from eligible_screen"
            ).fetchone()
        },
    )
    d.close()


if __name__ == "__main__":
    run()
