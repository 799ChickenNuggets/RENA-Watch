"""Independent accounting lenses. None is a paid or fraud-loss series."""

from .common import LIFE, RESULTS, VERIFIED, checkpoint, connect, count, export
from .lifecycle import attach


def main():
    d = connect()
    attach(d)
    dest = RESULTS / "accounting"
    dest.mkdir(parents=True, exist_ok=True)
    d.execute("""
     CREATE OR REPLACE TABLE reading_checks AS
     WITH base AS (
       SELECT l.raw_id,l.seao,l.ocid,l.cid,l.supplier_key,l.resolved,l.neq,l.award_on,l.amount,l.total_amount,l.contract_amount,l.reference,
          l.buyer_id,l.buyer,l.title,l.lot,l.ending,l.url,l.seen_first,l.seen_last,
          block_key(l.title) nt,block_key(l.reference) nr,
          l.seen_last<p.extract_end AS last_seen_before_latest_package,
          p.status AS latest_process_state,coalesce(m.same_id,false) amount_is_id,coalesce(m.extreme_ratio,false) high_ratio,
          coalesce(m.approx_decimal,false) factor_of_ten,
          EXISTS(SELECT 1 FROM direct_flags a WHERE a.raw_id=l.raw_id) direct_flag,
          EXISTS(SELECT 1 FROM change_flags c WHERE c.raw_id=l.raw_id) change_flag,
          EXISTS(SELECT 1 FROM augmented_intervals s WHERE s.neq=l.resolved) history_flag,
          EXISTS(SELECT 1 FROM augmented_intervals s WHERE s.neq=l.neq) exact_history,
          EXISTS(SELECT 1 FROM reviewed_bid_events b WHERE b.neq=l.resolved AND b.ocid=l.ocid) deadline_flag
        FROM ledger l JOIN processes p USING(ocid) LEFT JOIN money_flags m USING(raw_id)),
     replicas AS (
       SELECT *, count(*) over (partition by ocid, supplier_key, amount, award_on, lot) match_within,
              row_number() over (partition by ocid,supplier_key,amount,award_on,lot order by seen_last desc,seen_first desc,cid,raw_id) r1,
              max(seen_last) over (partition by ocid,supplier_key,amount,award_on,lot) latest_twin,
              count(distinct ocid) over(partition by nr,supplier_key,amount) different_processes,
              count(distinct buyer_id) over(partition by nr,supplier_key,amount) different_buyers,
              count(distinct ocid) over(partition by nr,supplier_key,amount,nt) same_title_processes
         FROM base),
     ranked AS (
       SELECT *,row_number() over(partition by nr,supplier_key,amount order by award_on,ocid,r1,raw_id) pooled_rank,
             row_number() over(partition by nr,supplier_key,amount,nt order by award_on,ocid,r1,raw_id) labelled_rank
         FROM replicas)
       SELECT *,
         (amount>0 AND match_within>1 AND r1>1 AND latest_twin>seen_last) IS TRUE AS absent_twin,
         (amount>0 AND match_within>1 AND r1>1) IS TRUE AS equal_key,
         (amount>0 AND length(nr)>=4 AND length(nt)>=8 AND different_buyers>1 AND same_title_processes>1 AND labelled_rank>1) IS TRUE AS group_hint,
         (amount>0 AND length(nr)>=4 AND different_processes>1 AND pooled_rank>1) IS TRUE AS broad_hint
        FROM ranked;
     CREATE OR REPLACE TABLE financial_lenses AS
       WITH series AS (SELECT unnest([
         '01_award_key','02_drop_amount_is_id','03_drop_earlier_identical_twins','04_collapse_matching_title_buyer_groups',
         '05_collapse_equal_notice_lines_and_references','06_combined_stress','07_latest_process_only',
         '08_reported_identifier','09_ever_screened_explicit','10_ever_screened_supported',
         '11_direct','12_direct_or_bid_win','13_change','14_union_direct_and_change','15_known_below_1000']) measure)
       SELECT s.measure,count(*) lines,count(distinct x.seao) notices,count(distinct x.supplier_key) supplier_keys,
              count(amount) priced, sum(amount) cad,countif(direct_flag) direct_lines,
              sum(amount) filter(direct_flag) direct_cad,countif(change_flag) change_lines
        FROM reading_checks x CROSS JOIN series s
        WHERE CASE s.measure
          WHEN '01_award_key' THEN TRUE
          WHEN '02_drop_amount_is_id' THEN NOT amount_is_id
          WHEN '03_drop_earlier_identical_twins' THEN NOT absent_twin
          WHEN '04_collapse_matching_title_buyer_groups' THEN NOT group_hint
          WHEN '05_collapse_equal_notice_lines_and_references' THEN NOT (equal_key OR broad_hint)
          WHEN '06_combined_stress' THEN NOT (equal_key OR broad_hint OR high_ratio OR amount_is_id OR factor_of_ten)
          WHEN '07_latest_process_only' THEN NOT last_seen_before_latest_package
          WHEN '08_reported_identifier' THEN neq IS NOT NULL
          WHEN '09_ever_screened_explicit' THEN exact_history
          WHEN '10_ever_screened_supported' THEN history_flag
          WHEN '11_direct' THEN direct_flag
          WHEN '12_direct_or_bid_win' THEN direct_flag OR deadline_flag
          WHEN '13_change' THEN change_flag
          WHEN '14_union_direct_and_change' THEN direct_flag OR change_flag
          WHEN '15_known_below_1000' THEN amount <1000 END
         GROUP BY 1 ORDER BY 1;
     CREATE OR REPLACE TABLE group_repeats AS
       SELECT nr,supplier_key,amount,min(reference) reference,first(title order by raw_id) title,count(*) n,
         count(distinct ocid) processes,count(distinct buyer_id) buyers,min(award_on) first_award,max(award_on) last_award,
         countif(group_hint) strict_repeats,countif(broad_hint) broad_repeats,sum(amount) filter(broad_hint) illustrative_difference
        FROM reading_checks WHERE length(nr)>=4 AND amount>0 AND different_processes>1 GROUP BY 1,2,3;
     CREATE OR REPLACE TABLE finance_year AS
       SELECT year(award_on) yr,count(*) n,count(amount) priced,sum(amount) nominal,
           sum(amount) filter(NOT (absent_twin OR group_hint OR amount_is_id)) targeted_stress,
           sum(amount) filter(NOT (equal_key OR broad_hint OR high_ratio OR amount_is_id OR factor_of_ten)) broad_stress,
           countif(group_hint) group_repeat,countif(equal_key) within_notice_repeat,countif(amount_is_id) amount_is_id
       FROM reading_checks GROUP BY 1 ORDER BY 1;
     CREATE OR REPLACE TABLE activity_repeats AS
       WITH acts AS (
         SELECT e.*,CASE WHEN amount>0 AND length(block_key(reference))>=4 AND id_ IS NOT NULL THEN
          row_number() over(partition by id_,amount,block_key(reference) order by award_on,raw_id) ELSE 1 END rep
          FROM event_history e)
       SELECT id_,award_on,raw_id,reference,seao,amount,rep FROM acts;
     CREATE OR REPLACE TABLE linked_stress AS
       SELECT l.edge_id,l.actor,l.nearest,l.id_,l.h,l.left_day,l.right_day,l.n_lines,l.known_cad,
         count(a.raw_id) counted, countif(rep=1) stress_lines,sum(amount) filter(rep=1) stress_amount,
         count(distinct a.reference) distinct_refs
        FROM linked_events l LEFT JOIN activity_repeats a ON a.id_=l.id_ AND a.award_on BETWEEN l.left_day AND l.right_day
        WHERE l.left_day>=DATE '2019-12-27' GROUP BY ALL;
     CREATE OR REPLACE TABLE matched_stress AS
       SELECT w.style,w.anchor,w.control,w.actor,w.label,w.day,w.contracts,
          count(a.raw_id) counted,countif(rep=1) stress_lines,sum(amount) filter(rep=1) stress_amount
        FROM event_windows w LEFT JOIN activity_repeats a
           ON a.id_=CASE WHEN w.actor='a' THEN w.anchor ELSE w.control END
            AND a.award_on BETWEEN w.day+w.lo::int AND w.day+w.hi::int
        WHERE w.style='matched' AND w.label IN ('near','far','post365') AND w.eligible_days>=425
        GROUP BY ALL;
    """)
    assert d.sql("from matched_stress where counted<>contracts").fetchall() == []
    assert d.sql("from linked_stress where counted<>n_lines").fetchall() == []
    for name in [
        "reading_checks",
        "activity_repeats",
        "group_repeats",
        "financial_lenses",
        "finance_year",
        "linked_stress",
        "matched_stress",
    ]:
        suffix = ".parquet" if name in ("reading_checks", "activity_repeats") else ".csv"
        folder = (
            dest
            if name in ("financial_lenses", "finance_year")
            else LIFE
            if name in ("reading_checks", "group_repeats")
            else VERIFIED / "quantitative"
        )
        export(d, name, folder / (name + suffix))
    checkpoint(
        "accounting",
        {
            x: count(d, x)
            for x in (
                "reading_checks",
                "group_repeats",
                "financial_lenses",
                "linked_stress",
                "matched_stress",
            )
        },
    )
    d.close()


if __name__ == "__main__":
    main()
