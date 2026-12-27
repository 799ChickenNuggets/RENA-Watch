"""Descriptive event and calendar comparisons for *documented* links only.
Visibility of later official intervention is used for selection. This is not a predictive experiment.
"""

import pyarrow as pa

from .common import VERIFIED, checkpoint, connect, count, export
from .lifecycle import attach
from .statistics import choose, profiles

DST = VERIFIED / "quantitative"


def main():
    d = connect()
    attach(d)
    DST.mkdir(parents=True, exist_ok=True)
    if not d.sql(
        """select count(*) from duckdb_tables() where table_name='public_relationships'"""
    ).fetchall()[0][0]:
        print("No private relationship annotations loaded.")
        return
    # Extra history only on the left of the existing series. Permanent event_history is not modified.
    d.execute("""
    CREATE OR REPLACE TEMP TABLE long_history AS
      SELECT * FROM event_history UNION ALL BY NAME
      SELECT 'X' origin,concat_ws('/',src,member,row_no,neq) raw_id, award_on,amount,neq AS id_,neq,
          CASE category WHEN '1' THEN 'goods' WHEN '2' THEN 'services' WHEN '3' THEN 'works' END category,
          municipal,block_key(buyer) client,left(class_code,2) industry,upper(left(fsa,1)) geo,batch captured,
          seao,reference,'XML' method_id,month(award_on) mon,
          CASE WHEN municipal='1' THEN 'muni'
             WHEN regexp_matches(block_key(buyer),'sante|cisss|ciusss|h[o]pital|hospital|medical|hospitalier|chum|chus|soins') THEN 'health'
             WHEN regexp_matches(block_key(buyer),'scolaire|universit|cegep|college|school board|education|polytechnique') THEN 'edu'
             WHEN regexp_matches(block_key(buyer),'ministere|gouvernement|transports et de|secretariat|sous secretariat') THEN 'state'
             ELSE 'other' END institution
       FROM xml_winners WHERE award_on BETWEEN DATE '2015-01-01' AND DATE '2019-12-26';
    CREATE TEMP VIEW event_history AS SELECT * FROM long_history;
    CREATE OR REPLACE TABLE linked_population AS
      SELECT f.edge_id,f.from_neq,f.to_neq,f.anchor_start,f.first_documented_day,f.finding,
       q.constituted,q.activity,q.form,
       (SELECT min(p.listed) FROM periods p WHERE p.neq=f.to_neq) linked_first,
       (SELECT count(*) FROM event_history h WHERE h.id_=f.to_neq AND h.award_on BETWEEN f.anchor_start-730 AND f.anchor_start-1) prior_lines,
       (SELECT count(*) FROM event_history h WHERE h.id_=f.from_neq AND h.award_on BETWEEN f.anchor_start-730 AND f.anchor_start-1) anchor_lines
      FROM public_relationships f LEFT JOIN req_entities q ON q.neq=f.to_neq;
    """)
    records = []
    cs = set(
        x[0]
        for x in d.sql(
            "SELECT from_neq FROM linked_population UNION SELECT to_neq FROM linked_population"
        ).fetchall()
    )
    for eid, ante, rel, dt, n in d.sql(
        "select edge_id,from_neq,to_neq,anchor_start,prior_lines from linked_population order by edge_id"
    ).fetchall():
        for label, ident in [("anchor", ante), ("linked", rel)]:
            records.append(dict(edge=eid, actor=label, id_=ident, nearest=0, distance=0.0, pool=0))
        if not n:
            continue
        v = profiles(d, dt, "matched")
        idx = {k: i for i, k in enumerate(v["id_"])}
        ix = idx.get(rel)
        if ix is None:
            continue
        for style in ("matched", "narrow", "trajectory"):
            used = set(cs)
            for pos in range(1, 11):
                m = choose(v, ix, style, used, dt)
                if m is None:
                    break
                k, cost, pool = m
                ident = v["id_"][k]
                used.add(ident)
                records.append(
                    dict(edge=eid, actor=style, id_=ident, nearest=pos, distance=cost, pool=pool)
                )
    d.register("links_temp", pa.Table.from_pylist(records))
    d.execute("""
    CREATE OR REPLACE TABLE linked_comparators AS
      SELECT e.edge_id,e.anchor_start,a.actor,a.id_,a.nearest,a.distance,a.pool
       FROM links_temp a JOIN linked_population e ON a.edge=e.edge_id;
    CREATE OR REPLACE TABLE linked_events AS
      WITH windows AS (
        SELECT unnest([-730,-365,-180,-90,-60,-30,0,30,60,90,180,365,730])::int h),
      periods_ AS (
        SELECT c.*,w.h,
          CASE WHEN h<0 THEN anchor_start+h WHEN h=0 THEN anchor_start ELSE anchor_start+1 END left_day,
          CASE WHEN h<0 THEN anchor_start-1 ELSE anchor_start+h END right_day
        FROM linked_comparators c CROSS JOIN windows w),
      market AS (SELECT award_on,sum(amount) amount FROM event_history GROUP BY 1),
      volume AS (
         SELECT DISTINCT anchor_start,h,left_day,right_day,
           (SELECT sum(amount) FROM market g WHERE g.award_on BETWEEN left_day AND right_day) total
         FROM periods_),
      trace AS (
        SELECT k.*,v.total market,
          h.raw_id,h.neq,h.amount,h.seao,h.client,h.award_on,a.first_documented_day,
          EXISTS(SELECT 1 FROM event_history e WHERE e.id_=a.from_neq AND e.client=h.client AND e.award_on BETWEEN k.anchor_start-730 AND k.anchor_start-1) held_by_anchor,
          EXISTS(SELECT 1 FROM event_history e WHERE e.id_=k.id_ AND e.client=h.client AND e.award_on BETWEEN k.anchor_start-730 AND k.anchor_start-1) repeat_client,
          EXISTS(SELECT 1 FROM periods p WHERE p.neq=a.from_neq AND h.award_on BETWEEN p.listed AND p.screen_end) anchor_window,
          EXISTS(SELECT 1 FROM periods p WHERE p.neq=k.id_ AND h.award_on BETWEEN p.listed AND p.screen_end) own_window
         FROM periods_ k JOIN volume v USING(anchor_start,h,left_day,right_day)
         JOIN linked_population a USING(edge_id)
         LEFT JOIN event_history h ON k.id_=h.id_ AND h.award_on BETWEEN k.left_day AND k.right_day
         WHERE k.right_day<=DATE '2026-12-20')
      SELECT edge_id,anchor_start,actor,id_,nearest,pool,distance,h,left_day,right_day,
       right_day+60<=DATE '2026-12-20' AS lag_buffer,
       count(raw_id) n_lines,count(neq) explicit_lines,count(distinct seao) processes,count(distinct client) customers,
       count(amount) priced, sum(amount) known_cad,10000*sum(amount)/nullif(max(market),0) bp_of_known,
       count(distinct client) filter(held_by_anchor) shared_prior_clients,
       count(distinct client) filter(repeat_client) retained_clients,
       countif(held_by_anchor) at_prior_anchor_clients,
       countif(award_on>=first_documented_day) after_link_document,
       countif(anchor_window and not own_window) within_anchor_only, countif(own_window) within_own,
       min(award_on) earliest,max(award_on) latest FROM trace GROUP BY ALL;
    """)
    # Cohort is unconditional on later procurement. Includes nonparticipants. Present-day activity is a hindsight attribute.
    d.execute("""
    CREATE OR REPLACE TABLE formation_comparisons AS
     WITH cohort AS (
        SELECT l.edge_id,l.anchor_start,l.to_neq,l.constituted,l.activity,q.neq,q.constituted real_start,
            abs(q.constituted-l.constituted) dist,
            NOT EXISTS(SELECT 1 FROM event_history x WHERE x.id_=q.neq AND x.award_on BETWEEN l.anchor_start-730 AND l.anchor_start-1) inactive_before
        FROM linked_population l JOIN req_entities q ON q.activity=l.activity AND q.form=l.form
           AND abs(q.constituted-l.constituted)<=365
        WHERE l.prior_lines=0 AND l.activity is not null AND l.constituted>=l.anchor_start-730
          AND NOT EXISTS(SELECT 1 FROM first_event e WHERE e.neq=q.neq)
          AND NOT EXISTS(SELECT 1 FROM linked_population e WHERE e.to_neq=q.neq OR e.from_neq=q.neq)),
     counts AS (
        SELECT c.edge_id,c.anchor_start,c.to_neq,c.constituted,c.activity,c.neq,c.dist,h.h,h.n_lines,
          count(e.raw_id) other_lines
        FROM cohort c JOIN linked_events h ON h.edge_id=c.edge_id AND h.actor='linked' AND h.h>0
        LEFT JOIN event_history e ON e.id_=c.neq AND e.award_on BETWEEN c.anchor_start+1 AND c.anchor_start+h.h
        WHERE c.inactive_before AND c.real_start<=c.anchor_start+h.h GROUP BY ALL)
     SELECT edge_id,anchor_start,to_neq,constituted,activity,h,n_lines,r.cohort_radius,count(*) n_other,
         countif(other_lines>0) any_other,countif(other_lines>=n_lines) comparable_or_more,median(other_lines) median_other,
         max(other_lines) max_other FROM counts CROSS JOIN (SELECT unnest([90,365]) cohort_radius) r
       WHERE dist<=r.cohort_radius GROUP BY ALL;
    """)
    # Age-aligned new-company stress. Require a fully observed comparison year for each company.
    d.execute("""
    CREATE OR REPLACE TABLE formation_age AS
     WITH members AS (
       SELECT l.edge_id,l.to_neq,l.anchor_start,l.constituted,l.activity,q.neq,q.constituted real_start,
            abs(q.constituted-l.constituted) dist,
            q.neq=l.to_neq focal
        FROM linked_population l JOIN req_entities q ON q.activity=l.activity AND q.form=l.form
           AND abs(q.constituted-l.constituted)<=365
        WHERE l.prior_lines=0 AND l.activity is not null AND abs(l.constituted-l.anchor_start)<=365
          AND q.constituted+365+60<=DATE '2026-12-20'
          AND (q.neq=l.to_neq OR (
             NOT EXISTS(SELECT 1 FROM first_event e WHERE e.neq=q.neq) AND
             NOT EXISTS(SELECT 1 FROM linked_population e WHERE e.to_neq=q.neq OR e.from_neq=q.neq)))),
     counts AS (
       SELECT m.*,count(e.raw_id) other_lines,count(e.neq) explicit_lines
        FROM members m LEFT JOIN event_history e ON e.id_=m.neq
         AND e.award_on BETWEEN m.real_start AND m.real_start+364 GROUP BY ALL),
     results AS (
       SELECT *,max(other_lines) filter(focal) over(partition by edge_id) target_lines FROM counts)
     SELECT edge_id,to_neq,constituted,activity,target_lines,r.cohort_radius,count(*) n_other,countif(other_lines>0) any_other,
         countif(other_lines>=target_lines) comparable_or_more,median(other_lines) median_other,
         max(other_lines) max_other FROM results CROSS JOIN (SELECT unnest([90,365]) cohort_radius) r
       WHERE NOT focal AND target_lines is not null AND dist<=r.cohort_radius GROUP BY ALL;
    CREATE OR REPLACE TABLE distinct_linked_business AS
      SELECT raw_id,seao,reference,resolved,min(award_on) award_on,min(amount) amount,min(buyer) buyer,min(url) url,
          count(*) links,string_agg(distinct edge_id,'|' order by edge_id) related_edges,
          max(prior_anchor_buyer) prior_anchor_buyer
        FROM continuity_panel WHERE role_='linked' AND anchor_window AND NOT linked_window GROUP BY 1,2,3,4;
    """)
    for t in [
        "linked_events",
        "linked_population",
        "linked_comparators",
        "formation_comparisons",
        "formation_age",
        "distinct_linked_business",
    ]:
        export(d, "SELECT * FROM " + t + " ORDER BY ALL", DST / (t + ".csv"))
    checkpoint(
        "related",
        {
            t: count(d, t)
            for t in [
                "linked_population",
                "linked_comparators",
                "linked_events",
                "formation_comparisons",
            ]
        },
    )
    d.close()


if __name__ == "__main__":
    main()
