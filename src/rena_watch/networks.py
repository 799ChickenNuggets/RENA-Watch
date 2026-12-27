"""Directed corporate event graph. Separate name reuse from registry structure and expressly documented relationships."""

from collections import defaultdict

import networkx as nx
import pyarrow as pa

from .common import GRAPH, RAW, checkpoint, connect, count, export, init
from .lifecycle import attach, stage
from .screen import load
from .statistics import save


def graph_tables(d):
    stage(
        d,
        "all corporate events",
        """
    CREATE OR REPLACE TABLE registry_edges AS
    SELECT source_neq,target_neq,relation,effective,
       CASE WHEN source_neq IS NULL THEN 'missing source' WHEN target_neq IS NULL THEN 'missing target'
            WHEN source_neq=target_neq THEN 'self reference' WHEN effective IS NULL THEN 'unknown date'
            ELSE 'usable' END as quality,
       EXISTS(SELECT 1 FROM registered_anchors a WHERE a.neq=source_neq OR a.neq=target_neq) adjacent
      FROM company_edges;
    CREATE OR REPLACE TABLE network_actors AS
    SELECT DISTINCT n.neq, coalesce(e.constituted,e.registered) historical_date,e.form,e.state_code,e.status_on,
         coalesce(r.n,0) study_intervals,coalesce(l.n,0) ledger_awards
      FROM (SELECT unnest([source_neq,target_neq]) AS neq FROM registry_edges WHERE quality='usable'
        UNION SELECT neq FROM registered_anchors UNION SELECT resolved FROM ledger) n
      LEFT JOIN req_entities e ON n.neq=e.neq
      LEFT JOIN (SELECT neq,count(*) n FROM augmented_intervals GROUP BY 1) r ON r.neq=n.neq
      LEFT JOIN (SELECT resolved,count(*) n FROM ledger GROUP BY 1) l ON l.resolved=n.neq
      WHERE n.neq IS NOT NULL;
    CREATE OR REPLACE TABLE alias_change_edges AS
     WITH x AS (
       SELECT DISTINCT neq,valid_until,nm,name_type FROM req_names
       WHERE valid_until>=DATE '2015-01-01' AND valid_until<DATE '2026-12-27' AND length(nm)>=8
          AND valid_from<valid_until AND name_type='A'),
     y AS (
       SELECT DISTINCT neq,valid_from,nm,name_type FROM req_names
       WHERE valid_from>=DATE '2015-01-01' AND valid_from<DATE '2026-12-27' AND length(nm)>=8
          AND (valid_until IS NULL OR valid_from<valid_until) AND name_type='A')
      SELECT x.neq AS prior,y.neq AS later,x.valid_until AS switch_day,count(distinct x.nm) names_changed,
        string_agg(distinct x.nm,' | ' order by x.nm) aliases
      FROM x JOIN y ON x.valid_until=y.valid_from AND x.nm=y.nm AND x.neq<>y.neq
      GROUP BY 1,2,3;
    CREATE OR REPLACE TABLE anchor_switches AS
      SELECT x.*,p.period_id,p.listed,p.screen_end,x.switch_day-p.listed days_apart,
        (SELECT min(constituted) FROM req_entities a WHERE a.neq=x.later) receiver_formed,
        (SELECT count(*) FROM ledger a WHERE a.resolved=x.later AND a.award_on BETWEEN greatest(x.switch_day,p.listed) AND p.screen_end) awards,
        (SELECT count(*) FROM registry_edges c WHERE (c.source_neq=x.prior AND c.target_neq=x.later)
            OR (c.source_neq=x.later AND c.target_neq=x.prior)) structural_edges
      FROM alias_change_edges x JOIN study_periods p ON x.prior=p.neq
       WHERE x.switch_day BETWEEN p.listed-730 AND p.screen_end;
    CREATE OR REPLACE TABLE alias_reviews AS
     SELECT x.entity,x.neighbour,x.listed,x.screen_end,min(x.other_start) first_alias,count(distinct x.nm) keys_shared,
      count(distinct x.nm) filter(x.other_start=x.valid_until) boundary_matches,
      string_agg(distinct x.nm,' | ' order by x.nm) aliases,min(x.constituted) formation,
      max(x.valid_until) last_end,
      (SELECT count(distinct l.raw_id) FROM successor_screen l WHERE l.entity=x.entity AND l.neighbour=x.neighbour) award_keys,
      (SELECT count(*) FROM ledger l WHERE l.resolved=x.neighbour AND l.award_on<x.listed) prior_keys,
      (SELECT count(*) FROM xml_winners h WHERE h.neq=x.neighbour AND h.award_on<x.listed) historical_xml,
      (SELECT count(*) FROM xml_winners h WHERE h.neq=x.entity AND h.award_on<x.listed) anchor_xml,
      (SELECT count(*) FROM company_edges e WHERE (e.source_neq=x.entity AND e.target_neq=x.neighbour)
       OR (e.source_neq=x.neighbour AND e.target_neq=x.entity)) formal_edges
      FROM same_name_links x GROUP BY 1,2,3,4;
    CREATE OR REPLACE TABLE alias_history AS
      WITH src AS (
       SELECT DISTINCT entity,neighbour,listed,screen_end FROM alias_reviews WHERE award_keys>0),
      old_ AS (SELECT 'XML' format_,a.seao,a.reference,a.buyer,a.name,a.neq as id_, a.award_on,a.amount,a.title,a.url,a.src,a.row_no
       FROM xml_winners a WHERE a.award_on<DATE '2021-03-01'),
      spine AS (
       SELECT * FROM old_
       UNION ALL
       SELECT 'JSON',a.seao,a.reference,a.buyer,a.name,a.resolved,a.award_on,a.amount,a.title,a.url,a.src,a.row_no
         FROM resolved_contracts a WHERE a.award_on>=DATE '2021-03-01' AND a.active_award)
      SELECT x.*,s.*,e.constituted,coalesce(s.award_on<e.constituted,false) before_formation,
        CASE WHEN s.id_=x.entity THEN 'listed' ELSE 'candidate' END role_,
        CASE WHEN s.award_on<x.listed THEN 'pre' WHEN s.award_on>x.screen_end THEN 'later' ELSE 'screen' END timeline,
        s.award_on>=DATE '2021-12-27' in_window
        FROM src x JOIN spine s ON s.id_ IN (x.entity,x.neighbour) LEFT JOIN req_entities e ON e.neq=s.id_;
    CREATE OR REPLACE TABLE alias_proximity_bids AS
      WITH candidate AS (
        SELECT DISTINCT entity,neighbour,listed,screen_end,nm,other_start,other_end FROM same_name_links)
      SELECT DISTINCT x.entity,x.neighbour,x.listed,x.screen_end,b.ocid,b.neq,b.close_day,b.reference,b.buyer,b.evidence,b.url
      FROM candidate x JOIN bid_scope b ON b.neq=x.neighbour AND b.close_day BETWEEN greatest(x.listed,x.other_start) AND least(x.screen_end,x.other_end)
      WHERE b.evidence='bid';
    """,
    )
    # Corporate linkage dates are approvals, statements, point observations or transactions, never automatic attribution windows.
    if load(d, "organization_links", RAW / "annotations/organization_links.csv", "csv"):
        d.execute("""
        CREATE OR REPLACE TABLE documented_transactions AS
        SELECT * REPLACE(try_cast(as_of AS date) AS as_of,try_cast(known_by AS date) AS known_by,
              try_cast(end_day AS date) AS end_day) FROM organization_links;
        CREATE OR REPLACE TABLE group_reach AS
        WITH group_pairs AS (
          SELECT a.target_neq AS excluded,b.target_neq AS associate,a.source_neq AS group_id,a.known_by a_noted,
             b.known_by b_noted,b.kind, a.end_day anchor_end,b.end_day associate_end
          FROM documented_transactions a JOIN documented_transactions b ON a.source_neq=b.source_neq
           AND a.target_neq<>b.target_neq AND a.kind IN ('group membership','ultimate group')
           AND b.kind IN ('same corporate group','ultimate group','group membership'))
        SELECT p.*,i.listed,i.screen_end,l.seao,l.reference,l.raw_id,l.amount,l.name,l.buyer,l.award_on,l.title,l.method_id,l.url,
          l.award_on>=greatest(p.a_noted,p.b_noted) prior_document_dates,
          EXISTS(SELECT 1 FROM augmented_intervals z WHERE z.neq=p.associate AND l.award_on BETWEEN z.listed AND z.screen_end) associate_period,
          'Unverified persistence, no attribution' application
        FROM group_pairs p JOIN augmented_intervals i ON i.neq=p.excluded
        JOIN ledger l ON l.resolved=p.associate AND l.award_on BETWEEN i.listed AND i.screen_end;
        """)
        export(d, "group_reach", GRAPH / "group_reach.csv")
        export(d, "documented_transactions", GRAPH / "documented_transactions.csv")
    for t in [
        "network_actors",
        "registry_edges",
        "alias_change_edges",
        "anchor_switches",
        "alias_reviews",
        "alias_history",
        "alias_proximity_bids",
    ]:
        export(
            d,
            t,
            GRAPH
            / (
                t
                + (
                    ".parquet"
                    if t in ["network_actors", "registry_edges", "alias_change_edges"]
                    else ".csv"
                )
            ),
        )


def materialize_graph(d):
    # Process all statutory pairs in one dataset, export the RENA neighbourhood plus evidence graph in GraphML.
    edges = d.execute("""select source_neq,target_neq,relation,effective,adjacent from registry_edges where quality='usable'
                         order by 1,2,3,4""").fetchall()
    g = nx.MultiDiGraph()
    for u, v, kind, eff, adjacent in edges:
        g.add_edge(u, v, kind=kind, effective=eff.isoformat(), layer="req_record")
    anchors = {
        k
        for (k,) in d.execute(
            "select distinct neq from augmented_intervals where neq is not null"
        ).fetchall()
    }
    g.add_nodes_from(anchors)
    components = []
    nodes = set(anchors)
    for cc in nx.weakly_connected_components(g):
        ac = len(cc & anchors)
        if ac and len(cc) > 1:
            components.append(dict(group=min(cc), companies=len(cc), anchors=ac))
    save(sorted(components, key=lambda x: x["group"]), GRAPH / "registry_components.csv")
    # Enumerate at most two properly dated forward merger steps, excluding unknown source or self references.
    paths = []
    for base in sorted(anchors):
        for _, k, d1 in g.out_edges(base, data=True):
            if d1["kind"] not in ["FO", "FS"]:
                continue
            for _, end, d2 in g.out_edges(k, data=True):
                if d2["kind"] not in ["FO", "FS"] or d2["effective"] < d1["effective"] or end == base:
                    continue
                paths.append(
                    dict(
                        start_neq=base, via=k, end_neq=end, first=d1["effective"], second=d2["effective"]
                    )
                )
    if paths:
        d.register("paths", pa.Table.from_pylist(paths))
        d.execute("""create or replace table two_step as
          select k.*,p.period_id,p.listed,p.screen_end,l.raw_id,l.seao,l.amount,l.award_on
          from paths k join study_periods p on p.neq=k.start_neq
          left join ledger l on l.resolved=k.end_neq and l.award_on between greatest(p.listed,cast(k.second as date)) and p.screen_end""")
        export(d, "two_step", GRAPH / "two_step.csv")
    for k in anchors:
        nodes.update(g.predecessors(k))
        nodes.update(g.successors(k))
    neighbourhood = g.subgraph(nodes).copy()
    try:
        extra = d.execute("select * from documented_transactions order by edge_id").fetchall()
    except Exception:
        extra = []
    for record in extra:
        key, u, v, kind, asof, known, stop, doc, page, excerpt, source, sha, confidence, mode, limit = (
            record
        )
        neighbourhood.add_edge(
            u,
            v,
            kind=kind,
            layer="document",
            evidence=key,
            observed=str(asof or ""),
            known_by=str(known or ""),
            stop=str(stop or ""),
            doc=doc,
            page=page,
            limit=limit,
        )
    for key, u, v, anchor, dt, kind in (
        d.execute(
            "select edge_id,from_neq,to_neq,anchor_start,decision_day,finding from public_relationships order by edge_id"
        ).fetchall()
        if extra
        else []
    ):
        neighbourhood.add_edge(
            u,
            v,
            kind=kind,
            layer="analytical direction",
            evidence=key,
            known_by=str(dt),
            anchor_entry=str(anchor),
        )
    for u, v, start, n, matched in d.execute(
        "select entity,neighbour,first_alias,keys_shared,boundary_matches from alias_reviews order by 1,2"
    ).fetchall():
        neighbourhood.add_edge(
            u,
            v,
            kind="name co-occurrence only",
            layer="candidate only",
            effective=str(start),
            name_count=int(n),
            same_boundary=int(matched),
        )
    episodes = defaultdict(list)
    for k, a, b in d.execute(
        "select neq,listed,screen_end from augmented_intervals order by 1,2"
    ).fetchall():
        episodes[k].append(str(a) + "/" + str(b))
    for k in neighbourhood.nodes:
        neighbourhood.nodes[k].update(anchor=k in anchors, screen_intervals="|".join(episodes[k]))
    output = GRAPH / "neighbourhood.graphml"
    nx.write_graphml(neighbourhood, output)
    reread = nx.read_graphml(output, force_multigraph=True)
    assert (
        reread.number_of_nodes() == neighbourhood.number_of_nodes()
        and reread.number_of_edges() == neighbourhood.number_of_edges()
    )
    counts = dict(
        nodes=g.number_of_nodes(),
        usable_edges=g.number_of_edges(),
        components_touching_registry=len(components),
        components_several_anchors=sum(x["anchors"] > 1 for x in components),
        two_step_paths=len(paths),
        graphml_nodes=neighbourhood.number_of_nodes(),
        graphml_edges=neighbourhood.number_of_edges(),
    )
    return counts


def main():
    init()
    d = connect()
    attach(d)
    graph_tables(d)
    m = materialize_graph(d)
    for t in [
        "alias_change_edges",
        "anchor_switches",
        "alias_reviews",
        "alias_history",
        "alias_proximity_bids",
        "registry_edges",
    ]:
        m[t] = count(d, t)
    checkpoint("networks", m)
    d.close()


if __name__ == "__main__":
    main()
