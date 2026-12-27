"""Check for entire supplier rosters copied to new notices, including pre-period originals.
This changes sensitivities, never the source ledger. A contract field is not a signed copy."""

from .common import LIFE, RESULTS, checkpoint, connect, count, export
from .lifecycle import attach


def main():
    d = connect()
    attach(d)
    d.execute("""
    CREATE OR REPLACE TABLE common_rosters AS
    WITH notices AS (
      SELECT ocid, seao, block_key(title) nt, block_key(reference) nr, buyer_id,
             min(award_on) first_award,max(award_on) last_award,
             count(*) n_rows, count(distinct supplier_key) firms,
             count(*) filter(neq is not null) explicit_ids, count(signed_field) with_contract_clock,
             sum(amount) total,
             list(struct_pack(firm:=supplier_key,price:=amount) order by supplier_key, amount) roster
        FROM resolved_contracts
       WHERE active_award AND award_on BETWEEN DATE '2019-12-27' AND DATE '2026-12-26'
       GROUP BY ALL
       HAVING count(distinct supplier_key)>=2 AND count(amount)=count(*) AND min(amount)>0
              AND length(nt)>=8 AND length(nr)>=4),
    clusters AS (
      SELECT *, row_number() over w as pos, count(*) over(partition by nr, nt, roster) notices,
                 first_value(seao) over w first_seao,first_value(first_award) over w earliest,
                 count(distinct buyer_id) over(partition by nr,nt,roster) buyers
      FROM notices WINDOW w AS (PARTITION BY nr,nt,roster ORDER BY first_award,ocid))
    SELECT * EXCLUDE(roster), sha256(to_json(roster)) as roster_hash
    FROM clusters WHERE buyers>1 AND notices>1;
    CREATE OR REPLACE TABLE contract_support AS
    SELECT r.raw_id,r.seao,s.era,r.amount,r.direct_flag,r.change_flag,r.history_flag,
           (s.signed_field is not null) has_contract_date,
           (s.c_status is not null) has_contract_status,
           (s.contract_amount is not null) has_contract_value, r.group_hint, r.broad_hint,
           g.first_seao, g.earliest,g.pos,g.firms,g.roster_hash,
           coalesce(g.pos>1,false) repeated_roster,coalesce(g.pos>1 AND g.earliest<DATE '2021-12-27',false) prewindow_roster,
           (z.raw_id is not null) associated, r.absent_twin,r.amount_is_id,r.high_ratio,r.factor_of_ten,r.equal_key
       FROM reading_checks r JOIN ledger s USING(raw_id)
       LEFT JOIN common_rosters g ON r.ocid=g.ocid
       LEFT JOIN distinct_linked_business z ON r.raw_id=z.raw_id;
    CREATE OR REPLACE TABLE support_lenses AS
    WITH f AS (SELECT unnest(['all','contract_clock','award_only','whole_roster_repeat','earlier_roster_pre_window',
       'without_roster_repeats','extended_group_stress','broad_plus_roster','linked_only','linked_roster_repeat','linked_contract_clock']) AS subset)
    SELECT f.subset,count(*) n_rows,count(distinct x.seao) notices,count(x.amount) priced,sum(x.amount) face_cad,
        countif(x.direct_flag) direct_lines,sum(x.amount) filter(x.direct_flag) direct_cad,
        countif(x.change_flag) change_lines,countif(x.associated) linked_lines
      FROM f JOIN contract_support x ON
      CASE f.subset WHEN 'all' THEN true WHEN 'contract_clock' THEN has_contract_date WHEN 'award_only' THEN NOT has_contract_date
       WHEN 'whole_roster_repeat' THEN repeated_roster WHEN 'earlier_roster_pre_window' THEN prewindow_roster
       WHEN 'without_roster_repeats' THEN NOT repeated_roster
       WHEN 'extended_group_stress' THEN NOT (repeated_roster OR group_hint OR absent_twin OR amount_is_id)
       WHEN 'broad_plus_roster' THEN NOT (repeated_roster OR broad_hint OR equal_key OR high_ratio OR factor_of_ten OR amount_is_id)
       WHEN 'linked_only' THEN associated WHEN 'linked_roster_repeat' THEN associated AND repeated_roster
       WHEN 'linked_contract_clock' THEN associated AND has_contract_date END
      GROUP BY f.subset ORDER BY 1;
    CREATE OR REPLACE TABLE support_by_year AS SELECT year(s.award_on) yr,r.era,count(*) n_rows,
       countif(r.has_contract_date) dated,countif(r.has_contract_status) status_present,countif(r.has_contract_value) priced_at_contract,
       countif(r.repeated_roster) repeated_roster,countif(r.prewindow_roster) prewindow_roster
       FROM contract_support r JOIN ledger s USING(raw_id) GROUP BY ALL ORDER BY 1,2
    """)
    assert count(d, "contract_support") == count(d, "ledger")
    for t in ("support_lenses", "support_by_year"):
        export(d, t, RESULTS / "accounting" / (t + ".csv"))
    for t in ("common_rosters", "contract_support"):
        export(d, t, LIFE / (t + ".parquet"))
    checkpoint(
        "rosters", {k: count(d, k) for k in ("common_rosters", "contract_support", "support_lenses")}
    )
    d.close()


if __name__ == "__main__":
    main()
