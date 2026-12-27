"""Compute a narrow set of aggregate tables from the local research database.
It never copies source files, body names, vendor tokens, free text, URLs or document IDs.
The output remains a private staging area pending release review.
"""

import csv
import json
from decimal import Decimal

from .common import IDENTITY, RESULTS, checkpoint, connect, init
from .lifecycle import attach

# Descriptive multi-label rollup. Administrative category and title-only tags are separate.
TAGS = {
    "Construction": r"\b(construction|reconstruction|chantier|batiment|building|renovation|agrandissement|refection)\b",
    "Road maintenance": r"chauss|asphalt|pavage|resurfac|entretien (routier|de (la route|routes?|la voirie|voirie))|road repair|pothole|revetement bitumineux|nids? de poule",
    "Snow and ice": r"deneig|neige|deglac|snow|winter maintenance|epandage d abrasif|sel de voirie",
    "Health staffing": r"main d ?oeuvre independante|personnel (infirmier|de soins|soignant)|agence.*(soin|sante)|nursing staff|infirmier.*agence",
    "Waste": r"residuell|ordure|dechet|waste|recycl|matiere.*organique|ecocentre",
    "IT services": r"(informatique|cybersecur|logiciel|technologies? de l information|infonuag|software|progiciel|information technology)",
    "Engineering": r"ingenier|ingenieur|engineering|genie civil|genie conseil|plans et devis",
    "Security": r"gardiennage|agent.*securite|security guard|service.*securite physique|alarme.*intrusion",
    "Facilities": r"entretien menager|concierg|nettoyage|janitorial|gestion (des immeubles|immobiliere)|housekeeping",
    "Temporary staffing": r"main d ?oeuvre|personnel temporaire|location de personnel|temporary staff|placement de personnel|ressources de remplacement",
    "Transportation": r"\b(transport|transports|autobus|navette|transportation|transit|traversier|metro|minibus|taxi)\b",
    "Professional services": r"services? professionnels?|professional services?|services? (conseils?|juridiques?|comptables?)|honoraires",
    "Equipment supply": r"(fourniture|achat|acquisition|purchase|supply).*(equipement|vehicule|appareil|materiel|machine|camion|equipment|outil)",
    "Remediation": r"decontamin|assainissement|remediat|rehabilitation.*(terrain|sol|environnement)|sols? contamin|desamiant|amiante|asbestos",
}


def work(d):
    stage = RESULTS / "aggregate"
    stage.mkdir(exist_ok=True, parents=True)

    def rows(sql, params=()):
        z = d.execute(sql, params)
        return [dict(zip([c[0] for c in z.description], r)) for r in z.fetchall()]

    def read(f):
        ans = []
        with f.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                row = {}
                for k, v in r.items():
                    try:
                        row[k] = (int if v.isdigit() else float)(v)
                    except (ValueError, TypeError):
                        row[k] = v or None
                ans.append(row)
        return ans

    def fact(sql):
        return d.execute(sql).fetchone()[0]

    t = {}
    t["stock"] = rows(
        "select as_of as dt,official_stock as official,censored_projection as reconstructed,current_only as live,positive_span as observed,broad_projection as broad from coverage_by_stock order by as_of"
    )
    t["snapshots"] = rows("select observed as dt,partial,n_rows n from snapshots order by observed")
    t["history"] = rows("select * from history_coverage order by 1")
    t["status"] = rows("""select year(listed) yr,count(*) n,countif(ever_provisional) provisional,
      countif(gap) with_gap,countif(next_full<=scheduled_end) early
      from study_periods where listed>=date '2021-12-27' group by 1 order by 1""")
    d.execute("""create or replace temp table matrix as
        select l.raw_id,year(award_on) yr,coalesce(l.category,'unclassified') sector,l.neq,l.resolved,l.amount,l.signed_field,
           case upper(left(l.buyer_fsa,1)) when 'G' then 'G' when 'H' then 'H' when 'J' then 'J' else 'Other or missing' end as postal,
           block_key(l.title) title_,not(c.repeated_roster or c.broad_hint or c.equal_key or c.high_ratio or c.factor_of_ten or c.amount_is_id) keep_,
           c.amount_is_id,c.repeated_roster, exists(select 1 from historical_intervals a where a.neq=l.resolved) ever_
        from ledger l join contract_support c using(raw_id)""")
    fields = """count(*) n,count(neq) as explicit,count(resolved) supported,count(signed_field) with_date,
          count(amount) priced,round(sum(amount),2) cad,round(sum(amount) filter(keep_),2) stress,
          countif(keep_) retained,countif(repeated_roster) repeated,countif(ever_) historical"""
    t["year"] = rows("select yr," + fields + " from matrix group by yr order by yr")
    t["access"] = rows("select postal," + fields + " from matrix group by postal order by postal")
    t["sector"] = rows("select sector," + fields + " from matrix group by sector order by n desc")
    # Historical-ID cross-classifications stay private to prevent small-cell deductions.
    t["tags"] = []
    for tag, pattern in TAGS.items():
        rec = rows("select " + fields + " from matrix where regexp_matches(title_,?)", [pattern])[0]
        if rec["n"] >= 100:
            t["tags"].append(dict(label=tag, **rec))
    for tbl in ("access", "sector", "tags", "year"):
        for r in t[tbl]:
            r.pop("historical", None)
    t["method"] = rows("select method_id as label,count(*) n from ledger group by 1 order by 2 desc")
    t["events"] = rows("""with years as (select distinct year(award_on) yr from ledger)
     select yr,(select count(*) from direct_flags where year(award_on)=yr) screened,
      (select count(*) from reviewed_bid_events where year(close_day)=yr) deadlines,
      (select count(*) from change_flags where year(changed_on)=yr) amendments
      from years order by yr""")
    t["coverage"] = (
        rows("""select yr,records,notices,suppliers,explicit_ids,supported_ids,with_amount,differing_date,changing_id,with_start,with_end
       from activity_coverage order by yr""")
    )
    t["lenses"] = (
        rows("""select measure as label,lines as n,priced,round(cad,2) as cad,direct_lines,change_lines
       from financial_lenses where left(measure,2) in ('01','03','04','05','06','07','08') order by measure""")
    )
    t["lenses"] += (
        rows("""select subset as label,n_rows n,priced,round(face_cad,2) as cad,direct_lines,change_lines from support_lenses
       where subset in ('contract_clock','award_only','broad_plus_roster','without_roster_repeats') order by 1""")
    )
    t["actors"] = read(RESULTS / "statistics/buyer_coverage.csv")
    t["graph"] = (
        rows("""select case when finding='continuity' then 'Continuity' else 'Other regulatory links' end as label,
       count(*) n,count(distinct to_neq) recipients from public_relationships group by 1 order by 1""")
    )
    t["retrieval"] = rows(
        """select model as label, sum(positive_count) as tests,sum(found_5) as k5,sum(found_10) as k10,
       sum(found_30) as k30 from read_csv_auto(?) group by 1 order by 1""",
        [str(RESULTS / "retrieval_diagnostics.csv")],
    )
    diagnostics = json.loads((IDENTITY / "linkage_diagnostics.json").read_text())
    t["validation"] = [
        dict(
            design=key,
            unit_count=diagnostics["n"],
            positives=diagnostics["positive"],
            **diagnostics[key],
        )
        for key in ["lexical", "dated_lexical", "heldout", "purged"]
    ]
    for prefix in ("primary", "expanded"):
        path = RESULTS / "statistics" / ("" if prefix == "primary" else "expanded")
        if not (path / "estimates.csv").exists():
            continue

        def select(fn, cols, pred=lambda x: True):
            return [{k: r[k] for k in cols.split()} for r in read(path / (fn + ".csv")) if pred(r)]

        # Exclude exact contributions that could identify a single supplier.
        t[prefix + "_estimates"] = select(
            "estimates",
            "horizon measure n anchor control delta med_delta ci_low ci_high sign_p q_BH",
            lambda r: r["measure"] in ("any", "contracts", "buyers") and r["n"] >= 10,
        )
        t[prefix + "_path"] = select(
            "path", "horizon lo hi n anchor_contracts control_contracts delta_contracts ci_low ci_high"
        )
        t[prefix + "_pretrend"] = select(
            "pretrend",
            "horizon measure style n earlier_gap recent_gap change ci_low ci_high sign_p q_BH",
            lambda r: r["n"] >= 10,
        )
        t[prefix + "_sensitivity"] = select(
            "sensitivity",
            "style days buffer sample n anchor_contracts control_contracts delta_contracts anchor_any control_any delta_any",
            lambda r: r["n"] >= 10,
        )
        t[prefix + "_all"] = select(
            "all_first_entries",
            "horizon suppliers no_history with_post post_lines active active_with_post",
        )
    metrics = {
        "n": "count(*) from ledger",
        "notices": "count(distinct ocid) from ledger",
        "suppliers": "count(distinct supplier_key) from ledger",
        "identities": "count(distinct resolved) from ledger",
        "reported": "count(distinct neq) from ledger",
        "direct": "count(*) from direct_flags",
        "direct_neq": "count(distinct neq) from direct_flags",
        "direct_cad": "round(sum(amount),2) from direct_flags",
        "amendments": "count(*) from change_scope where nature='amendment'",
        "transactions": "count(*) from change_scope where nature!='amendment'",
        "change_hits": "count(*) from change_flags",
        "change_contracts": "count(distinct raw_id) from change_flags",
        "late_changes": "count_if(days_later>60) from change_flags",
        "earlier": "count(*) from continuing",
        "ends": "count_if(nominal_tail) from continuing",
        "after60": "count_if(end_in_screen_after60) from continuing",
        "terminal": "count_if(end_in_screen_after60 and terminal_field) from continuing",
        "bids": "count(*) from bid_scope where evidence='bid'",
        "deadline_hits": "count(*) from reviewed_bid_events",
        "opened_before": "count_if(process_opened_before) from reviewed_bid_events",
        "exact_awards": "count(neq) from historical_awards",
        "any_awards": "count(*) from historical_awards",
        "history_ids": "count(distinct resolved) from historical_awards",
        "screened_union": "count(distinct raw_id) from event_crosswalk",
        "schedule_only": "count(*) from scheduled_only",
        "publication": "count(distinct raw_id) filter(release_proxy) from first_reporting",
        "package": "count(distinct raw_id) filter(package_proxy) from first_reporting",
        "date_only": "count(*) from ledger where signed_field is null",
        "case_graph": "count(*) from public_relationships",
        "alias": "count(*) from alias_reviews",
        "alias_moves": "count(*) from anchor_switches",
        "usable_edges": "count(*) from registry_edges where quality='usable'",
        "related": "count(*) from distinct_linked_business",
        "claim_count": "count(*) from annotated_claims",
        "nm": "count(*) from named_mentions",
        "provisional": "countif(ever_provisional) from study_periods",
        "early": "count(*) from schedule_tails",
        "gaps": "countif(gap) from study_periods",
        "with_snapshot_id": "count(*) from observations where neq is not null",
        "coverage_neq": "count(neq) from ledger",
        "supported_neq": "count(resolved) from ledger",
        "title_coverage": "count(title) from ledger",
        "changes_dated": "count(*) from change_scope where changed_on is not null",
        "differing_date": "count(*) from ledger where signed_field<>award_on",
        "nominal": "round(sum(amount),2) from ledger",
        "broad": "round(sum(amount),2) from matrix where keep_",
        "full_dates": "count(*) from snapshots where not partial",
        "partial_dates": "count(*) from snapshots where partial",
        "current": "max_by(n_rows,observed) from snapshots",
        "snapshot_rows": "count(*) from observations",
        "prices": "count(amount) from ledger",
        "groups": "count(*) from group_repeats",
        "rosters": "countif(repeated_roster) from contract_support",
        "dated": "count(signed_field) from ledger",
    }
    t["totals"] = [{name: fact("select " + sql) for name, sql in metrics.items()}]
    for k, data in t.items():
        if not data:
            continue
        with (stage / (k + ".csv")).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=data[0].keys())
            w.writeheader()
            w.writerows(data)

    def encoded(obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return str(obj)

    (stage / "aggregate.json").write_text(
        json.dumps(t, ensure_ascii=False, sort_keys=True, default=encoded, allow_nan=False, indent=1)
        + "\n",
        encoding="utf-8",
    )
    return t


def main():
    init()
    d = connect()
    attach(d)
    t = work(d)
    checkpoint("aggregate", {k: len(v) for k, v in t.items()})
    d.close()


if __name__ == "__main__":
    main()
