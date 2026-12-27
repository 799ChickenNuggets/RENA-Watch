"""Purchasing-body screens with exposure denominators, volume matching and disclosure of small cells.
No score here measures malfeasance. No public ranking is produced.
"""

import csv
import math
import re

from scipy.stats import beta

from .common import RAW, RESULTS, VERIFIED, checkpoint, connect, count, export, init
from .identity import name_key
from .lifecycle import attach, stage
from .statistics import save

BASE = VERIFIED / "quantitative"
SHARED = RESULTS / "statistics"


def municipal_directory(d):
    src = RAW / "municipal/mun_2026.csv"
    with src.open(encoding="utf-8-sig") as f:
        rows = [
            {k: r[k] for k in ("mcode", "munnom", "mpopul", "mdes", "regadm")} for r in csv.DictReader(f)
        ]
    for r in rows:
        r["name"] = name_key(r["munnom"])
        r["pop"] = int(r["mpopul"]) if r["mpopul"].isdigit() else None
        r["region"] = re.sub(r"^.*\((\d\d)\)$", r"\1", r["regadm"])
    import pyarrow as pa

    d.register("md", pa.Table.from_pylist(rows))
    d.execute("""CREATE OR REPLACE TABLE municipal_population AS FROM md""")
    d.unregister("md")


def main():
    init()
    d = connect()
    attach(d)
    municipal_directory(d)
    review = RAW / "annotations/award_reviews.csv"
    d.execute("""CREATE OR REPLACE TABLE award_dispositions(raw_id varchar,period_id varchar,case_id varchar,
        review_day date,outcome varchar,question varchar,identity_assessment varchar,status_assessment varchar,
        legality_assessment varchar,permission_review varchar,review_source varchar,primary key(raw_id,period_id))""")
    if review.exists():
        d.execute(
            "INSERT INTO award_dispositions BY NAME SELECT * FROM read_csv(?,header=true,all_varchar=true)",
            [str(review)],
        )
    stage(
        d,
        "buyer names and coverage",
        r"""
    CREATE OR REPLACE TABLE agency_records AS
     WITH m AS (SELECT name,min(mcode) mcode,min(region) local_region,min(pop) pop FROM municipal_population GROUP BY name HAVING count(*)=1),
     a AS (
      SELECT l.raw_id,l.seao,l.buyer_id,l.buyer,block_key(l.buyer) as org,l.municipal,l.region,l.neq,l.resolved,l.supplier_key,
       l.category,l.amount,l.award_on,l.method,l.reference,l.era,l.title,l.buyer_fsa,
       CASE WHEN l.municipal='1' AND regexp_matches(org,'^(municipalite|paroisse|ville |village |canton |cite )')
        THEN regexp_replace(org,'^(municipalite (de (la )?(paroisse |municipalite |canton |village ))?|ville |village |paroisse |cite |canton )(de |du |des |d )?','')
       END AS place_key,
       CASE WHEN l.municipal='1' AND regexp_matches(org,'transport|mobilite') THEN 'Transit'
          WHEN l.municipal='1' AND place_key IS NOT NULL THEN 'Local government'
          WHEN l.municipal='1' THEN 'Other municipal'
          WHEN regexp_matches(org,'sante|cisss|ciusss|hopital|hospital|hospitalier|soins|chum|chus') THEN 'Health'
          WHEN regexp_matches(org,'scolaire|school board') THEN 'School'
          WHEN regexp_matches(org,'universit|college|cegep|polytechnique') THEN 'Postsecondary'
          WHEN regexp_matches(org,'ministere|secretariat') THEN 'Ministry'
          WHEN regexp_matches(org,'acquisitions gouvernementales') THEN 'Central purchasing'
          WHEN regexp_matches(org,'infrastructures|hydro quebec|societe des alcools|loto quebec') THEN 'Infrastructure or enterprise'
          ELSE 'Other body' END responsibility,
       f.raw_id IS NOT NULL screened, coalesce(f.seen_same_day,false) observed, coalesce(f.award_on=f.listed,false) same_day,
       EXISTS(SELECT 1 FROM periods p WHERE p.neq=l.resolved) ever_listed,
       j.outcome, j.permission_review, j.legality_assessment
       FROM ledger l LEFT JOIN direct_flags f USING(raw_id)
       LEFT JOIN award_dispositions j ON f.raw_id=j.raw_id AND f.period_id=j.period_id)
     SELECT a.*,m.mcode,m.pop,m.local_region, coalesce(nullif(org,''),'id '||buyer_id) unit_name
     FROM a LEFT JOIN m ON a.place_key=m.name;
    CREATE OR REPLACE TABLE agency_profiles AS
     WITH t AS (
      SELECT unit_name,mode(buyer order by buyer) AS label,mode(responsibility order by responsibility) peer_class,
        count(distinct buyer_id) op_ids,count(distinct year(award_on)) years_covered,
        mode(mcode order by mcode) mcode,max(pop) population,
        coalesce(mode(local_region order by local_region),mode(lpad(region,2,'0') ORDER BY region) filter(regexp_full_match(region,'[0-9]{1,2}'))) modal_region,
        count(*) n,count(distinct seao) processes,count(distinct supplier_key) suppliers,count(distinct resolved) identified_suppliers,
        count(distinct resolved) filter(ever_listed) registered_history,countif(ever_listed) history_lines,
        count(distinct resolved) filter(screened) flagged_suppliers,
        count(*) filter(screened) flagged,sum(screened and observed) snapshot_same_day,sum(screened and same_day) award_on_entry,
        count(neq) explicit_n,count(resolved) id_n,count(amount) priced,count(outcome) AS reviewed,
        count(*) FILTER(WHERE outcome='unresolved') AS open_lines,
        count(*) FILTER(WHERE legality_assessment='established') AS supported_bar,
        count(*) FILTER(WHERE permission_review='verified') AS supported_permission,
        sum(amount) known_cad,sum(amount) filter (screened) flagged_cad,median(amount) typical,
        coalesce(countif(category='goods'),0)/count(*) goods,coalesce(countif(category='works'),0)/count(*) works,coalesce(countif(category='services'),0)/count(*) services,
        coalesce(countif(method='direct'),0)/count(*) direct,
        countif(era='renewed')/count(*) renewed,
        coalesce(countif(regexp_full_match(region,'[0-9]{1,2}')),0)/count(*) one_region
      FROM agency_records GROUP BY 1)
     SELECT *,id_n/n identity_coverage,explicit_n/n explicit_coverage,priced/n price_coverage,
       flagged/n screen_rate,flagged/nullif(explicit_n,0) per_neq_row,snapshot_same_day/n observed_rate,
       coalesce(flagged_cad,0)/nullif(known_cad,0) face_value_ratio,
       flagged_suppliers/nullif(identified_suppliers,0) affected_supplier_share,
       flagged-flagged_suppliers repeat_lines,
       CASE WHEN reviewed>0 THEN supported_bar END AS verified_prohibited_awards,
       CASE WHEN reviewed>0 THEN supported_permission END AS verified_scoped_permissions,
       CASE WHEN reviewed=flagged THEN open_lines/n END AS unresolved_rate,
       reviewed/nullif(flagged,0) AS review_coverage
     FROM t;
    CREATE OR REPLACE TABLE buyer_version_audit AS
       SELECT buyer_id,era,count(*) n,count(distinct unit_name) labels,countif(screened) flagged,
        sum(amount) known_cad,min(award_on) since_,max(award_on) through_
       FROM agency_records GROUP BY 1,2;
    """,
    )
    assert count(d, "agency_records") == count(d, "ledger")
    rows = [
        dict(zip([c[0] for c in d.description], r))
        for r in d.execute("select * from agency_profiles order by unit_name").fetchall()
    ]
    peerdata = []
    audit = []
    for r in rows:
        n = int(r["n"])
        f = int(r["flagged"])
        e = int(r["identified_suppliers"])
        k = int(r["flagged_suppliers"])
        r["screen_ci_low"], r["screen_ci_high"] = beta.ppf([0.025, 0.975], f + 0.5, n - f + 0.5)
        if e:
            r["supplier_low"], r["supplier_high"] = beta.ppf([0.025, 0.975], k + 0.5, e - k + 0.5)
        if f == 0 or not e:
            continue
        pool = []
        for c in rows:
            if (
                c["unit_name"] == r["unit_name"]
                or c["peer_class"] != r["peer_class"]
                or not c["identified_suppliers"]
            ):
                continue

            def ld(key):
                return abs(
                    math.log(1 + max(0, float(r[key] or 0))) - math.log(1 + max(0, float(c[key] or 0)))
                )

            def dd(key):
                return abs(r[key] - c[key])

            if ld("n") > math.log(8):
                continue
            if r["population"] and (not c["population"] or ld("population") > math.log(6)):
                continue
            score = (
                ld("n")
                + 0.45 * ld("known_cad")
                + 0.65 * ld("typical")
                + 2 * dd("identity_coverage")
                + dd("one_region")
                + dd("direct")
            )
            score += (
                dd("goods")
                + dd("works")
                + dd("services")
                + dd("price_coverage")
                + dd("renewed")
                + 0.25 * dd("years_covered")
            )
            if r["modal_region"]:
                score += 0.7 * (r["modal_region"] != c["modal_region"])
            if r["population"]:
                score += 0.75 * ld("population")
            pool.append((score, c["unit_name"], c))
        top = sorted(pool)[:15]
        for cost, name, c in top:
            peerdata.append(
                dict(
                    unit=r["unit_name"],
                    comparator=name,
                    distance=cost,
                    n=c["n"],
                    pop=c["population"],
                    supplier_count=c["identified_suppliers"],
                    flagged_suppliers=c["flagged_suppliers"],
                    same_region=r["modal_region"] == c["modal_region"],
                )
            )
        r["matched_buyers"] = len(top)
        r["other_pool_suppliers"] = sum(t[2]["identified_suppliers"] for t in top)
        r["other_pool_flags"] = sum(t[2]["flagged_suppliers"] for t in top)
        if len(top) >= 5:
            r["other_rate_jeffreys"] = (r["other_pool_flags"] + 0.5) / (r["other_pool_suppliers"] + 1)
        audit.append(r)
    save(rows, BASE / "buyer_rates_private.csv")
    save(audit, BASE / "buyers_with_review.csv")
    save(peerdata, BASE / "buyer_comparators.csv")
    export(d, "agency_records", BASE / "agency_records.parquet")
    export(d, "buyer_version_audit", BASE / "buyer_version_audit.csv")
    export(
        d,
        """select peer_class,count(*) units,sum(n) award_lines,sum(explicit_n) explicit_ids, sum(id_n) supported_ids,
      sum(priced) priced,sum(known_cad) known_prices,count(population) local_population_anchors,
      sum(case when op_ids>1 then 1 else 0 end) multiple_buyer_codes
      from agency_profiles group by 1 order by 1""",
        SHARED / "buyer_coverage.csv",
    )
    checkpoint(
        "purchasers",
        dict(
            units=len(rows),
            screened=len(audit),
            pop=sum(r["population"] is not None for r in rows),
            multi_id=sum(r["op_ids"] > 1 for r in rows),
            same_supplier_excess=sum(r["repeat_lines"] for r in rows),
            reviewed=sum(r["reviewed"] for r in rows),
            verified_prohibited_awards=sum(r["supported_bar"] for r in rows)
            if any(r["reviewed"] for r in rows)
            else None,
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
