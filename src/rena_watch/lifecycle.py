"""Assemble a conservative JSON spine. Retain the XML counterpart, revisions and contested keys."""

import json
import re
import time

import pyarrow as pa

from .common import LIFE, NORMAL, RAW, checkpoint, connect, count, export, init
from .identity import macros


def catalogue(d):
    rows = []
    for f in sorted((NORMAL / "seao/meta").glob("*.json")):
        src = f.name[:-5]
        obj = json.loads(f.read_text())
        rec = json.loads((RAW / "seao" / (src + ".receipt")).read_text())
        for member, v in obj["members"].items():
            path = src if member == "file" else member
            dates = re.search(r"(\d{8})_(\d{8})", path)
            kind = (
                "archive"
                if src.startswith("json_mensuel")
                else "xml"
                if path.lower().endswith(".xml")
                else "week"
                if "hebdo" in src.lower()
                else "month"
            )
            rows.append(
                dict(
                    src=src,
                    member="" if member == "file" else member,
                    feed=kind,
                    period_from=dates[1] if dates else None,
                    period_until=dates[2] if dates else None,
                    package=v.get("published"),
                    n_rows=v["rows"],
                    resource_id=rec["resource_id"],
                    url=rec["url"],
                    updated=rec.get("updated") or rec["published"],
                )
            )
    tbl = pa.Table.from_pylist(rows)
    d.register("meta_in", tbl)
    d.execute("""
    CREATE OR REPLACE TABLE seao_sources AS
    WITH m AS (SELECT * EXCLUDE(period_from,period_until),
       try_strptime(period_from,'%Y%m%d')::date lo,try_strptime(period_until,'%Y%m%d')::date hi,
       row_number() over(partition by feed,period_from,period_until order by package desc,updated desc,src) version_rank
       FROM meta_in)
    SELECT *, (feed='month' AND version_rank=1) OR
      (feed='week' AND hi>date '2026-11-30' AND version_rank=1) spine,
      CASE WHEN lo<date '2024-06-01' THEN 'legacy' ELSE 'renewed' END era FROM m;
    """)
    d.unregister("meta_in")
    export(d, "select * from seao_sources order by feed,lo,src,member", LIFE / "source_index.csv")
    bad = d.execute("select src,member from seao_sources where lo is null and feed!='xml'").fetchall()
    if bad:
        raise ValueError(bad[:4])


def attach(d):
    macros(d)
    for name in ["awards", "releases", "bids", "changes", "xml_awards", "xml_changes", "xml_finals"]:
        base = NORMAL / "seao" / name
        d.execute(
            f"create or replace temp view v_{name} as from read_parquet('{str(base).replace(chr(39), chr(39) * 2)}/*.parquet')"
        )
    for path in NORMAL.glob("req_*.parquet"):
        d.execute(
            f"create or replace temp view v_{path.stem} as from read_parquet('{str(path).replace(chr(39), chr(39) * 2)}')"
        )


def stage(d, name, sql):
    t = time.monotonic()
    d.execute(sql)
    print(name, round(time.monotonic() - t, 1), "sec", flush=True)


def main():
    init()
    d = connect()
    attach(d)
    catalogue(d)
    stage(
        d,
        "release index",
        """
    CREATE OR REPLACE TABLE releases AS
    SELECT r.* EXCLUDE(member,opening,closing),s.era,s.hi as extract_end,s.package, s.feed,
        try_cast(r.opening AS date) AS pub_start,try_cast(r.closing AS date) AS close_day,
        try_cast(left(issue,10) AS date) release_day
    FROM v_releases r JOIN seao_sources s ON s.src=r.src AND s.spine;
    CREATE OR REPLACE TABLE processes AS
      SELECT * FROM releases QUALIFY row_number() OVER (PARTITION BY ocid ORDER BY extract_end DESC, issue DESC, row_no DESC,src DESC)=1;
    """,
    )
    stage(
        d,
        "award versions",
        """
    CREATE OR REPLACE TABLE award_versions AS
    SELECT r.era,r.extract_end,r.issue,r.tags,r.status tender_status,a.* EXCLUDE(member,initial,ceiling,revised,award_date,signed,begin_date,end_date,neq),
        a.neq raw_neq,neq_id(a.neq) neq,try_cast(a.initial AS decimal(24,4)) amount,try_cast(a.ceiling AS decimal(24,4)) total_amount,
        try_cast(a.revised AS decimal(24,4)) contract_amount,try_cast(a.award_date AS date) award_on,try_cast(a.signed AS date) signed_field,
        try_cast(a.begin_date AS date) begins,try_cast(a.end_date AS date) ending,
        concat_ws('/',r.era,a.ocid,a.cid) raw_id
    FROM v_awards a JOIN releases r USING(src,row_no,ocid);
    CREATE OR REPLACE TABLE award_variation AS
      SELECT raw_id,count(*) n_obs, count(distinct award_on) n_award_dates,count(distinct neq) n_ids,
       count(distinct amount) n_amounts,count(distinct signed_field) n_sign_dates,
       min(extract_end) seen_first,max(extract_end) seen_last,min(award_on) first_award_field,max(award_on) last_award_field,
       min(signed_field) min_sign,max(signed_field) max_sign,min(ending) min_end,max(ending) max_end,
       bool_or(a_status='cancelled' OR c_status='cancelled') ever_cancelled
       FROM award_versions GROUP BY raw_id;
    CREATE OR REPLACE TABLE release_awards AS
      SELECT * FROM award_versions WHERE a_status IS NOT NULL OR name IS NOT NULL
      QUALIFY row_number() OVER(PARTITION BY raw_id ORDER BY extract_end DESC,issue DESC,row_no DESC,src DESC,neq NULLS LAST,amount DESC,name)=1;
    """,
    )
    # Keep unmatched archival lots visible. Modern records take precedence for the whole process.
    stage(
        d,
        "SEAO migration",
        """
    CREATE OR REPLACE TABLE superseded AS
    WITH modern AS (SELECT ocid,count(*) FILTER(a_status='active') current_n FROM release_awards WHERE era='renewed' GROUP BY 1)
    SELECT l.raw_id,l.ocid,l.cid,l.neq,l.name,l.award_on,l.amount,m.current_n,
      EXISTS(SELECT 1 FROM release_awards n WHERE n.era='renewed' AND n.ocid=l.ocid AND l.neq=n.neq) same_neq,
      EXISTS(SELECT 1 FROM release_awards n WHERE n.era='renewed' AND n.ocid=l.ocid AND l.award_on=n.award_on AND l.amount=n.amount) same_date_amount
    FROM release_awards l JOIN modern m USING(ocid) WHERE l.era='legacy';
    CREATE OR REPLACE TABLE contracts AS
    WITH selected AS (
        SELECT l.* FROM release_awards l ANTI JOIN superseded h USING(raw_id)
    )
    SELECT l.*,split_part(l.ocid,'-',3) seao, v.* EXCLUDE(raw_id),
      r.buyer_id, r.buyer, r.municipal, r.buyer_locality, r.buyer_fsa, r.reference, r.title, r.method, r.detail,
      r.rationale, r.category,r.subcat,r.item,r.class_code,r.region,r.pub_start,r.close_day,r.url, r.release_day,
      coalesce(l.a_status='active' AND coalesce(l.c_status,'') NOT IN ('cancelled','pending')
         AND coalesce(l.tender_status,'') NOT IN ('cancelled','withdrawn','unsuccessful'),false) active_award,
      coalesce(l.award_on>=DATE '2021-12-27' AND l.award_on<DATE '2026-12-27',false) in_window
    FROM selected l JOIN award_variation v USING(raw_id) JOIN releases r ON l.src=r.src AND l.row_no=r.row_no AND l.ocid=r.ocid;
    CREATE OR REPLACE TABLE scope AS SELECT * FROM contracts WHERE in_window AND active_award;
    """,
    )
    stage(
        d,
        "bid index",
        """
    CREATE OR REPLACE TABLE bidder_versions AS
    SELECT b.* EXCLUDE(member,neq,bid_price),neq_id(b.neq) neq,try_cast(b.bid_price AS decimal(24,6)) bid_amount,
       r.era,r.extract_end,r.issue,r.close_day,r.pub_start,r.method,r.status,r.buyer,r.reference,r.title,r.url,
       coalesce(neq_id(b.neq),'name:'||nullif(block_key(b.name),''),'party:'||b.fo) bidder_key
    FROM v_bids b JOIN releases r USING(src,row_no,ocid) WHERE coalesce(r.method,'')!='direct';
    CREATE OR REPLACE TABLE bids AS
    SELECT * FROM bidder_versions
    QUALIFY row_number() OVER(PARTITION BY ocid,bidder_key ORDER BY
       (evidence='bid') DESC,(close_day IS NOT NULL) DESC, extract_end DESC,issue DESC,row_no DESC,src DESC,lot,bid_amount DESC,fo)=1;
    CREATE OR REPLACE TABLE bid_scope AS SELECT * FROM bids WHERE close_day BETWEEN DATE '2021-12-27' AND DATE '2026-12-26';
    """,
    )
    stage(
        d,
        "change index",
        """
    CREATE OR REPLACE TABLE change_versions AS
    SELECT a.* EXCLUDE(member,amount,change_date),try_cast(a.amount as decimal(24,4)) amount,try_cast(a.change_date as date) changed_on,
      r.extract_end,r.era,r.issue,concat_ws('/',r.era,a.ocid,a.cid) raw_id
    FROM v_changes a JOIN releases r USING(src,row_no,ocid);
    CREATE OR REPLACE TABLE change_log AS
      SELECT v.* FROM change_versions v ANTI JOIN superseded s USING(raw_id)
      QUALIFY row_number() over(partition by raw_id,nature,coalesce(change_id,concat_ws('|',changed_on,reason,amount))
      ORDER BY extract_end DESC,issue DESC,row_no DESC,src DESC,changed_on,reason)=1;
    CREATE OR REPLACE TABLE change_scope AS SELECT * FROM change_log WHERE changed_on BETWEEN DATE '2021-12-27' AND DATE '2026-12-26';
    """,
    )
    stage(
        d,
        "xml ledger",
        r"""
    CREATE OR REPLACE TABLE xml_award_history AS
      WITH x AS (
        SELECT * EXCLUDE(neq,award_date,initial,closing),neq_id(neq) neq,
            try_cast(award_date AS date) award_on,try_cast(closing AS date) close_day,try_cast(initial AS decimal(24,4)) amount,
            try_strptime(regexp_extract(member,'_(\d{8})\.xml$',1,'i'),'%Y%m%d')::date batch,
            contains(lower(member),'revision') revision
        FROM v_xml_awards)
      SELECT *,dense_rank() over(partition by seao order by batch desc,revision desc,row_no desc,src desc,member desc) version_rank FROM x;
    CREATE OR REPLACE TABLE xml_winners AS SELECT * FROM xml_award_history WHERE version_rank=1 AND winner='1';
    CREATE OR REPLACE TABLE xml_finals AS SELECT * FROM v_xml_finals;
    CREATE OR REPLACE TABLE xml_changes AS SELECT * FROM v_xml_changes;
    """,
    )
    stage(
        d,
        "cross-format checks",
        """
    CREATE OR REPLACE TABLE xml_validation AS
    WITH x AS (
       SELECT DISTINCT seao,neq,award_on,round(amount,2) amount FROM xml_winners
       WHERE award_on BETWEEN DATE '2021-12-27' AND DATE '2024-05-31' AND neq IS NOT NULL),
    j AS (SELECT DISTINCT split_part(ocid,'-',3) seao,neq,award_on,round(amount,2) amount
         FROM release_awards WHERE era='legacy' AND a_status='active' AND neq IS NOT NULL
         AND award_on BETWEEN DATE '2021-12-27' AND DATE '2024-05-31')
    SELECT coalesce(x.seao,j.seao) seao,coalesce(x.neq,j.neq) neq,coalesce(x.award_on,j.award_on) award_on,
           coalesce(x.amount,j.amount) amount,
           CASE WHEN x.seao IS NULL THEN 'JSON only' WHEN j.seao IS NULL THEN 'XML only' ELSE 'both' END formats
    FROM x FULL JOIN j ON x.seao=j.seao AND x.neq=j.neq AND x.award_on=j.award_on AND x.amount IS NOT DISTINCT FROM j.amount;
    """,
    )
    for t in ["scope", "contracts", "bids", "change_log", "superseded", "xml_validation"]:
        export(d, t, LIFE / (t + ".parquet"))
    checkpoint(
        "lifecycle",
        {
            k: count(d, k)
            for k in [
                "releases",
                "processes",
                "award_versions",
                "release_awards",
                "superseded",
                "contracts",
                "scope",
                "bids",
                "bid_scope",
                "change_log",
                "change_scope",
                "xml_winners",
            ]
        }
        | dict(
            rollup=d.execute(
                "SELECT COUNT(DISTINCT neq),sum(amount),count(amount),sum(neq IS NULL),sum(n_ids>1) FROM scope"
            ).fetchone()
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
