"""Supplement snapshots with dated documentary acts. Keep stays and administrative boundaries separate."""

from .common import HISTORY, LEADS, RAW, checkpoint, connect, count, export, init
from .lifecycle import attach, stage
from .screen import load


def materialize(d):
    if not load(d, "documentary_input", RAW / "annotations/status_documents.csv", "csv"):
        print("No optional documentary overlay. Snapshot-only outputs retained.")
        return
    stage(
        d,
        "documented legal acts",
        """
    CREATE OR REPLACE TABLE status_documents AS
      SELECT * REPLACE(event_day::date AS event_day,stop_exclusive::date AS stop_exclusive,published::date AS published)
      FROM documentary_input;
    CREATE OR REPLACE TABLE augmented_intervals AS
      SELECT period_id,neq,listed,screen_end,ever_provisional,first_seen,last_seen,next_full,'register' as interval_source
        FROM study_periods
      UNION ALL
      SELECT status_id,neq,event_day,stop_exclusive-1,false,event_day,event_day,NULL::date,'notice'
        FROM status_documents WHERE kind='excluded' AND stop_exclusive IS NOT NULL;
    CREATE OR REPLACE TABLE dated_acts AS
      SELECT l.resolved AS neq,l.award_on AS day_,l.raw_id AS id_,l.seao,l.buyer,'award' kind_,l.amount,l.url FROM ledger l
      UNION ALL SELECT b.neq,b.close_day,b.ocid,split_part(b.ocid,'-',3),b.buyer,'bid deadline',NULL,b.url FROM bid_scope b WHERE evidence='bid'
      UNION ALL SELECT a.resolved,c.changed_on,c.raw_id,a.seao,a.buyer,c.nature,c.amount,a.url FROM change_scope c JOIN resolved_contracts a USING(raw_id);
    CREATE OR REPLACE TABLE documentary_checks AS
      SELECT a.*,s.status_id,s.kind,s.event_day,s.stop_exclusive,s.doc_id,s.guardrail,
       CASE WHEN s.kind='announcement' THEN 'within 30 days of group announcement only'
            WHEN a.day_=s.event_day AND s.kind='stay' THEN 'court boundary'
            WHEN s.kind='stay' AND s.stop_exclusive IS NOT NULL THEN 'stay in force'
            WHEN s.kind='stay' THEN 'date of final ruling needed'
            WHEN s.kind='exception' THEN 'match permission scope first'
            WHEN s.kind='excluded' THEN 'extra screen' END disposition
       FROM dated_acts a JOIN status_documents s ON a.neq=s.neq
       WHERE (s.kind='announcement' AND abs(a.day_-s.event_day)<=30)
          OR (s.kind IN ('stay','exception','excluded') AND a.day_>=s.event_day AND a.day_<coalesce(s.stop_exclusive,
              (SELECT min(p.listed) FROM study_periods p WHERE p.neq=s.neq AND p.listed>s.event_day)));
    CREATE OR REPLACE TABLE augmented_bids AS
      SELECT b.*,p.period_id,p.listed,p.screen_end,p.first_seen,p.last_seen,p.next_full,p.ever_provisional,b.close_day-p.listed age_days,
       b.pub_start<p.listed process_opened_before,
       CASE WHEN b.status='cancelled' THEN 'cancelled process'
         WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid AND l.resolved=b.neq) THEN 'reported winner'
         WHEN EXISTS(SELECT 1 FROM ledger l WHERE b.ocid=l.ocid) THEN 'another winner'
         ELSE 'no linked award' END outcome,interval_source,
       CASE WHEN interval_source='notice' THEN 'documented interval' WHEN b.close_day=p.listed THEN 'entry day'
            WHEN b.close_day>p.last_seen THEN 'positive then blind interval'
            WHEN b.close_day<p.first_seen THEN 'retrospective' ELSE 'within observed span' END clock_class,
       CAST(NULL AS TIMESTAMP) submission_time, 'obtain actual time' submission_status
       FROM bid_scope b JOIN augmented_intervals p ON p.neq=b.neq AND b.close_day BETWEEN p.listed AND p.screen_end;
    CREATE OR REPLACE TABLE first_event AS
      SELECT neq,min(listed) AS listed,arg_min(period_id,listed) AS first_id FROM
        (SELECT neq,listed,period_id FROM periods
         UNION ALL SELECT neq,event_day,status_id FROM status_documents WHERE kind='excluded') d
       WHERE neq IS NOT NULL GROUP BY 1;
    CREATE OR REPLACE TABLE decision_episodes AS
      SELECT a.*,h.legal_name,h.scheduled_end,h.latest_status,h.first_definitive,h.last_provisional,h.gap,h.reason,h.end_basis,
          h.actual_termination,dc.linked_document,dc.decision_match,dc.decision_url,s.url AS supplemental_url,
          CASE WHEN a.interval_source='notice' THEN 'dated start, right bound at documented stay, earlier withdrawal possible'
            WHEN h.ever_provisional THEN 'verify conversion'
            WHEN h.gap OR h.end_versions>1 OR a.next_full<=h.scheduled_end THEN 'trajectory uncertain'
            ELSE 'schedule screen' END qualification
        FROM augmented_intervals a LEFT JOIN periods h USING(period_id)
        LEFT JOIN decision_coverage dc USING(period_id)
        LEFT JOIN status_documents s ON s.status_id=a.period_id;
    UPDATE decision_episodes ep SET legal_name=(SELECT first(p.legal_name ORDER BY p.listed) FROM periods p WHERE p.neq=ep.neq),
      latest_status='definitive',first_definitive=listed,end_basis='court stay bound'
      WHERE ep.interval_source='notice';
    """,
    )
    exports = [
        "augmented_intervals",
        "status_documents",
        "decision_episodes",
        "documentary_checks",
        "augmented_bids",
    ]
    for i, t in enumerate(exports):
        export(d, t, (HISTORY if i < 3 else LEADS) / (t + ".csv"))
    checkpoint("overlay", {t: count(d, t) for t in exports})


def main():
    init()
    d = connect()
    attach(d)
    materialize(d)
    d.close()


if __name__ == "__main__":
    main()
