"""Add adjudicated, dated documentary episodes after the register/event freeze. Keep the primary estimates intact."""

import sys

from . import networks as g
from . import statistics as s
from .common import GRAPH, HISTORY, RAW, RESULTS, VERIFIED, checkpoint, connect, count, export, init
from .lifecycle import attach, stage
from .screen import load


def main():
    init()
    d = connect()
    attach(d)
    if not load(d, "late_input", RAW / "annotations/late_acts.csv", "csv"):
        print("No optional adjudicated supplement supplied.")
        return
    stage(
        d,
        "status supplement",
        """
       CREATE OR REPLACE TABLE late_status AS
        SELECT * REPLACE(event_day::date AS event_day,stop_exclusive::date AS stop_exclusive,published::date AS published)
        FROM late_input;
       CREATE OR REPLACE TABLE evidence_acts AS
        SELECT * FROM status_documents UNION ALL BY NAME SELECT * FROM late_status;
       UPDATE evidence_acts e SET stop_exclusive=x.dt,
        guardrail='Earlier dated order verified in late_status. First suspension day outside the core.'
       FROM (SELECT e.status_id,min(s.event_day) dt FROM evidence_acts e JOIN late_status s
        ON e.neq=s.neq AND s.kind='stay' AND s.event_day>=e.event_day AND s.event_day<e.stop_exclusive
        WHERE e.kind='excluded' GROUP BY 1) x WHERE e.status_id=x.status_id;
       CREATE OR REPLACE TABLE historical_intervals AS
        SELECT * FROM decision_episodes
        UNION ALL BY NAME
        SELECT status_id period_id,neq,event_day listed,stop_exclusive-1 screen_end,false ever_provisional,
          event_day first_seen,event_day last_seen,'later record' interval_source,legal_name,
          'definitive' latest_status,event_day first_definitive,reason,'court stay bound' end_basis,
          doc_id linked_document,'documentary' decision_match,url supplemental_url,guardrail qualification
          FROM late_status WHERE kind='excluded' AND stop_exclusive IS NOT NULL;
       UPDATE historical_intervals h SET screen_end=e.stop_exclusive-1,
         qualification=e.guardrail FROM evidence_acts e
         WHERE h.interval_source='notice' AND e.status_id=h.period_id AND h.screen_end>=e.stop_exclusive;
       CREATE OR REPLACE TABLE all_history AS
         SELECT h.*,coalesce(p.entity,h.neq) entity,p.observed_days,p.end_versions,p.category,p.max_end,p.min_end,
                'in window' AS coverage FROM historical_intervals h LEFT JOIN periods p USING(period_id)
         UNION ALL BY NAME
         SELECT p.*,'register' interval_source,'outside window' coverage FROM periods p
         ANTI JOIN study_periods u USING(period_id);
       CREATE OR REPLACE TABLE late_checks AS
        SELECT a.*,s.period_id,s.listed,s.screen_end,
            CASE WHEN a.day_<s.listed THEN 'before'
                 WHEN a.day_<=s.screen_end THEN 'review'
                 WHEN a.day_=s.screen_end+1 THEN 'stay boundary'
                 ELSE 'outside reconstructed interval, legal status requires evidence' END label_
          FROM dated_acts a INNER JOIN historical_intervals s USING(neq)
         WHERE interval_source='later record';
       CREATE OR REPLACE TABLE history_coverage AS
        SELECT 'all' AS layer,count(*) periods_,count(distinct neq) identified,count(*) filter(neq is null) missing_
         FROM all_history UNION ALL
        SELECT 'in window',count(*),count(distinct neq),count(*) filter(neq is null) FROM historical_intervals;
       CREATE OR REPLACE TABLE historical_awards AS
        SELECT l.raw_id,l.resolved,l.neq,l.method_id,l.amount,l.award_on,l.seao,l.buyer,l.ending,
         exists(select 1 from historical_intervals h where h.neq=l.resolved and l.award_on between h.listed and h.screen_end) overlap_,
         exists(select 1 from study_periods p where p.neq=l.resolved) primary_
         FROM ledger l SEMI JOIN historical_intervals h ON h.neq=l.resolved;
       CREATE OR REPLACE TABLE late_alias_audit AS
         SELECT n.*,h.period_id,h.listed,h.screen_end FROM req_names n join historical_intervals h using(neq)
         where interval_source='later record';
       CREATE OR REPLACE TABLE late_edges AS
         SELECT e.*,h.period_id,h.listed FROM registry_edges e join historical_intervals h
          ON (h.neq=e.source_neq or h.neq=e.target_neq) WHERE h.interval_source='later record';
       CREATE OR REPLACE TABLE late_names AS
         WITH x AS (select distinct neq,nm,listed,screen_end from late_alias_audit where length(nm)>=6)
         SELECT l.raw_id,l.seao,l.name,l.neq,l.resolved,x.neq AS proposed,l.award_on,x.listed,x.screen_end,l.method_id
          FROM ledger l JOIN x ON l.nm=x.nm and l.award_on between x.listed and x.screen_end+1;
    """,
    )
    assert (
        count(d, "all_history")
        == d.execute("select count(distinct period_id) from all_history").fetchone()[0]
    )
    for table in (
        "all_history",
        "historical_intervals",
        "history_coverage",
        "evidence_acts",
        "late_checks",
        "late_names",
        "late_edges",
        "late_alias_audit",
        "historical_awards",
    ):
        export(d, table, HISTORY / (table + ".csv"))
    metrics = dict(
        coverage=d.execute("select * from history_coverage").fetchall(),
        changed=d.execute("select label_,count(*) from late_checks group by 1").fetchall(),
        identities=d.execute("""select neq is not null,count(*),count(distinct resolved),sum(amount),
           count(*) filter(overlap_) from historical_awards group by 1""").fetchall(),
    )
    checkpoint("supplement", metrics)
    if "--data-only" in sys.argv:
        return
    # Roll back all staging for the sensitivity exercise, including replacement of original study tables.
    # Archive estimates, covariate balance and replicate pairs separately from the benchmark.
    old_g = g.GRAPH
    old_out = s.OUT
    old_shared = s.SHARED
    old_check = s.checkpoint
    d.execute("BEGIN TRANSACTION")
    try:
        g.GRAPH = GRAPH / "expanded"
        g.GRAPH.mkdir(exist_ok=True)
        s.OUT = VERIFIED / "quantitative" / "expanded"
        s.SHARED = RESULTS / "statistics" / "expanded"
        s.OUT.mkdir(parents=True, exist_ok=True)
        s.SHARED.mkdir(parents=True, exist_ok=True)
        s.checkpoint = lambda tag, m: checkpoint("expanded_" + tag, m)
        d.execute("""INSERT INTO status_documents SELECT * EXCLUDE(legal_name,reason) FROM late_status;
         INSERT INTO augmented_intervals SELECT period_id,neq,listed,screen_end,ever_provisional,first_seen,last_seen,next_full,interval_source
           FROM historical_intervals WHERE interval_source='later record';
         UPDATE augmented_intervals s SET screen_end=h.screen_end FROM historical_intervals h WHERE h.period_id=s.period_id;
         CREATE OR REPLACE TABLE first_event AS SELECT neq,min(listed) AS listed,arg_min(period_id,listed) AS first_id FROM
           (SELECT neq,listed,period_id FROM periods UNION ALL SELECT neq,event_day,status_id FROM status_documents WHERE kind='excluded') d
           WHERE neq IS NOT NULL GROUP BY 1;""")
        # Recompute the wider administrative-event comparison without overwriting the frozen cohort.
        new = g.materialize_graph(d)
        checkpoint("expanded_network", new)
        s.init_tables(d)
        pairs = s.matching(d)
        s.balance(pairs)
        s.reports(d)
    finally:
        d.execute("ROLLBACK")
        d.close()
        g.GRAPH = old_g
        s.OUT = old_out
        s.SHARED = old_shared
        s.checkpoint = old_check


if __name__ == "__main__":
    main()
