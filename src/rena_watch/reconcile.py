"""Recall checks outside the monthly JSON ledger. Never overwrite the source fields."""

from .common import LEADS, LIFE, checkpoint, connect, count, export, init
from .lifecycle import attach, stage


def main():
    init()
    d = connect()
    attach(d)
    stage(
        d,
        "all-period winners",
        """
    CREATE OR REPLACE TEMP TABLE any_representation AS
      SELECT DISTINCT split_part(ocid,'-',3) seao FROM v_awards;
    CREATE OR REPLACE TABLE xml_addendum AS
      WITH candidate AS (
        SELECT w.*,t.status AS json_tender_status,t.method AS json_method,t.ocid AS json_process,
          v.seao IS NOT NULL AS other_vintage,
          count(*) over (partition by w.seao,coalesce(w.neq,block_key(w.name))) multiplicity
        FROM xml_winners w LEFT JOIN processes t ON t.ocid='ocds-ec9k95-'||w.seao
        LEFT JOIN any_representation v ON v.seao=w.seao
        ANTI JOIN resolved_contracts c ON c.seao=w.seao
        WHERE w.award_on BETWEEN DATE '2021-12-27' AND DATE '2026-12-26')
      SELECT c.*,p.period_id,p.listed,p.screen_end,
        NOT other_vintage AND multiplicity=1 AND coalesce(json_tender_status,'') NOT IN ('cancelled','withdrawn','unsuccessful')
         AS isolated,amount>0 AS positive_initial
        FROM candidate c LEFT JOIN augmented_intervals p ON c.neq=p.neq AND c.award_on BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE xml_bid_addendum AS
      SELECT x.seao,x.name,x.neq,x.close_day,x.winner,x.price,x.method,x.admissible,x.conform,x.src,x.member,x.row_no,
        p.period_id,p.listed,p.screen_end,
        EXISTS(SELECT 1 FROM bids r WHERE r.ocid='ocds-ec9k95-'||x.seao AND r.neq=x.neq) AS date_or_scope,
        EXISTS(SELECT 1 FROM bid_scope r WHERE r.ocid='ocds-ec9k95-'||x.seao AND r.neq IS NULL) AS null_candidate
       FROM xml_award_history x
       ANTI JOIN bid_scope b ON b.ocid='ocds-ec9k95-'||x.seao AND b.neq=x.neq
       LEFT JOIN augmented_intervals p ON x.neq=p.neq AND x.close_day BETWEEN p.listed AND p.screen_end
       WHERE x.close_day BETWEEN DATE '2021-12-27' AND DATE '2026-12-26' AND x.version_rank=1 AND x.neq IS NOT NULL;
    CREATE OR REPLACE TABLE bid_imputation_checks AS
      SELECT b.*,f.only_neq,p.period_id FROM bid_scope b JOIN fo_calibration f ON f.fo=b.fo AND f.alternatives=1
       JOIN augmented_intervals p ON f.only_neq=p.neq AND b.close_day BETWEEN p.listed AND p.screen_end WHERE b.neq IS NULL;
    CREATE OR REPLACE TABLE extension_version_checks AS
      WITH e AS (SELECT * FROM augmented_intervals WHERE interval_source<>'register'),
      a AS (SELECT v.src,v.member,v.row_no,v.ocid,v.cid,e.period_id,e.neq,try_cast(v.award_date as date) event_day,'award' kind_
              FROM v_awards v JOIN e ON neq_id(v.neq)=e.neq AND try_cast(v.award_date AS DATE) between e.listed AND e.screen_end),
      z AS (SELECT v.src,v.member,v.row_no,v.ocid,v.cid,e.period_id,e.neq,try_cast(c.change_date as date) event_day,c.nature kind_
              FROM v_awards v JOIN e ON neq_id(v.neq)=e.neq JOIN v_changes c ON v.src=c.src AND v.member IS NOT DISTINCT FROM c.member
              AND v.ocid=c.ocid AND c.cid=v.cid AND v.row_no=c.row_no WHERE try_cast(c.change_date AS DATE) BETWEEN e.listed AND e.screen_end),
      b AS (SELECT v.src,v.member,v.row_no,v.ocid,v.lot,e.period_id,e.neq,try_cast(r.closing AS DATE) event_day,v.evidence kind_
              FROM v_bids v JOIN e ON neq_id(v.neq)=e.neq JOIN v_releases r ON v.src=r.src AND v.member IS NOT DISTINCT FROM r.member
              AND v.ocid=r.ocid AND r.row_no=v.row_no WHERE try_cast(r.closing AS DATE) BETWEEN e.listed AND e.screen_end)
      SELECT * FROM a UNION ALL SELECT * FROM b UNION ALL SELECT * FROM z;
    """,
    )
    stage(
        d,
        "cross-vintage bid timing",
        """
    CREATE OR REPLACE TABLE restored_clocks AS
      WITH clock AS (
       SELECT ocid,reference,min(close_day) close_day,min(pub_start) pub_start,
        count(distinct close_day) alternatives, min(src) filter(close_day IS NOT NULL) clock_source,
        arg_min(url,src) FILTER(close_day IS NOT NULL) clock_url
       FROM releases GROUP BY 1,2 HAVING count(distinct close_day)=1),
      stable AS (SELECT ocid FROM releases GROUP BY 1 HAVING count(distinct close_day)=1)
      SELECT b.* EXCLUDE(close_day,pub_start,url),b.pub_start AS initial_pub_start,b.url AS source_url,
          c.close_day,c.pub_start,c.clock_source,c.clock_url AS url,
          EXISTS(SELECT 1 FROM bidder_versions k WHERE b.ocid=k.ocid AND k.bidder_key=b.bidder_key AND c.close_day=k.close_day) AS repeated_party,
          p.period_id,p.listed,p.screen_end,c.pub_start<p.listed AS process_opened_before,
          CASE WHEN b.status='cancelled' THEN 'cancelled process'
            WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid AND l.resolved=b.neq) THEN 'reported winner'
            WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid) THEN 'another winner'
            ELSE 'no linked award' END outcome
      FROM bids b JOIN clock c USING(ocid,reference) JOIN stable USING(ocid)
        LEFT JOIN augmented_intervals p ON b.neq=p.neq AND c.close_day BETWEEN p.listed AND p.screen_end
      WHERE b.close_day IS NULL AND b.evidence='bid' AND c.close_day BETWEEN DATE '2021-12-27' AND DATE '2026-12-26'
        AND c.pub_start<=c.close_day;
    CREATE OR REPLACE TABLE reviewed_bid_events AS
      SELECT ocid,reference,neq,name,buyer,title,pub_start,close_day,period_id,listed,screen_end,process_opened_before,
         bid_amount,admissible,conform,outcome,src,row_no,url,'within version' AS timing_basis,src AS clock_source
       FROM augmented_bids WHERE evidence='bid'
      UNION ALL
      SELECT ocid,reference,neq,name,buyer,title,pub_start,close_day,period_id,listed,screen_end,process_opened_before,
         bid_amount,admissible,conform,outcome,src,row_no,url,'across versions' AS timing_basis,clock_source
       FROM restored_clocks WHERE period_id IS NOT NULL AND repeated_party;
    CREATE OR REPLACE TABLE additional_name_checks AS
      SELECT l.raw_id,l.seao,l.name,l.neq,l.alias_neq,l.award_on,l.amount,l.ending,p.listed,p.period_id,l.c_status,l.url,
         z.changed_on,z.nature,z.reason,l.fo_candidate
        FROM resolved_contracts l JOIN augmented_intervals p ON l.alias_neq=p.neq
        LEFT JOIN change_scope z ON z.raw_id=l.raw_id AND z.changed_on BETWEEN p.listed AND p.screen_end
        WHERE l.method_id='single dated name lead' AND l.active_award AND l.award_on<p.listed
        AND (l.ending IS NULL OR l.ending>=p.listed OR z.changed_on IS NOT NULL);
    """,
    )
    for t in ["restored_clocks", "reviewed_bid_events", "additional_name_checks"]:
        export(d, t, LEADS / (t + ".csv"))
    stage(
        d,
        "performing versus reporting",
        """
    CREATE OR REPLACE TABLE continuation_triage AS
      WITH shared AS (
       SELECT ocid,ending,count(*) lines,count(distinct supplier_key) firms
        FROM resolved_contracts WHERE active_award AND ending IS NOT NULL GROUP BY 1,2
      ), owners AS (
       SELECT resolved,ending,count(distinct buyer_id) buyers,count(distinct seao) notices
        FROM resolved_contracts WHERE active_award AND ending IS NOT NULL AND resolved IS NOT NULL GROUP BY 1,2
      )
      SELECT c.*,r.src,r.row_no,r.issue,r.tags,r.release_day,r.n_obs,r.min_end,r.max_end,r.ever_cancelled,s.lines,s.firms,o.notices,o.buyers,
          r.seen_last-c.ending AS reporting_lag_batch,r.release_day-c.ending AS lag_release,
          CASE WHEN c.terminal_field AND r.contract_amount IS NULL THEN 'no total'
            WHEN c.terminal_field AND r.contract_amount=0 THEN 'zero stated'
            WHEN c.terminal_field AND (r.amount IS NULL OR r.amount<=0) THEN 'base unavailable or zero'
            WHEN c.terminal_field AND r.contract_amount=r.amount THEN 'equal to base'
            WHEN c.terminal_field AND r.contract_amount>r.amount THEN 'higher than base'
            WHEN c.terminal_field AND r.contract_amount<r.amount THEN 'lower than base'
            ELSE 'non-final' END AS comparison,
          CASE WHEN c.ever_provisional THEN 'verify conversion'
            WHEN NOT c.end_in_screen_after60 THEN 'outside or unknown'
            WHEN NOT c.terminal_field THEN 'unconfirmed term'
            WHEN s.firms>1 THEN 'coincident multi-supplier end'
            WHEN o.notices>1 THEN 'multiple notices end together'
            WHEN c.days_to_end<=65 THEN 'check computation and business days'
            WHEN coalesce(r.contract_amount,0)=0 THEN 'check zero or missing value'
            ELSE 'obtain last service and acceptance' END AS follow_up,
          'end field only, check delivery, legal status and exceptions' AS meaning
        FROM continuing c JOIN resolved_contracts r USING(raw_id)
         LEFT JOIN shared s ON s.ocid=c.ocid AND c.ending=s.ending
         LEFT JOIN owners o ON o.resolved=c.resolved AND c.ending=o.ending;
    CREATE OR REPLACE TABLE activity_coverage AS
      SELECT year(award_on) AS yr,count(*) AS records,count(distinct ocid) notices,
       count(distinct supplier_key) suppliers,count(distinct neq) explicit_suppliers,
       count(neq) explicit_ids,count(resolved) supported_ids,count(amount) with_amount,sum(amount) amount_cad,
       countif(amount=0) zero_amounts,countif(amount>0 AND amount<100) small_price,
       countif(n_ids>1) changing_id,countif(signed_field<>award_on) differing_date,
       countif(c_status='terminated') terminal,countif(begins IS NOT NULL) with_start, count(ending) with_end
       FROM ledger GROUP BY 1 ORDER BY 1;
    CREATE OR REPLACE TABLE event_crosswalk AS
      WITH q AS (
       SELECT raw_id,period_id,'award' event_kind,award_on event_day FROM direct_flags
       UNION ALL SELECT raw_id,period_id,nature,changed_on FROM change_flags
       UNION ALL SELECT raw_id,period_id,'terminal field',ending FROM continuing WHERE end_in_screen_after60 AND terminal_field
       UNION ALL SELECT raw_id,period_id,'nominal field',ending FROM continuing WHERE end_in_screen_after60 AND NOT terminal_field
       UNION ALL SELECT raw_id,b.period_id,'bid linked to award',b.close_day FROM augmented_bids b JOIN ledger l ON l.resolved=b.neq AND b.ocid=l.ocid)
       SELECT l.raw_id,l.seao,l.reference,l.buyer,l.name,l.resolved,l.method_id,l.award_on,l.amount,l.in_window,l.contract_amount,l.url,
          count(*) fields,count(distinct period_id) episodes,
          string_agg(distinct event_kind,', ' ORDER BY event_kind) event_types,min(event_day) first_event,max(event_day) last_event
       FROM q JOIN resolved_contracts l USING(raw_id) GROUP BY ALL;
    """,
    )
    items = [
        "xml_addendum",
        "xml_bid_addendum",
        "bid_imputation_checks",
        "extension_version_checks",
        "continuation_triage",
        "activity_coverage",
        "event_crosswalk",
    ]
    for i, t in enumerate(items):
        export(d, t, (LIFE if i < 2 else LEADS) / (t + ".csv"))
    checkpoint("reconcile", {t: count(d, t) for t in items})
    d.close()


if __name__ == "__main__":
    main()
