"""Date-masked register interpolation and forecast, plus a calendar-split linkage stress test.

The target is presence in a complete-file observation, never legal eligibility.
Prediction code cannot read hidden observations. The finite scoring frame uses
retrospectively known keys to give the false-positive denominator a definition.
"""

import csv
from collections import defaultdict
from datetime import timedelta
from bisect import bisect_right

from .eligibility import month_shift


def project(training_observations, full_training_dates, target):
    """The register-only screen in history.py, evaluated on a day hidden from training."""
    assert target not in full_training_dates
    assert all(when != target for when, _, _, _ in training_observations)
    assert list(full_training_dates) == sorted(full_training_dates)
    latest = {}
    for observed, neq, start, end in training_observations:
        if not neq or start is None or start > target:
            continue
        key = (neq, start)
        if key not in latest or observed > latest[key][0]:
            latest[key] = (observed, end)
    prediction = set()
    for key, (last, end) in latest.items():
        following = bisect_right(full_training_dates, last)
        if following < len(full_training_dates) and full_training_dates[following] <= target:
            continue
        until = end if end is not None else month_shift(key[1], 3)
        if target <= until:
            prediction.add(key)
    return prediction


def score(pred, truth, frame):
    if not (truth | pred) <= frame:
        raise ValueError("Undefined evaluation frame")
    return dict(
        tp=len(pred & truth), fp=len(pred - truth), fn=len(truth - pred), tn=len(frame - truth - pred)
    )


def metrics(rows):
    a, b, c, d = [sum(r[k] for r in rows) for k in ("tp", "fp", "fn", "tn")]

    def rate(x, n):
        return round(x / n, 8) if n else None

    return dict(
        tp=a,
        fp=b,
        fn=c,
        tn=d,
        precision=rate(a, a + b),
        recall=rate(a, a + c),
        fpr=rate(b, b + d),
        accuracy=rate(a + d, a + b + c + d),
        jaccard=rate(a, a + b + c),
    )


def frames(obs, dates):
    out = []
    universe = {(n, s) for _, n, s, _ in obs if n and s}
    for dt in dates:
        truth = {(n, s) for when, n, s, _ in obs if when == dt and n and s}
        at_risk = {k for k in universe if k[1] <= dt}
        for mode in ("retrospective", "past_only"):
            training = [r for r in obs if r[0] != dt and (mode == "retrospective" or r[0] < dt)]
            full = [d for d in dates if d != dt and (mode == "retrospective" or d < dt)]
            pred = project(training, full, dt)
            seen = {(n, s) for _, n, s, _ in training if n}
            last_complete = max((d for d in full if d < dt), default=None)
            next_complete = min((d for d in full if d > dt), default=None)
            out.append(
                dict(
                    target=dt.isoformat(),
                    mode=mode,
                    prior_full_days=(dt - last_complete).days if last_complete else None,
                    next_full_days=(next_complete - dt).days if next_complete else None,
                    observed=len(truth),
                    recreated=len(pred),
                    absent_from_training=len(truth - seen),
                    **score(pred, truth, at_risk),
                )
            )
    return out


def award_recovery(d, obs, dates, out):
    """Same award dates and IDs, leave one register observation date out at a time."""
    lines = d.execute("""select l.raw_id,l.resolved,l.award_on,l.neq is not null from ledger l
       semi join (select distinct neq from observations) f on l.resolved=f.neq order by 1""").fetchall()

    def flags(sample, full_dates):
        last = {}
        for when, neq, start, end in sample:
            if neq and start:
                last[(neq, start)] = (when, end)
        spans = defaultdict(list)
        for (neq, start), (when, end) in last.items():
            idx = bisect_right(full_dates, when)
            until = end if end else month_shift(start, 3)
            if idx < len(full_dates) and until >= full_dates[idx]:
                until = full_dates[idx] - timedelta(days=1)
            spans[neq].append((start, until))
        return {key for key, neq, day, _ in lines if any(lo <= day <= hi for lo, hi in spans[neq])}

    gold = flags(obs, dates)
    assert gold == {r[0] for r in d.execute("select distinct raw_id from direct_flags").fetchall()}
    seen = sorted({r[0] for r in obs})
    tests = [(dt, flags([r for r in obs if r[0] != dt], [x for x in dates if x != dt])) for dt in seen]
    strict = [p for dt, p in tests if dt in dates]
    current = flags([r for r in obs if r[0] == dates[-1]], dates[-1:])
    allsets = [p for dt, p in tests]
    union = set.union(*allsets)
    with (out / "award_mask_detail.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["raw_id", "base", "live", "drop_one_hits", "drop_complete_hits", "changed_by_omitting"]
        )
        for key in sorted(union | gold | current):
            writer.writerow(
                [
                    key,
                    int(key in gold),
                    int(key in current),
                    sum(key in p for p in allsets),
                    sum(key in p for p in strict),
                    " ".join(dt.isoformat() for dt, p in tests if (key in p) != (key in gold)),
                ]
            )
    return dict(
        reference=len(gold),
        live_only=len(current),
        live_intersection=len(current & gold),
        all_folds=len(allsets),
        min_lines=min(map(len, allsets)),
        max_lines=max(map(len, allsets)),
        stable_base=len(set.intersection(gold, *allsets)),
        ever_additional=len(union - gold),
        folds_with_change=sum(x != gold for x in allsets),
        complete_folds=len(strict),
        stable_after_dropping_complete=len(set.intersection(gold, *strict)),
    )


def linkage(d):
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    # Freeze on the platform migration. A retrospective set of candidates is still in use.
    rows = d.execute("""
      select s.name,s.alias,s.loose,s.reference_key,s.neq,s.entity,s.usable_name,c.features,
        min(s.event_day) filter(l.seen_first < date '2024-06-01' and s.event_day<date '2024-06-01') pre,
        min(s.event_day) filter(s.event_day>=date '2024-06-01') post
       from similarity_review s join similar_forms c on s.name=c.supplier and s.alias=c.alias and s.entity=c.entity
       join ledger l on s.raw_id=l.raw_id where s.kind='award' and s.neq is not null
       group by all order by 1,2,3,4,5,6,7""").fetchall()
    # seen_first alone does not date the name or ID. This is a shift diagnostic.
    train = [r for r in rows if r[8]]
    ids = {v for r in train for v in r[4:6]}
    words = {v for r in train for v in r[2:4]}
    target = [r for r in rows if r[9] and not r[8]]
    novel = [r for r in target if not ids.intersection(r[4:6]) and not words.intersection(r[2:4])]

    def matrix(tab):
        return np.asarray([list(r[7]) + [int(r[6])] for r in tab]), np.asarray(
            [int(r[4] == r[5]) for r in tab]
        )

    X, y = matrix(train)
    model = make_pipeline(
        StandardScaler(), LogisticRegression(alpha=4.0, solver="lbfgs", max_iter=600)
    ).fit(X, y)
    out = {}
    for design, part in [("new_pairs", target), ("new_ids_and_forms", novel)]:
        if not part:
            continue
        Z, actual = matrix(part)
        vals = model.predict_proba(Z)[:, 1]
        assert np.isfinite(vals).all()
        positives = set(np.flatnonzero(actual))
        fitted = set(np.flatnonzero(vals >= 0.9))
        f = set(range(len(part)))
        lexical = set(np.flatnonzero((Z[:, 0] > 0) & (Z[:, -1] > 0)))
        out[design] = dict(
            training=len(train),
            training_positive=int(y.sum()),
            tested=len(part),
            positive=int(actual.sum()),
            at_90=metrics([score(fitted, positives, f)]),
            dated_exact=metrics([score(lexical, positives, f)]),
            brier=round(float(np.mean((vals - actual) ** 2)), 10),
            base_brier=round(float(np.mean((y.mean() - actual) ** 2)), 10),
        )
    return out


def run(d, base):
    from .common import save_json

    base.mkdir(exist_ok=True, parents=True)
    dates = [
        r[0]
        for r in d.execute(
            "select distinct observed from snapshots where not partial order by 1"
        ).fetchall()
    ]
    obs = d.execute(
        "select observed,neq,listed,projected_end from observations where neq is not null order by 1,2,3"
    ).fetchall()
    assert len({r[:3] for r in obs}) == len(obs)
    results = frames(obs, dates)
    with (base / "snapshot_holdouts.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    out = {}
    for mode in ("retrospective", "past_only"):
        sub = [r for r in results if r["mode"] == mode and "2021-12-27" <= r["target"] < "2026-12-27"]
        out[mode] = dict(
            snapshots=len(sub),
            absent_from_training=sum(r["absent_from_training"] for r in sub),
            **metrics(sub),
        )
    out["identity_split"] = linkage(d)
    from .common import VERIFIED

    path = VERIFIED / "quantitative"
    path.mkdir(exist_ok=True, parents=True)
    out["award_masks"] = award_recovery(d, obs, dates, path)
    save_json(base / "holdouts.json", out)
    return out


def main():
    from .common import RESULTS, checkpoint, connect

    d = connect()
    try:
        out = run(d, RESULTS / "diagnostics")
    finally:
        d.close()
    checkpoint("holdout", out)


if __name__ == "__main__":
    main()
