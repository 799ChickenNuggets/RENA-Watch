"""Retrospective matched risk sets. Date-indexed award observations are not receipts or proof of service."""

import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import product

import numpy as np

from .common import RESULTS, VERIFIED, checkpoint, connect, export, init
from .lifecycle import attach, stage

OUT = VERIFIED / "quantitative"
SHARED = RESULTS / "statistics"
FREEZE = date(2026, 12, 20)
SEED = 27617
WINDOWS = [30, 60, 90, 180, 365, 730]
TRIALS = 20000
METHODS = ["matched", "narrow", "broad", "dated", "explicit", "risk_set", "size_today", "trajectory"]
MEASURES = ["contracts", "any", "value", "log_value", "buyers", "market_bp"]
FEATURES = [
    "n",
    "log_n",
    "log_volume",
    "no_value",
    "customers",
    "months",
    "age",
    "age_missing",
    "city",
    "health",
    "school",
    "state",
    "winter",
    "summer",
    "autumn",
    "works",
    "service",
    "recent",
    "short",
    "lag",
]


def save(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    keys = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w") as stream:
        writer = csv.DictWriter(stream, keys)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: round(float(x), 8) if isinstance(x, (float, np.floating)) else x
                    for k, x in row.items()
                }
            )


def fdr(ps):
    p = np.asarray(ps, dtype=float)
    idx = np.argsort(p)
    q = np.zeros_like(p)
    q[idx] = np.minimum.accumulate((p[idx] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1].clip(0, 1)
    return q


def inference(x, rng):
    x = np.asarray(x, float)
    n = len(x)
    if n < 3:
        return dict(ci_low=None, ci_high=None, sign_p=None)
    b = rng.integers(0, n, (TRIALS, n))
    lo, hi = np.quantile(x[b].mean(axis=1), [0.025, 0.975])
    active = x[x != 0]
    if len(active) <= 16:
        signs = np.array(list(product([-1, 1], repeat=len(active)))).reshape(
            2 ** len(active), len(active)
        )
        obs = abs(active.sum())
        p = np.mean(np.abs((signs * active).sum(axis=1)) >= obs - 1e-8)
    else:
        signs = rng.integers(0, 2, (TRIALS, len(active)), dtype="int8") * 2 - 1
        p = (1 + np.sum(np.abs((signs * active).sum(axis=1)) >= abs(active.sum()) - 1e-8)) / (TRIALS + 1)
    return dict(ci_low=float(lo), ci_high=float(hi), sign_p=float(p))


def init_tables(d):
    # No XML event is added where JSON is used. REQ date of constitution is a reconstructed fixed attribute.
    stage(
        d,
        "calendar history",
        """
    CREATE OR REPLACE TABLE event_history AS
      WITH spine AS (
       SELECT 'J' origin,raw_id,award_on,amount,resolved AS id_,neq,category,municipal,block_key(buyer) client,
         left(class_code,2) industry, upper(left(fsa,1)) geo, seen_first captured,
         seao,reference,method_id
       FROM resolved_contracts WHERE active_award AND award_on BETWEEN DATE '2021-03-01' AND DATE '2026-12-20'
       UNION ALL
       SELECT 'X',concat_ws('/',src,member,row_no,neq),award_on,amount,neq AS id_,neq,
          CASE category WHEN '1' THEN 'goods' WHEN '2' THEN 'services' WHEN '3' THEN 'works' END category,
          municipal,block_key(buyer),left(class_code,2),upper(left(fsa,1)),batch,seao,reference,'XML'
       FROM xml_winners WHERE award_on BETWEEN DATE '2019-12-27' AND DATE '2021-02-28')
     SELECT *,month(award_on) mon,
        CASE WHEN municipal='1' THEN 'muni'
             WHEN regexp_matches(client,'sante|cisss|ciusss|h[o]pital|hospital|medical|hospitalier|chum|chus|soins') THEN 'health'
             WHEN regexp_matches(client,'scolaire|universit|cegep|college|school board|education|polytechnique') THEN 'edu'
             WHEN regexp_matches(client,'ministere|gouvernement|transports et de|secretariat|sous secretariat') THEN 'state'
             ELSE 'other' END institution
     FROM spine;
    CREATE OR REPLACE TABLE entry_cohort AS
     WITH e AS (
      SELECT f.*,coalesce(p.ever_provisional,false) provisional,coalesce(p.gap,false) gap,
       EXISTS(SELECT 1 FROM status_documents dd WHERE dd.neq=f.neq AND dd.kind='announcement') group_notice,
       EXISTS(SELECT 1 FROM status_documents dd WHERE dd.neq=f.neq AND dd.kind='stay') stay_known,
       coalesce(p.next_full<=p.scheduled_end,false) early_exit
      FROM first_event f LEFT JOIN periods p ON f.first_id=p.period_id
      WHERE f.listed>=DATE '2021-12-27' AND f.listed<DATE '2026-12-27')
     SELECT e.*,(NOT provisional AND NOT gap AND NOT group_notice) primary_candidate,
       count(h.raw_id) pre_n, count(h.neq) pre_exact,count(h.raw_id) filter(h.captured<e.listed) pre_capture,
       sum(h.amount) pre_value, count(h.amount) pre_known, count(h.raw_id) filter(h.award_on>=e.listed-365) recent_n
     FROM e LEFT JOIN event_history h ON h.id_=e.neq AND h.award_on BETWEEN e.listed-730 AND e.listed-1
     GROUP BY ALL;
     """,
    )
    export(d, "entry_cohort", OUT / "entry_cohort.csv")
    export(d, "event_history", OUT / "event_history.parquet")


def profiles(d, dt, method):
    flt = {"dated": " AND captured<ev AND neq IS NOT NULL", "explicit": " AND neq IS NOT NULL"}.get(
        method, ""
    )
    return d.execute(
        """
    WITH base AS (SELECT *,?::date ev FROM event_history WHERE id_ IS NOT NULL),
    pre AS (SELECT * FROM base WHERE award_on BETWEEN ev-730 AND ev-1 """
        + flt
        + """),
    g AS (SELECT ev,id_,count(*)::DOUBLE n,ln(1+count(*)) log_n,
         ln(1+greatest(0,coalesce(sum(amount),0)))::DOUBLE log_volume, 1-count(amount)/count(*) no_value,
         count(distinct client)::DOUBLE customers, count(distinct date_trunc('month',award_on))::DOUBLE AS months,
         avg((institution='muni')::int) city, avg((institution='health')::int) health, avg((institution='edu')::int) school,
         avg((institution='state')::int) state,avg((mon IN (12,1,2))::int) winter,avg((mon IN (6,7,8))::int) summer,
         avg((mon IN (9,10,11))::int) autumn, avg((coalesce(category,'other')='works')::int) works,
         avg((coalesce(category,'other')='services')::int) service,avg((award_on>=ev-365)::int) recent,
         avg((award_on>=ev-90)::int) short,min(ev-award_on)::DOUBLE AS lag,
         coalesce(mode(category ORDER BY category),'other') sector,
         coalesce(mode(industry ORDER BY industry),'?') ind,
         coalesce(mode(geo ORDER BY geo),'?') geo,
         coalesce(mode(client ORDER BY client),'?') top_buyer
         FROM pre GROUP BY 1,2)
     SELECT g.*,CASE WHEN q.constituted<=ev THEN least(150,(ev-q.constituted)/365.25) ELSE 0 END age,
       CASE WHEN q.constituted<=ev THEN 0.0::DOUBLE ELSE 1.0::DOUBLE END age_missing,
       coalesce(q.size_band,'?') current_size,
       (f.listed IS NULL) unlisted,coalesce(f.listed>ev,true) not_yet
       FROM g LEFT JOIN req_entities q ON q.neq=g.id_
       LEFT JOIN first_event f ON f.neq=g.id_
       ORDER BY g.id_""",
        [dt],
    ).fetchnumpy()


def choose(v, ix, style, used, dt):
    # Sector is mandatory. The narrow design also requires same postal prefix and UNSPSC division.
    base = v["not_yet"] if style == "risk_set" else v["unlisted"]
    mask = base & (v["sector"] == v["sector"][ix])
    mask &= np.abs(v["log_n"] - v["log_n"][ix]) <= math.log(5)
    avl = (
        (v["no_value"] == 1)
        | (v["no_value"][ix] == 1)
        | (np.abs(v["log_volume"] - v["log_volume"][ix]) <= math.log(12))
    )
    mask &= avl
    if style == "narrow":
        mask &= (
            (v["ind"] == v["ind"][ix])
            & (v["geo"] == v["geo"][ix])
            & (v["ind"] != "?")
            & (v["geo"] != "?")
        )
        mask &= np.abs(v["log_n"] - v["log_n"][ix]) <= math.log(2.5)
    cand = np.flatnonzero(mask)
    if not len(cand):
        return None

    def diff(k):
        return np.asarray(v[k][cand] - v[k][ix], float)

    def a(k):
        return np.abs(diff(k))

    def neq(k):
        return (v[k][cand] != v[k][ix]).astype(float)

    dist = (
        2.3 * a("log_n")
        + 0.70 * a("log_volume")
        + a("no_value") * 1.1
        + 0.4 * neq("geo")
        + a("lag") / 300
    )
    if style != "broad":
        dist += 1.2 * neq("ind") + 0.55 * neq("geo") + 0.42 * neq("top_buyer") + 0.8 * a("age_missing")
        dist += np.where(a("age_missing") > 0, 0, np.minimum(a("age") / 25, 1.3))
        dist += 0.7 * sum(a(k) for k in ("city", "health", "school", "state"))
        dist += 0.35 * sum(a(k) for k in ("winter", "summer", "autumn"))
        dist += (
            0.65 * a("recent")
            + 0.4 * a("short")
            + 0.12 * a("months")
            + 0.25 * np.abs(np.log1p(v["customers"][cand]) - np.log1p(v["customers"][ix]))
        )
    if style == "trajectory":
        for frac in [v["recent"], 1 - v["recent"], v["short"]]:
            dist += 5.5 * np.abs(np.log1p(v["n"][cand] * frac[cand]) - np.log1p(v["n"][ix] * frac[ix]))
        dist += a("lag") / 95 + 1.3 * a("age_missing")
    if style == "size_today":
        dist += 0.7 * neq("current_size")
    for j in np.argsort(dist, kind="stable"):
        i = cand[j]
        if v["id_"][i] not in used:
            return int(i), float(dist[j]), len(cand)
    return None


def matching(d):
    data = d.execute(
        "select neq,listed,stay_known,early_exit from entry_cohort where primary_candidate and pre_n>0 order by listed,neq"
    ).fetchall()
    grouped = defaultdict(list)
    for row in data:
        grouped[row[1]].append(row)
    used = defaultdict(set)
    allrows = []
    loss = []
    for j, (day, group) in enumerate(grouped.items()):
        for filter_, methods in [
            ("matched", ["matched", "narrow", "broad", "risk_set", "size_today", "trajectory"]),
            ("dated", ["dated"]),
            ("explicit", ["explicit"]),
        ]:
            v = profiles(d, day, filter_)
            idx = {k: i for i, k in enumerate(v["id_"])}
            for neq, day, stay, early in group:
                for style in methods:
                    i = idx.get(neq)
                    m = choose(v, i, style, used[style], day) if i is not None else None
                    if m is None:
                        loss.append(
                            dict(
                                neq=neq,
                                day=day,
                                style=style,
                                reason="no pre history" if i is None else "no common support",
                            )
                        )
                        continue
                    k, cost, n = m
                    control = v["id_"][k]
                    used[style].add(control)
                    row = dict(
                        style=style,
                        day=day,
                        anchor=neq,
                        control=control,
                        cost=cost,
                        pool=n,
                        stay=stay,
                        early=early,
                    )
                    for key in FEATURES + ["ind", "geo", "top_buyer", "sector", "current_size"]:
                        row["a_" + key] = v[key][i]
                        row["c_" + key] = v[key][k]
                    allrows.append(row)
        if j % 10 == 0:
            print("event dates", j + 1, "/", len(grouped), flush=True)
    save(allrows, OUT / "pairs.csv")
    save(loss, OUT / "unmatched.csv")
    d.execute(
        "CREATE OR REPLACE TABLE individual_pairs AS FROM read_csv(?, types={'anchor':'VARCHAR','control':'VARCHAR'},sample_size=-1)",
        [str(OUT / "pairs.csv")],
    )
    return allrows


def balance(rows):
    out = []
    for style in METHODS:
        k = [r for r in rows if r["style"] == style]
        if not k:
            continue
        for feat in FEATURES:
            a = np.asarray([r["a_" + feat] for r in k], float)
            c = np.asarray([r["c_" + feat] for r in k], float)
            pool = np.sqrt((a.var(ddof=1) + c.var(ddof=1)) / 2)
            out.append(
                dict(
                    style=style,
                    n=len(k),
                    feature=feat,
                    anchor=a.mean(),
                    control=c.mean(),
                    smd=(a.mean() - c.mean()) / pool if pool > 0 else None,
                    exact=np.mean(a == c),
                )
            )
        for feat in ["sector", "ind", "geo", "top_buyer", "current_size"]:
            out.append(
                dict(
                    style=style,
                    n=len(k),
                    feature=feat,
                    exact=np.mean([r["a_" + feat] == r["c_" + feat] for r in k]),
                )
            )
    save(out, SHARED / "balance.csv")


def measures(events, low, high, market, base):
    subset = [r for r in events if low <= r[0] <= high]
    value = sum((float(x[1]) for x in subset if x[1] is not None), 0.0)
    clients = {x[2] for x in subset if x[2]}
    known = sum(x[1] is not None for x in subset)
    return dict(
        contracts=len(subset),
        any=int(bool(subset)),
        value=value,
        log_value=np.log1p(max(0, value)),
        buyers=len(clients),
        retained=len(clients & base),
        lost=len(base - clients),
        unknown=len(subset) - known,
        market_bp=1e4 * value / market if market > 0 else 0,
    )


def outcomes(d):
    # Raw pre and post outcomes always use the same retrospective horizon. Dated refers to matching features only.
    years = d.execute(
        """select award_on,sum(coalesce(amount,0)) from event_history group by 1 order by 1"""
    ).fetchall()
    market = Counter({dt: float(vol) for dt, vol in years})
    pairs = d.execute(
        "select style,day,anchor,control,stay,early,a_sector from individual_pairs order by 1,2,3"
    ).fetchall()
    orgs = defaultdict(list)
    for ident, dt, value, client, explicit, cap in d.execute("""
     SELECT id_,award_on,amount,client,neq is not null,captured FROM event_history h
        WHERE id_ IN (SELECT anchor FROM individual_pairs UNION SELECT control FROM individual_pairs)
        ORDER BY id_,award_on,raw_id
    """).fetchall():
        orgs[ident].append((dt, value, client, explicit, cap))
    periods = [("far", -730, -366), ("near", -365, -1), ("entry", 0, 0)]
    periods += [("post" + str(h), 1, h) for h in WINDOWS]
    periods += [
        ("bin" + str(i), 90 * i if i < 0 else 90 * i + 1, 90 * (i + 1) - 1 if i < 0 else 90 * (i + 1))
        for i in range(-8, 8)
    ]
    grouped = defaultdict(list)
    records = []
    # cache the market totals by event day
    mkt = {}
    for style, day, a, c, stay, early, sector in pairs:
        for actor, ident in [("a", a), ("c", c)]:
            seq = [
                ((dt - day).days, v, b, known, cap)
                for dt, v, b, known, cap in orgs[ident]
                if style != "explicit" or known
            ]
            pre = {b for u, v, b, known, cap in seq if -730 <= u < 0 and b}
            for label, lo, hi in periods:
                if day + timedelta(days=hi) > FREEZE:
                    continue
                key = (day, lo, hi)
                if key not in mkt:
                    mkt[key] = sum(market[day + timedelta(days=k)] for k in range(lo, hi + 1))
                metrics = measures(seq, lo, hi, mkt[key], pre)
                rec = dict(
                    style=style,
                    day=day,
                    anchor=a,
                    control=c,
                    actor=actor,
                    label=label,
                    lo=lo,
                    hi=hi,
                    sector=sector,
                    eligible_days=(FREEZE - day).days,
                    stay=stay,
                    early=early,
                    baseline_clients=len(pre),
                    **metrics,
                )
                records.append(rec)
                grouped[(style, label, actor)].append(rec)
    save(records, OUT / "event_windows.csv")
    d.execute(
        """CREATE OR REPLACE TABLE event_windows AS FROM read_csv(?, types={'anchor':'VARCHAR','control':'VARCHAR'},sample_size=-1)""",
        [str(OUT / "event_windows.csv")],
    )
    return grouped


def aggregate(rows, metric):
    x = np.asarray([r[metric] for r in rows], float)
    return dict(mean=x.mean(), median=np.median(x), total=x.sum())


def reports(d):
    g = outcomes(d)
    rng = np.random.default_rng(SEED)

    def get(style, lab, h, extra=60, flt=lambda row: True):
        a, b = (
            [r for r in g[(style, lab, actor)] if r["eligible_days"] >= h + extra and flt(r)]
            for actor in ("a", "c")
        )
        assert [x["anchor"] for x in a] == [x["anchor"] for x in b]
        return a, b

    def series(a, b, metric):
        return np.asarray([[r[metric] for r in rows] for rows in (a, b)], float)

    def summarize(a, b):
        if not len(a):
            return {}
        row = dict(n=len(a))
        for key in [
            "contracts",
            "any",
            "value",
            "log_value",
            "buyers",
            "market_bp",
            "retained",
            "unknown",
        ]:
            x, y = series(a, b, key)
            row.update(
                {"anchor_" + key: x.mean(), "control_" + key: y.mean(), "delta_" + key: (x - y).mean()}
            )
        return row

    estimates = []
    sen = []
    segments = []
    evidence = []
    bin_rows = []
    for h in WINDOWS:
        lab = "post" + str(h)
        a, b = get("matched", lab, h)
        if not a:
            continue
        for feat in MEASURES:
            x, y = series(a, b, feat)
            dif = x - y
            estimates.append(
                dict(
                    horizon=h,
                    measure=feat,
                    n=len(a),
                    anchor=x.mean(),
                    control=y.mean(),
                    delta=dif.mean(),
                    med_anchor=np.median(x),
                    med_control=np.median(y),
                    med_delta=np.median(dif),
                    total_anchor=x.sum(),
                    total_control=y.sum(),
                    **inference(dif, rng),
                )
            )
        for style in METHODS:
            for buf in [0, 60, 90, 180] if style == "matched" else [60]:
                for tag, flt in [("all", lambda r: True)] + (
                    [
                        ("stable_observed", lambda r: not (r["early"] or r["stay"])),
                        ("balanced_730", lambda r: r["eligible_days"] >= 790),
                    ]
                    if buf == 60 and style == "matched"
                    else []
                ):
                    x, y = get(style, lab, h, buf, flt)
                    if len(x) >= 3:
                        sen.append(dict(style=style, days=h, buffer=buf, sample=tag, **summarize(x, y)))
        for label in ("works", "goods", "services", "other", "pre_migration", "post_migration"):

            def selected(r):
                if label == "pre_migration":
                    return r["day"] < date(2024, 6, 1)
                if label == "post_migration":
                    return r["day"] >= date(2024, 6, 1)
                return r["sector"] == label

            x, y = get("matched", lab, h, 60, selected)
            if len(x) >= 5:
                segments.append(dict(horizon=h, segment=label, **summarize(x, y)))
        if h in [90, 365, 730]:
            for label in ("far", "near", "entry", lab):
                x, y = get("matched", label, h)
                evidence.append(dict(horizon=h, window=label, **summarize(x, y)))
        if h in [365, 730]:
            for i in range(-8, 4 if h == 365 else 8):
                x, y = get("matched", "bin" + str(i), h)
                row = dict(horizon=h, lo=x[0]["lo"], hi=x[0]["hi"], **summarize(x, y))
                row.update(inference(np.subtract(*series(x, y, "contracts")), rng))
                bin_rows.append(row)
    if estimates:
        ok = [x for x in estimates if x.get("sign_p") is not None]
        for x, q in zip(ok, fdr([x["sign_p"] for x in ok])):
            x["q_BH"] = q
    pretests = []
    for h in [90, 365, 730]:
        x, y = get("matched", "near", h)
        if not x:
            continue
        b, c = get("matched", "far", h)
        for key in ["contracts", "log_value", "buyers"]:
            near = series(x, y, key)
            far = series(b, c, key)
            contrast = np.subtract(*near) - np.subtract(*far)
            pretests.append(
                dict(
                    horizon=h,
                    measure=key,
                    n=len(x),
                    earlier_gap=np.subtract(*far).mean(),
                    recent_gap=np.subtract(*near).mean(),
                    change=contrast.mean(),
                    **inference(contrast, rng),
                )
            )
    for style in METHODS[1:]:
        x, y = get(style, "near", 365)
        b, c = get(style, "far", 365)
        if len(x) < 3:
            continue
        for key in ["contracts", "log_value", "buyers"]:
            near = series(x, y, key)
            far = series(b, c, key)
            contrast = np.subtract(*near) - np.subtract(*far)
            pretests.append(
                dict(
                    horizon=365,
                    style=style,
                    measure=key,
                    n=len(x),
                    earlier_gap=np.subtract(*far).mean(),
                    recent_gap=np.subtract(*near).mean(),
                    change=contrast.mean(),
                    **inference(contrast, rng),
                )
            )
    for row in pretests:
        row.setdefault("style", "matched")
    for row, q in zip(pretests, fdr([r["sign_p"] for r in pretests])):
        row["q_BH"] = q
    for name, rows in [
        ("estimates", estimates),
        ("sensitivity", sen),
        ("segments", segments),
        ("balanced", evidence),
        ("path", bin_rows),
        ("pretrend", pretests),
    ]:
        save(rows, SHARED / (name + ".csv"))
    # all first entries, including no active history, separate denominator from the matched sample
    d.execute("""
    CREATE OR REPLACE TABLE all_event_activity AS WITH k AS (
     SELECT c.neq,c.listed,c.primary_candidate,c.pre_n,c.recent_n,s.h AS horizon,
      count(a.id_) AS post_n, count(a.amount) known, sum(a.amount) post_known_value
       FROM entry_cohort c CROSS JOIN (SELECT unnest([30,60,90,180,365,730])::int h) s
       LEFT JOIN event_history a ON c.neq=a.id_ AND a.award_on BETWEEN c.listed+1 AND c.listed+h
       WHERE c.listed+h+60<=DATE '2026-12-20' GROUP BY ALL)
     SELECT * FROM k;
    """)
    export(d, "all_event_activity", OUT / "unmatched_population.parquet")
    export(
        d,
        """select horizon, count(*) as suppliers,countif(pre_n=0) as no_history,countif(post_n>0) as with_post,
      sum(post_n) as post_lines,countif(pre_n>0) active, countif(pre_n>0 and post_n>0) active_with_post,
      sum(known) known_price_count,sum(post_known_value) known_price_sum
      from all_event_activity group by 1 order by 1""",
        SHARED / "all_first_entries.csv",
    )
    checkpoint(
        "event_results",
        dict(
            rows=len(estimates),
            paired=[(r["horizon"], r["n"]) for r in estimates if r["measure"] == "contracts"],
            seed=SEED,
            draws=TRIALS,
        ),
    )


def main():
    init()
    d = connect()
    attach(d)
    OUT.mkdir(exist_ok=True, parents=True)
    SHARED.mkdir(exist_ok=True, parents=True)
    if "--reuse-pairs" not in sys.argv:
        init_tables(d)
        rows = matching(d)
        balance(rows)
        checkpoint("matching_study", dict(pairs=Counter(r["style"] for r in rows)))
    reports(d)
    d.close()


if __name__ == "__main__":
    main()
