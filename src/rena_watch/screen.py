"""Materialize separately timed acts and unresolved conditions, never a 'guilty' variable."""

import pyarrow as pa

from .common import GRAPH, HISTORY, LEADS, NORMAL, RAW, checkpoint, connect, count, export, init
from .eligibility import Status
from .lifecycle import attach, stage


def load(d, table, path, fmt):
    if not path.exists():
        return False
    if fmt == "csv":
        d.execute(
            f"create or replace table {table} as from read_csv(?,header=true,all_varchar=true,sample_size=-1,strict_mode=true)",
            [str(path)],
        )
    else:
        d.execute(f"create or replace table {table} as from read_parquet(?)", [str(path)])
    return True


def link_decisions(d):
    # Candidate generation, not status imputation. Do not privilege dates over identity.
    if not load(d, "document_pages", NORMAL / "documents/pages.parquet", "parquet"):
        return
    load(d, "document_retrieval", NORMAL / "documents/retrieval.parquet", "parquet")
    d.execute("""
    CREATE OR REPLACE TABLE amp_links AS
    WITH i AS (SELECT doc_id,source_date_hint::date dt,title,content,url,block_key(left(content,460)) stub FROM document_pages
        WHERE doc_id LIKE 'exc-___'),
    a AS (SELECT DISTINCT a.nm,a.entity FROM anchors_names a WHERE length(nm)>7),
    named AS (
       SELECT i.doc_id,i.dt,i.title,i.url,a.entity,
         min(instr(' '||i.stub||' ',' '||a.nm||' ')) pos,
         first(a.nm order by instr(' '||i.stub||' ',' '||a.nm||' '),length(a.nm) desc,a.nm) found_name
       FROM i JOIN a ON contains(' '||i.stub||' ',' '||a.nm||' ') GROUP BY ALL),
    near_pairs AS (
      SELECT i.*,p.period_id,p.listed,p.legal_name,p.ever_provisional,p.first_definitive,i.dt-p.listed day_difference,
         count(*) over(partition by i.doc_id) alternatives,
         row_number() over(partition by i.doc_id order by i.pos,length(i.found_name) desc,abs(i.dt-p.listed),i.entity,p.period_id) best
       FROM named i JOIN periods p USING(entity)
       WHERE abs(i.dt-p.listed)<=185)
      SELECT *,case when best>1 then 'alternative' when day_difference=0 then 'name + same date'
           when ever_provisional then 'possible status transition' else 'date review' end evidence_type
       FROM near_pairs;
    CREATE OR REPLACE TABLE decision_coverage AS
      SELECT p.*,i.doc_id AS linked_document,i.dt AS decision_date_candidate,i.url AS decision_url,
        i.evidence_type AS decision_match,i.alternatives
      FROM periods p LEFT JOIN amp_links i ON p.period_id=i.period_id AND i.best=1
      QUALIFY row_number() over(partition by p.period_id order by abs(i.day_difference),i.doc_id)=1;
    """)
    export(d, "select * from amp_links order by doc_id,best", HISTORY / "amp_decision_links.csv")
    export(d, "decision_coverage", HISTORY / "decision_coverage.parquet")


def main():
    init()
    d = connect()
    attach(d)
    for t, p in [
        ("legal_rules", RAW / "legal/legal_rules.csv"),
        ("gazette_permissions", RAW / "legal/gazette_permissions.csv"),
        ("treasury_permissions", RAW / "legal/treasury_permissions.csv"),
        ("official_counts", RAW / "archive/annual_counts.csv"),
        ("staffing_six", RAW / "archive/benchmark_six.csv"),
        ("portal_facts", RAW / "portal/seao_observations.csv"),
    ]:
        load(d, t, p, "csv")
    link_decisions(d)
    d.register(
        "classes",
        pa.Table.from_pylist([{"status_code": s.name, "interpretation": s.value} for s in Status]),
    )
    d.execute("CREATE OR REPLACE TABLE status_vocabulary AS FROM classes")
    stage(
        d,
        "legal overlay",
        """
    CREATE OR REPLACE TABLE status_observations AS
      SELECT *,CASE WHEN neq IS NULL OR listed IS NULL THEN 'UNKNOWN'
        WHEN status='provisional' THEN 'PROVISIONAL'
        WHEN status='definitive' AND observed BETWEEN listed AND projected_end THEN 'DEFINITIVE'
        ELSE 'UNCERTAIN' END status_code
      FROM observations;
    CREATE OR REPLACE TABLE study_periods AS
     SELECT p.*,CASE WHEN ever_provisional OR listed IS NULL THEN NULL ELSE listed+60 END day_60,
       CASE WHEN ever_provisional OR listed IS NULL THEN NULL ELSE listed+61 END after_60,
       CASE WHEN ever_provisional THEN 'verify conversion or removal, no automatic clock'
         WHEN listed<DATE '2021-12-27' THEN 'historical entry, check original law'
         WHEN listed<DATE '2022-06-02' THEN 'OLD-DEFAULT' WHEN listed<DATE '2022-12-02' THEN 'REN-DEFAULT-1' ELSE 'REN-DEFAULT-2' END clock_rule,
       CASE WHEN latest_status='provisional' THEN 'provisional observation only'
         WHEN gap OR ever_provisional OR end_versions>1 OR next_full<=scheduled_end THEN 'qualification required'
         ELSE 'schedule screen' END trajectory
     FROM eligible_screen p;
    CREATE OR REPLACE TABLE coverage_by_stock AS
      SELECT k.fiscal_year,k.as_of::date as as_of,k.official_stock::int official_stock,
        (SELECT count(distinct p.neq) FROM periods p WHERE k.as_of::date BETWEEN p.listed AND p.screen_end) censored_projection,
        (SELECT count(distinct p.neq) FROM periods p WHERE k.as_of::date BETWEEN p.listed AND p.max_end) broad_projection,
        (SELECT count(distinct o.neq) FROM observations o WHERE o.observed=(SELECT max(observed) FROM observations)
          AND k.as_of::date BETWEEN o.listed AND o.projected_end) current_only,
        (SELECT count(distinct p.neq) FROM periods p WHERE k.as_of::date BETWEEN p.listed AND least(p.last_seen,p.screen_end)) positive_span,
        k.source_url,k.pdf_page FROM official_counts k;
    """,
    )
    stage(
        d,
        "commitments and submissions",
        """
    CREATE OR REPLACE TABLE direct_flags AS
      SELECT c.*,p.period_id,p.listed,p.screen_end,p.first_seen,p.last_seen,p.next_full,p.scheduled_end,
             p.ever_provisional,p.gap,p.end_basis,p.latest_status,p.first_definitive,
             c.award_on-p.listed day_since_entry,
             EXISTS(SELECT 1 FROM observations h WHERE h.neq=c.resolved AND h.listed=p.listed AND h.observed=c.award_on) seen_same_day,
             CASE WHEN c.award_on=p.listed THEN 'same civil date, order unknown'
                  WHEN p.ever_provisional OR p.gap THEN 'transition uncertainty'
                  WHEN c.award_on>p.last_seen THEN 'positive then blind interval'
                  WHEN c.award_on<p.first_seen THEN 'retrospective'
                  ELSE 'within observed span' END clock_class,
             CASE WHEN c.award_on<'2022-06-02' THEN 'OLD-BAR' ELSE 'REN-BAR' END rule_id
       FROM ledger c JOIN study_periods p ON c.resolved=p.neq AND c.award_on BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE scheduled_only AS
     SELECT c.raw_id,c.seao,c.reference,c.amount,c.award_on,c.neq,c.resolved,c.buyer,c.name,c.url,
        p.period_id,p.listed,p.screen_end,p.last_seen,p.next_full,p.scheduled_end,p.max_end
      FROM ledger c JOIN study_periods p ON p.neq=c.resolved AND c.award_on BETWEEN p.listed AND p.max_end
      WHERE c.award_on>p.screen_end;
    CREATE OR REPLACE TABLE bid_flags AS
     SELECT b.*,p.period_id,p.listed,p.screen_end,p.last_seen,p.next_full,p.ever_provisional,b.close_day-p.listed age_days,
       b.pub_start<p.listed process_opened_before,
       CASE WHEN b.status='cancelled' THEN 'cancelled process'
         WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid AND l.resolved=b.neq) THEN 'reported winner'
         WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid) THEN 'another winner'
         ELSE 'no linked award' END outcome,
       null::timestamp submission_time,'obtain actual time' submission_status
       FROM bid_scope b JOIN study_periods p ON p.neq=b.neq AND b.close_day BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE change_flags AS
      SELECT c.*,a.neq,a.resolved,a.method_id,a.name,a.seao,a.reference,a.buyer,a.award_on,a.ending,a.amount initial_value,
        a.total_amount,a.contract_amount,a.url,p.period_id,p.listed,p.last_seen,p.next_full,p.screen_end,p.day_60,p.after_60,p.ever_provisional,
        c.changed_on-p.listed days_later,c.changed_on>=p.after_60 past_sixty,
        CASE WHEN regexp_matches(block_key(c.reason),'prolong|renouvel|extension|option') THEN 'time or option clue'
             WHEN regexp_matches(block_key(c.reason),'hausse|augmentation|ajout|supplementaire|surplus') THEN 'amount or volume clue'
             ELSE 'other instrument' END wording
        FROM change_scope c JOIN resolved_contracts a USING(raw_id)
         JOIN study_periods p ON a.resolved=p.neq AND c.changed_on BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE change_text_profile AS
      WITH r AS (SELECT nature,raw_id,reason,amount,block_key(reason) nm FROM change_scope)
      SELECT nature,count(*) records,count(distinct raw_id) contracts,count(amount) with_value,
       count(reason) with_text,sum(regexp_matches(nm,'prolong|extension')) extensions,
       sum(regexp_matches(nm,'renouvel')) renewals,sum(regexp_matches(nm,'option')) options,
       sum(regexp_matches(nm,'bon de commande|commande supplementaire|purchase order')) orders,
       sum(regexp_matches(nm,'nouveau contrat|nouvelles prestations|contrat supplementaire')) new_terms,
       sum(regexp_matches(nm,'augmentation|ajout|supplementaire|hausse|surplus')) increase_terms,
       sum(regexp_matches(nm,'sous traitan|sous contrat|subcontract')) sub_terms
      FROM r GROUP BY 1;
    """,
    )
    stage(
        d,
        "previous contracts",
        """
    CREATE OR REPLACE TABLE continuing AS
      SELECT l.raw_id,l.seao,l.reference,l.ocid,l.name,l.neq,l.resolved,l.method_id,l.buyer,l.buyer_id,l.category,l.title,l.amount,l.total_amount,
        l.contract_amount,l.award_on,l.begins,l.ending,l.c_status,l.in_window,l.url,l.seen_first,l.seen_last,
        p.period_id,p.listed,p.screen_end,p.first_seen,p.last_seen,p.next_full,p.day_60,p.after_60,p.clock_rule,p.ever_provisional,p.gap,
        p.listed-l.award_on age_at_listing,l.ending-p.listed days_to_end,
        coalesce(l.ending>p.day_60,false) nominal_tail,
        coalesce(l.ending BETWEEN greatest(p.after_60,DATE '2021-12-27') AND p.screen_end AND NOT p.ever_provisional,false) end_in_screen_after60,
        (SELECT count(*) FROM change_flags z WHERE z.raw_id=l.raw_id AND z.period_id=p.period_id AND z.past_sixty) later_changes,
        EXISTS(SELECT 1 FROM change_flags z WHERE z.raw_id=l.raw_id AND z.period_id=p.period_id) any_change,
        l.ending IS NOT NULL AND l.c_status='terminated' terminal_field
      FROM resolved_contracts l JOIN study_periods p ON l.resolved=p.neq
        AND l.award_on<p.listed AND l.active_award AND l.award_on>=DATE '2009-01-01'
      WHERE l.ending IS NULL OR l.ending>=greatest(p.listed,DATE '2021-12-27')
        OR EXISTS(SELECT 1 FROM change_flags z WHERE z.raw_id=l.raw_id AND z.period_id=p.period_id);
    CREATE OR REPLACE TABLE xml_prior AS
     SELECT a.seao,a.reference,a.name,a.neq,a.buyer,a.title,a.amount,a.award_on,a.src,a.member,a.row_no,p.period_id,p.listed,p.screen_end,
          EXISTS(SELECT 1 FROM resolved_contracts l WHERE l.seao=a.seao AND l.resolved=a.neq) linked_json,
          EXISTS(SELECT 1 FROM xml_changes c WHERE c.neq=a.neq AND c.seao=a.seao AND try_cast(c.change_date AS date)
            BETWEEN greatest(DATE '2021-12-27',p.listed) AND p.screen_end) xml_change,
          EXISTS(SELECT 1 FROM xml_finals f WHERE f.neq=a.neq AND f.seao=a.seao AND try_cast(f.end_date AS date)
            BETWEEN greatest(DATE '2021-12-27',p.listed+61) AND p.screen_end) xml_late_end
       FROM xml_winners a JOIN study_periods p ON a.neq=p.neq AND a.award_on<p.listed;
    CREATE OR REPLACE TABLE stale_predecessors AS
      SELECT l.raw_id,l.seao,l.reference,l.name,l.neq,l.buyer,l.award_on,l.amount,l.ending,l.url,
        c.target_neq,c.relation,c.effective,m.status_on,m.state_code,
        exists(select 1 from study_periods p where p.neq=c.target_neq or p.neq=l.neq) any_rena_history,
        exists(select 1 from study_periods p where p.neq=c.target_neq and l.award_on between p.listed and p.screen_end) target_screen,
        exists(select 1 from study_periods p where p.neq=l.neq and l.award_on between p.listed and p.screen_end) original_screen
       FROM ledger l JOIN company_edges c ON c.source_neq=l.neq AND c.effective<l.award_on
        JOIN req_entities m ON m.neq=l.neq AND m.state_code='RO' AND m.status_on<l.award_on
        WHERE c.relation in ('FO','FS') AND c.source_neq<>c.target_neq;
    """,
    )
    if load(d, "announcements", RAW / "annotations/relationship_facts.csv", "csv"):
        d.execute("""
        CREATE OR REPLACE TABLE public_relationships AS
         SELECT * REPLACE(try_cast(decision_day as date) as decision_day, try_cast(anchor_start as date) as anchor_start,
           try_cast(first_documented_day as date) as first_documented_day) FROM announcements;
        CREATE OR REPLACE TABLE continuity_panel AS
         SELECT f.edge_id,f.from_neq,f.to_neq,f.anchor_start,f.decision_day,f.first_documented_day,f.finding,
            l.resolved,l.method_id,l.seao,l.ocid,l.cid,l.raw_id,l.buyer,l.buyer_id,l.name,l.award_on,l.amount,l.ending,l.reference,l.url,
            l.award_on-f.anchor_start as day_from_anchor,
            CASE WHEN l.resolved=f.from_neq THEN 'anchor' ELSE 'linked' END role_,
            EXISTS(SELECT 1 FROM study_periods p WHERE p.neq=f.from_neq AND l.award_on BETWEEN p.listed AND p.screen_end) anchor_window,
            EXISTS(SELECT 1 FROM study_periods p WHERE p.neq=f.to_neq AND l.award_on BETWEEN p.listed AND p.screen_end) linked_window,
            (l.award_on>=f.first_documented_day) decision_by_award_date,
            EXISTS(SELECT 1 FROM ledger v WHERE v.resolved=f.from_neq AND v.award_on<f.anchor_start AND v.buyer_id=l.buyer_id) prior_anchor_buyer
         FROM public_relationships f JOIN ledger l ON l.resolved IN (f.to_neq,f.from_neq);
        """)
        export(d, "continuity_panel", GRAPH / "continuity_panel.csv")
    tabs = [
        "study_periods",
        "coverage_by_stock",
        "status_observations",
        "direct_flags",
        "scheduled_only",
        "bid_flags",
        "change_flags",
        "continuing",
        "xml_prior",
        "change_text_profile",
        "stale_predecessors",
    ]
    for t in tabs:
        folder = HISTORY if t in tabs[:3] else LEADS
        export(
            d,
            t,
            folder
            / (t + (".parquet" if t in ("status_observations", "stale_predecessors") else ".csv")),
        )
    checkpoint("screen", {t: count(d, t) for t in tabs})
    d.close()


if __name__ == "__main__":
    main()
