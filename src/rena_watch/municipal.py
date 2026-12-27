"""Independent city cross-check using adjudicated supplements. Names alone do not prove a payee."""

from .common import LEADS, NORMAL, checkpoint, connect, count, export, init
from .lifecycle import attach, stage


def main():
    init()
    d = connect()
    attach(d)
    m = str(NORMAL).replace("'", "''")
    stage(
        d,
        "city date audit",
        f"""
    CREATE OR REPLACE TABLE city_date_exception AS
     SELECT x.src,x._id,x."DATE SIGNATURE" raw_date,c.day_,x.MONTANT raw_cad,c.amount,c.decision,
       CASE WHEN c.day_ IS NULL THEN 'shifted or unknown' WHEN contains(x."DATE SIGNATURE",'/') THEN 'month/day/year'
            WHEN contains(x."DATE SIGNATURE",'févr') THEN 'French short' ELSE 'ISO' END method
      FROM read_parquet('{m}/mtl/m[257]_*.parquet',union_by_name=true) x JOIN mtl_orders c USING(src,_id)
      WHERE try_cast(x."DATE SIGNATURE" AS date) IS NULL OR try_cast(x.MONTANT AS decimal(22,4)) IS NULL
      ORDER BY 1,2;
    """,
    )
    stage(
        d,
        "government identity candidates",
        r"""
    CREATE OR REPLACE MACRO stem_name(v) AS
      trim(regexp_replace(block_key(v),' (inc|incorporated|incorporee|corp|corporation|limitee|ltee|limited|ltd|senc|sec|llp|l l p)$',''));
    CREATE OR REPLACE TABLE municipal_names AS
      WITH s AS (SELECT neq,coalesce(neq,split_part(period_id,'/',1)) entity,period_id,legal_name,listed,screen_end FROM historical_intervals),
      x AS (SELECT s.*,legal_name AS name_,'register' role_ FROM s
       UNION ALL SELECT s.*,n.name,'REQ' FROM s JOIN req_names n USING(neq)
       UNION ALL SELECT s.*,unnest([v.supplier_name,v.other_name]),'directory' FROM s JOIN mtl_suppliers v USING(neq))
      SELECT DISTINCT *,block_key(name_) nm,stem_name(name_) stem FROM x WHERE length(stem_name(name_))>=5;
    CREATE OR REPLACE TABLE municipal_extended AS
      WITH x AS (SELECT *,block_key(supplier) key_,stem_name(supplier) stem FROM city_pool
       WHERE day_>=DATE '2021-12-27' AND day_<DATE '2026-12-27'),
      matched AS (
       SELECT x.*,n.neq,n.legal_name,n.listed,n.screen_end,n.period_id,
             bool_or(x.key_=n.nm) strict_,bool_or(n.role_='directory' AND x.key_=n.nm) directory_exact,
             bool_or(n.role_='REQ' AND x.key_=n.nm) req_exact,string_agg(distinct role_,',' order by role_) links
        FROM x JOIN municipal_names n ON x.stem=n.stem AND x.day_ BETWEEN n.listed AND n.screen_end
        GROUP BY ALL)
      SELECT * FROM matched ORDER BY day_,src,_id;
    CREATE OR REPLACE TABLE snow_recovery AS
      WITH a AS (SELECT * FROM snow WHERE Entreprise IS NOT NULL),
      b AS (SELECT * FROM snow WHERE TransactionID IS NOT NULL)
      SELECT b.src tx_src,b._id,b.TransactionID,b.NumeroContrat,b.IdentifiantContrat,
       try_cast(left(b.DateChargement,10) AS date) loaded,try_cast(left(b.DateDechargement,10) AS date) unloaded,
       a.Entreprise,a.NoResolution,a.src,a.Arrondissement,b.TypeTransaction,b.volume,
       CASE WHEN a.src IS NULL THEN 'unresolved'
            WHEN b.IdentifiantContrat IS NULL THEN 'single contract number'
            WHEN b.IdentifiantContrat=a.IdentifiantContrat THEN 'both identifiers' ELSE 'conflicting identifiers' END evidence_
       FROM b LEFT JOIN a ON a.NumeroContrat=b.NumeroContrat
       AND CASE split_part(a.src,'_',2) WHEN '1' THEN '2' WHEN '3' THEN '4' WHEN '6' THEN '5' WHEN '8' THEN '7'
         WHEN '10' THEN '9' WHEN '12' THEN '11' END = split_part(b.src,'_',2);
    CREATE OR REPLACE TABLE snow_reconciled AS
     WITH dict_ AS (SELECT DISTINCT Entreprise,stem_name(regexp_replace(split_part(Entreprise,' / ',1),'[ -]+[0-9]{5,8}$','')) stem FROM snow_recovery),
       accounts AS (SELECT distinct k.Entreprise,n.neq,n.period_id,n.listed,n.screen_end FROM dict_ k JOIN municipal_names n USING(stem))
     SELECT t.Entreprise,t.NumeroContrat,t.NoResolution,t.evidence_,a.neq,a.period_id,a.listed,a.screen_end,count(*) n_rows,
       min(loaded) first_trip,max(loaded) last_trip,count(*) filter(loaded between listed and screen_end) during_,
       count(*) filter(loaded between listed+61 and screen_end) beyond_60
     FROM snow_recovery t JOIN accounts a USING(Entreprise)
     WHERE loaded BETWEEN '2021-12-27' AND '2026-12-26' GROUP BY ALL;
    """,
    )
    assert count(d, "snow_recovery") == count(d, "snow_links")
    for t in ["city_date_exception", "municipal_extended", "snow_reconciled"]:
        export(d, t, LEADS / (t + ".csv"))
    metrics = dict(
        orders=d.execute("select count(*),count(day_),count(amount) from mtl_orders").fetchone(),
        dates=d.execute("select method,count(*) from city_date_exception group by 1").fetchall(),
        linked=d.execute(
            "select origin,count(*),count_if(strict_),count_if(directory_exact),count_if(req_exact) from municipal_extended group by 1"
        ).fetchall(),
        snow=d.execute(
            """select evidence_,count(*),count_if(loaded between '2021-12-27' and '2026-12-26') from snow_recovery group by 1"""
        ).fetchall(),
        snow_candidate=d.execute(
            "select count(*),sum(during_),sum(beyond_60) from snow_reconciled"
        ).fetchone(),
    )
    checkpoint("municipal", metrics)
    d.close()


if __name__ == "__main__":
    main()
