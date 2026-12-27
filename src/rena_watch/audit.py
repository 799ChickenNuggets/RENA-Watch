"""Independent rescreen of every JSON vintage, all XML rows and migration orphans."""

from .common import LIFE, checkpoint, connect, count, export
from .lifecycle import attach, stage


def run():
    d = connect()
    attach(d)
    stage(
        d,
        "all vintages",
        """
    CREATE OR REPLACE TEMP TABLE all_vintages AS
    SELECT m.src,m.member,m.feed,m.era,m.lo,m.hi,m.spine,m.version_rank,m.package::timestamptz package,
         a.row_no,a.ocid,a.cid,a.aid,concat_ws('/',m.era,a.ocid,a.cid) raw_id, a.fo, a.name,
         neq_id(a.neq) neq,try_cast(a.award_date as date) award_on,try_cast(a.signed as date) signed_field,
         try_cast(a.end_date as date) ending,try_cast(a.initial as decimal(24,4)) amount,
         try_cast(a.revised as decimal(24,4)) contract_amount,a.a_status,a.c_status,
         r.status tender_status,r.issue,
         coalesce(a.a_status='active' AND coalesce(a.c_status,'') NOT IN ('cancelled','pending')
         AND coalesce(r.status,'') NOT IN ('cancelled','withdrawn','unsuccessful'),false) active_award
      FROM v_awards a JOIN seao_sources m ON a.src=m.src AND coalesce(a.member,'')=m.member
      JOIN v_releases r ON a.src=r.src AND a.ocid=r.ocid AND a.row_no=r.row_no AND a.member IS NOT DISTINCT FROM r.member
      WHERE a.a_status IS NOT NULL OR a.name IS NOT NULL;
    CREATE OR REPLACE TABLE vintage_rollup AS
     SELECT feed,era,count(*) n_obs,count(distinct raw_id) n_keys,count(neq) fields_neq,
          sum(award_on>hi) award_after_label,sum(ending>hi) end_after_label,
          sum(package::date>hi+31) reissued_late FROM all_vintages GROUP BY 1,2;
    CREATE OR REPLACE TABLE vintage_anchors AS
      SELECT a.*,e0.entity FROM all_vintages a JOIN registered_anchors e0 ON e0.neq=a.neq;
    CREATE OR REPLACE TABLE all_overlap_versions AS
      SELECT a.*,e.period_id,e.listed,e.screen_end,l.raw_id IS NOT NULL retained,
        coalesce(l.resolved=e.neq AND l.award_on BETWEEN e.listed AND e.screen_end,false) retained_overlap
      FROM vintage_anchors a JOIN eligible_screen e ON a.entity=e.entity
      LEFT JOIN ledger l ON l.raw_id=a.raw_id
      WHERE (a.award_on BETWEEN e.listed AND e.screen_end OR a.signed_field BETWEEN e.listed AND e.screen_end)
        AND greatest(a.award_on,a.signed_field)>=date '2021-12-27';
    CREATE OR REPLACE TABLE alternate_order AS
      WITH chosen AS (SELECT * FROM all_vintages
       QUALIFY row_number() over(partition by raw_id order by package desc,hi desc,issue desc,src desc,row_no desc,neq nulls last,amount desc,name)=1),
      dedup AS (SELECT c.* FROM chosen c WHERE c.era='renewed' OR NOT EXISTS
         (SELECT 1 FROM chosen k WHERE k.ocid=c.ocid AND k.era='renewed'))
      SELECT * FROM dedup WHERE active_award AND award_on BETWEEN DATE '2021-12-27' AND DATE '2026-12-26';
    CREATE OR REPLACE TABLE ordering_test AS
      SELECT coalesce(a.raw_id,l.raw_id) raw_id,l.neq base_id,a.neq alternate_id,l.award_on base_date,a.award_on alternate_date,
        l.amount base_value,a.amount alternate_value,l.src base_file,a.src alternate_file,
        CASE WHEN l.raw_id IS NULL THEN 'alternate only' WHEN a.raw_id IS NULL THEN 'spine only' ELSE 'both' END presence
        FROM alternate_order a FULL JOIN ledger l USING(raw_id)
        WHERE a.raw_id IS NULL OR l.raw_id IS NULL OR a.neq IS DISTINCT FROM l.neq OR a.award_on IS DISTINCT FROM l.award_on OR a.amount IS DISTINCT FROM l.amount;
    """,
    )
    stage(
        d,
        "format disagreements",
        """
    CREATE OR REPLACE TABLE xml_differences AS
       SELECT x.*,
         CASE WHEN formats='both' THEN 'both'
           WHEN (CASE WHEN formats='XML only' THEN j1.seao ELSE x1.seao END) IS NULL THEN 'notice absent'
           WHEN (CASE WHEN formats='XML only' THEN j2.neq ELSE x2.neq END) IS NULL THEN 'notice exists, different or missing ID'
           WHEN (CASE WHEN formats='XML only' THEN j3.award_on ELSE x3.award_on END) IS NULL THEN 'notice and ID, different date'
           ELSE 'amount or precision' END reason
       FROM xml_validation x
       LEFT JOIN (select distinct seao from ledger) j1 using(seao)
       LEFT JOIN (select distinct seao,neq from ledger) j2 using(seao,neq)
       LEFT JOIN (select distinct seao,neq,award_on from ledger) j3 using(seao,neq,award_on)
       LEFT JOIN (select distinct seao from xml_winners) x1 using(seao)
       LEFT JOIN (select distinct seao,neq from xml_winners) x2 using(seao,neq)
       LEFT JOIN (select distinct seao,neq,award_on from xml_winners) x3 using(seao,neq,award_on);
    CREATE OR REPLACE TABLE xml_overlap_versions AS
      SELECT a.*,p.period_id,p.listed,p.screen_end,exists(
       SELECT 1 FROM ledger l WHERE l.seao=a.seao AND l.resolved=p.neq AND l.award_on BETWEEN p.listed AND p.screen_end) retained
      FROM xml_award_history a JOIN eligible_screen p ON a.neq=p.neq AND a.award_on BETWEEN p.listed AND p.screen_end
      WHERE a.winner='1' AND a.award_on>=DATE '2021-12-27';
    CREATE OR REPLACE TABLE first_reporting AS
      WITH pre AS (
       SELECT DISTINCT l.raw_id,l.seao,l.resolved,l.award_on,l.amount,p.listed,p.screen_end,p.period_id,l.release_day
       FROM ledger l JOIN eligible_screen p ON l.resolved=p.neq AND l.award_on<p.listed), roll AS (
      SELECT a.*,
        (SELECT min(try_cast(x.entered AS DATE)) FROM xml_award_history x WHERE x.seao=a.seao AND x.neq=a.resolved AND x.award_on=a.award_on AND x.winner='1') earliest_entered,
        (SELECT min(v.package) FROM vintage_anchors v WHERE split_part(v.ocid,'-',3)=a.seao AND v.neq=a.resolved AND v.award_on=a.award_on) first_package FROM pre a) SELECT a.*,
        a.release_day BETWEEN a.listed AND a.screen_end release_proxy,
        earliest_entered BETWEEN a.listed AND a.screen_end xml_reported_after,
        first_package::date BETWEEN a.listed AND a.screen_end package_proxy
        FROM roll a;
    """,
    )
    stage(
        d,
        "all bid and change checks",
        """
    CREATE OR REPLACE TABLE all_bid_flags AS
       SELECT DISTINCT b.src,b.member,b.row_no,b.ocid,b.fo,b.neq,b.name,b.evidence,b.lot,b.admissible,b.conform,b.bid_price,
         r.status,r.method,r.reference,r.buyer,try_cast(r.closing AS DATE) deadline,m.feed,m.spine,p.listed,p.screen_end,p.period_id
       FROM v_bids b JOIN eligible_screen p ON neq_id(b.neq)=p.neq
       JOIN v_releases r ON b.src=r.src AND b.ocid=r.ocid AND b.row_no=r.row_no AND b.member IS NOT DISTINCT FROM r.member
       JOIN seao_sources m ON m.src=b.src AND m.member=coalesce(b.member,'')
       WHERE deadline BETWEEN p.listed AND p.screen_end AND deadline>='2021-12-27' AND coalesce(r.method,'')!='direct';
    CREATE OR REPLACE TABLE all_change_flags AS
       SELECT DISTINCT c.src,c.member,c.row_no,c.ocid,c.cid,c.change_id,c.nature,c.amount,c.reason,try_cast(c.change_date AS DATE) changed_on,
         v.neq,v.name,v.award_on,v.feed,v.era,v.raw_id,v.spine,v.hi,v.package,p.period_id,p.listed,p.screen_end,
         EXISTS(SELECT 1 FROM change_scope a JOIN resolved_contracts t USING(raw_id)
             WHERE a.ocid=c.ocid AND t.resolved=v.neq AND a.changed_on=try_cast(c.change_date AS DATE)) retained
       FROM v_changes c JOIN vintage_anchors v ON c.src=v.src AND coalesce(c.member,'')=v.member AND c.row_no=v.row_no AND c.cid=v.cid AND c.ocid=v.ocid
       JOIN eligible_screen p ON p.neq=v.neq AND try_cast(c.change_date AS DATE) BETWEEN p.listed AND p.screen_end
       WHERE try_cast(c.change_date AS DATE)>=date '2021-12-27';
    CREATE OR REPLACE TABLE superseded_changes AS
      WITH c AS (SELECT v.*,s.neq,s.award_on FROM change_versions v JOIN superseded s USING(raw_id)
       WHERE v.changed_on BETWEEN date '2021-12-27' and date '2026-12-26'
       QUALIFY row_number() over(partition by v.raw_id,v.nature,coalesce(v.change_id,concat_ws('|',v.changed_on,v.reason,v.amount)) ORDER BY v.extract_end DESC,v.issue DESC,v.row_no DESC,v.src DESC)=1)
      SELECT c.*,EXISTS(SELECT 1 FROM change_scope a WHERE a.ocid=c.ocid AND a.changed_on=c.changed_on) same_notice_day
        FROM c;
    """,
    )
    stage(
        d,
        "money tests",
        """
    CREATE OR REPLACE TABLE money_flags AS
     SELECT raw_id,seao,reference,award_on,name,neq,buyer,title,amount,contract_amount,ending,amount/nullif(contract_amount,0) ratio,
       amount=try_cast(resolved AS DECIMAL(24,4)) same_id,
       coalesce(ratio>=100 and amount>1000000,false) extreme_ratio,
       coalesce(abs(ratio-10)<0.0001 OR abs(ratio-100)<0.0001 OR abs(ratio-1000)<0.01,false) approx_decimal,
       amt_count,distinct_suppliers
     FROM (SELECT l.*, count(*) OVER(partition by ocid,award_on,amount) amt_count,
       count(distinct supplier_key) OVER(partition by ocid,award_on,amount) distinct_suppliers FROM ledger l) x
     WHERE same_id OR extreme_ratio OR approx_decimal OR (amount IS NOT NULL AND amt_count>1);
    CREATE OR REPLACE TABLE public_accounts_flags AS
      SELECT l.raw_id,l.seao,l.reference,l.neq,l.name,l.buyer,l.title,l.amount,l.contract_amount,l.award_on,l.url,
             m.src as source_file,m._id,m.supplier,m.title as city_title,m.amount as municipal_value,m.day_ as approval_day
      FROM ledger l JOIN mtl_orders m ON m.reference=l.reference AND m.day_=l.award_on
      WHERE l.buyer ILIKE '%montr%al%' AND l.raw_id IN (SELECT raw_id FROM money_flags WHERE same_id OR extreme_ratio);
    """,
    )
    tabs = [
        "vintage_rollup",
        "vintage_anchors",
        "all_overlap_versions",
        "alternate_order",
        "ordering_test",
        "xml_differences",
        "xml_overlap_versions",
        "first_reporting",
        "all_bid_flags",
        "all_change_flags",
        "superseded_changes",
        "money_flags",
        "public_accounts_flags",
    ]
    for t in tabs:
        export(
            d,
            t,
            LIFE
            / (
                t
                + (
                    ".parquet"
                    if t
                    in (
                        "alternate_order",
                        "ordering_test",
                        "vintage_anchors",
                        "superseded_changes",
                        "xml_differences",
                        "money_flags",
                    )
                    else ".csv"
                )
            ),
        )
    checkpoint("audit", {t: count(d, t) for t in tabs})
    d.close()


if __name__ == "__main__":
    run()
