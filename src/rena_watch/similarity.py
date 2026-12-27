"""Review candidates only. A score estimates agreement with a masked SEAO field,
within a retrospective shortlist. Never write these scores into the award ledger."""

import re
from collections import Counter, defaultdict

import networkx as nx
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from rapidfuzz import fuzz, process
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .common import IDENTITY, LEADS, checkpoint, connect, count, export, init, save_json
from .identity import consortium, loose_key, name_key


def candidates(inputs, reference, cutoff=85):
    """Pruned exhaustive string similarity plus token-permutation and internal full names."""
    ref = defaultdict(set)
    spans = defaultdict(set)
    for k, target in reference:
        label = loose_key(k)
        if len(label) < 5:
            continue
        ref[label].add((k, target))
        if len(label) >= 10 and (" " in label or len(label) >= 14) and not re.fullmatch(r"\d+", label):
            spans[label.split()[0]].add(label)
    choices = sorted(ref)
    labels = defaultdict(list)
    for x in inputs:
        label = loose_key(x)
        if len(label) >= 5:
            labels[label].append(x)
    keys = sorted(labels)
    for start in range(0, len(keys), 384):
        block = keys[start : start + 384]
        scores = process.cdist(
            block, choices, scorer=fuzz.ratio, score_cutoff=cutoff, workers=3, dtype=np.uint8
        )
        # Equality under a change in token order, independently of edit distance.
        if start == 0:
            tokens = defaultdict(set)
            for s in choices:
                tokens[" ".join(sorted(s.split()))].add(s)
        for i, k in enumerate(block):
            sims = {choices[j] for j in np.flatnonzero(scores[i])}
            sims.update(tokens[" ".join(sorted(k.split()))])
            for w in set(k.split()):
                for v in spans.get(w, []):
                    if " " + v + " " in " " + k + " ":
                        sims.add(v)
            for x in labels[k]:
                for v in sorted(sims):
                    for alias, target in sorted(ref[v]):
                        yield x, alias, target, k, v


def features(x, a, k, v):
    nums = lambda s: tuple(re.findall(r"\d{3,}", s))
    n1, n2 = nums(k), nums(v)
    return [
        int(name_key(x) == name_key(a)),
        int(k == v),
        fuzz.ratio(k, v) / 100,
        fuzz.token_sort_ratio(k, v) / 100,
        min(len(k), len(v)) / max(len(k), len(v)),
        int(bool(n1 or n2) and n1 != n2),
        int(consortium(x)),
        min(36, len(k)) / 36,
        int(" " + v + " " in " " + k + " "),
    ]


def main():
    init()
    d = connect()
    all_names = d.execute("""select distinct name from (
     select name from resolved_contracts where in_window or ending>='2021-12-27'
     union all select name from bid_scope) where name is not null order by 1""").fetchall()
    ref = d.execute("select distinct name,entity from anchors_names order by 1,2").fetchall()
    rows = []
    for x, a, t, k, v in candidates([r[0] for r in all_names], ref):
        rows.append(
            dict(supplier=x, alias=a, entity=t, loose=k, reference_key=v, features=features(x, a, k, v))
        )
    print("candidate dictionary", len(rows), flush=True)
    table = pa.Table.from_pylist(rows)
    d.register("matches_raw", table)
    d.execute("""
    CREATE OR REPLACE TABLE similar_forms AS
      SELECT * FROM matches_raw;
    CREATE OR REPLACE TEMP TABLE activities AS
      SELECT raw_id,name,neq,resolved,award_on event_day,reference,ocid,amount,CASE WHEN active_award THEN 'award' ELSE 'inactive' END kind
       FROM resolved_contracts WHERE in_window
      UNION ALL
      SELECT ocid||'/'||bidder_key,name,neq,neq,close_day,reference,ocid,bid_amount,'bid' FROM bid_scope
      UNION ALL
      SELECT a.raw_id||'/'||concat_ws('/',c.nature,c.change_id,c.changed_on),a.name,a.neq,a.resolved,c.changed_on,a.reference,a.ocid,c.amount,'change'
      FROM change_scope c JOIN resolved_contracts a USING(raw_id);
    CREATE OR REPLACE TEMP TABLE string_pool AS
      WITH joined AS (
       SELECT DISTINCT l.*,c.alias,c.entity,c.loose,c.reference_key,c.features,
         bool_or(a.valid_from<=l.event_day AND (a.valid_until IS NULL OR a.valid_until>=l.event_day)) over w dated_name,
         bool_or(a.first_seen<=l.event_day) over w prior_rena_name
       FROM activities l JOIN similar_forms c ON l.name=c.supplier JOIN anchors_names a ON c.entity=a.entity AND c.alias=a.name
       WINDOW w AS (PARTITION BY l.kind,l.raw_id,c.entity,c.alias))
      SELECT * FROM joined
      QUALIFY row_number() over(partition by kind,raw_id,entity order by features[1] desc,features[2] desc,
                  features[3] desc,dated_name desc nulls last,alias)=1;
    CREATE OR REPLACE TEMP TABLE scored_in AS
      SELECT *,coalesce(dated_name,false) usable_name,
          count(*) over (partition by kind,raw_id) n_similar_anchors
      FROM string_pool;
    """)
    tab = d.execute("""select distinct name,entity,alias,features,usable_name,neq from scored_in
                        where kind='award' and neq is not null order by 1,2,3,5,6""").fetchall()

    def f(row):
        return row[3] + [int(row[4])]

    X = np.array([f(z) for z in tab], float)
    y = np.array([int(z[1] == z[5]) for z in tab])
    graph = nx.Graph()
    for x, t, a, _, _, n in tab:
        graph.add_edge("id/" + n, "key/" + loose_key(x))
        # True reported ID and normalized source-name groups. Stress test also purges candidate IDs and aliases.
    buckets = {k: i for i, comp in enumerate(nx.connected_components(graph)) for k in comp}
    groups = np.array([buckets["id/" + z[5]] for z in tab])
    out = np.full(len(y), np.nan)
    purged = out.copy()

    def estimator():
        return make_pipeline(
            StandardScaler(), LogisticRegression(alpha=4.0, solver="lbfgs", max_iter=600)
        )

    folds = []
    for ti, vi in StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=20261227).split(
        X, y, groups
    ):
        assert not set(groups[ti]).intersection(groups[vi])
        if len(set(y[ti])) < 2:
            raise ValueError("Insufficient ground truth")
        out[vi] = estimator().fit(X[ti], y[ti]).predict_proba(X[vi])[:, 1]
        held_ids = set(a for i in vi for a in (tab[i][1], tab[i][5]))
        held_forms = set(loose_key(tab[i][j]) for i in vi for j in (0, 2))
        keep = [
            i
            for i in ti
            if not {tab[i][1], tab[i][5]} & held_ids
            and not {loose_key(tab[i][0]), loose_key(tab[i][2])} & held_forms
        ]
        purged[vi] = estimator().fit(X[keep], y[keep]).predict_proba(X[vi])[:, 1]
        folds.append(
            dict(
                test=int(len(vi)),
                positive=int(y[vi].sum()),
                purged_train=len(keep),
                purged_positive=int(y[keep].sum()),
            )
        )
    est = estimator().fit(X, y)

    def stats(x):
        pick = x >= 0.9
        return dict(
            n=int(pick.sum()),
            tp=int(y[pick].sum()),
            fp=int((1 - y[pick]).sum()),
            missed=int(y[~pick].sum()),
        )

    thresholds = [0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.01]
    bins = []
    for a, b in zip(thresholds, thresholds[1:]):
        sub = (out >= a) & (out < b)
        if any(sub):
            bins.append(
                dict(
                    lo=a,
                    hi=b,
                    n=int(sub.sum()),
                    predicted=float(out[sub].mean()),
                    observed=float(y[sub].mean()),
                )
            )
    save_json(
        IDENTITY / "linkage_diagnostics.json",
        dict(
            unit="distinct name, alias, dated flag, candidate and stated NEQ among shortlisted awards",
            n=len(y),
            positive=int(y.sum()),
            components=int(len(set(groups))),
            folds=folds,
            largest=int(max(Counter(groups).values())),
            mean_precision=float(average_precision_score(y, out)),
            auc=float(roc_auc_score(y, out)),
            brier=float(brier_score_loss(y, out)),
            heldout=stats(out),
            lexical=stats(X[:, 0]),
            dated_lexical=stats(X[:, 0] * X[:, -1]),
            calibration=bins,
            purged=stats(purged),
            purged_brier=float(brier_score_loss(y, purged)),
            baseline_brier=float(y.mean() * (1 - y.mean())),
            cutoff=0.90,
        ),
    )
    pq.write_table(
        pa.Table.from_pylist(
            [
                dict(
                    name=z[0],
                    entity=z[1],
                    alias=z[2],
                    dated=z[4],
                    reported=z[5],
                    component=int(g),
                    score=float(v),
                    purged_score=float(pv),
                )
                for z, g, v, pv in zip(tab, groups, out, purged)
            ]
        ),
        IDENTITY / "masked_id_predictions.parquet",
        compression="zstd",
    )
    pool = d.execute(
        "select distinct name,alias,entity,features,usable_name from scored_in order by 1,2,3,5"
    ).fetchall()
    pred = est.predict_proba(np.array([f(z) for z in pool]))[:, 1]
    d.register(
        "score_map",
        pa.Table.from_pylist(
            [
                dict(name=z[0], alias=z[1], entity=z[2], usable_name=z[4], masked_id_score=float(v))
                for z, v in zip(pool, pred)
            ]
        ),
    )
    d.execute("""
     CREATE OR REPLACE TABLE similarity_review AS
       SELECT a.* EXCLUDE(features),a.features[1] exact_normalized, a.features[2] loose_equal,a.features[3] ratio,
       a.features[6] different_numbers,a.features[7] joint_marker,b.masked_id_score,
       CASE WHEN a.neq=a.entity THEN 'reported concordance'
            WHEN a.neq IS NOT NULL THEN 'different reported identity'
            WHEN a.resolved=a.entity THEN 'supported concordance'
            WHEN a.resolved IS NOT NULL THEN 'different supported identity'
            WHEN b.masked_id_score>=.9 THEN 'review candidate' ELSE 'weak or ambiguous' END review,
       p.period_id,p.listed,p.screen_end, a.event_day BETWEEN p.listed AND p.screen_end in_interval
       FROM scored_in a JOIN score_map b USING(name,alias,entity,usable_name)
        JOIN eligible_screen p ON a.entity=p.entity;
     CREATE OR REPLACE TABLE unresolved_similarity AS
       SELECT * FROM similarity_review WHERE in_interval AND resolved IS NULL
       ORDER BY masked_id_score DESC,kind,raw_id;
    """)
    export(d, "similarity_review", IDENTITY / "similarity_review.parquet")
    export(d, "unresolved_similarity", LEADS / "unresolved_similarity.csv")
    export(d, "similar_forms", IDENTITY / "name_candidates.parquet")
    checkpoint(
        "similarity",
        dict(
            names=len(all_names),
            ref=len(ref),
            dictionary_pairs=len(rows),
            shortlist=count(d, "similarity_review"),
            masked=stats(out),
            unresolved_temporal=count(d, "unresolved_similarity"),
            proposed=d.execute(
                "select kind,count(distinct raw_id) from unresolved_similarity where masked_id_score>=.9 group by 1 order by 1"
            ).fetchall(),
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
