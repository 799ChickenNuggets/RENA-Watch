"""Date diagnostics. First-of-month dates can be real. This routine makes no legal corrections."""

from .common import LIFE, RESULTS, checkpoint, connect, export


def main():
    d = connect()
    d.execute("""
 create or replace table date_diagnostics as
 with indexed as (
  select l.raw_id,l.buyer_id,l.seao,l.era,l.method,l.municipal,l.release_day,l.award_on,l.close_day,
   l.signed_field,l.seen_first,day(l.award_on)=1 as month_first,
   dayofweek(l.award_on) in (0,6) as weekend,
   l.award_on < l.close_day as early_vs_close,l.release_day-l.award_on as difference_from_award,
   count(distinct l.seao) over(partition by buyer_id,release_day,method) as batch_notices,
   count(distinct l.seao) filter (day(award_on)=1) over(partition by buyer_id,release_day,method) as batch_firsts
   from ledger l)
 select *,case when difference_from_award<0 then 'issue before award' when difference_from_award<=30 then '0-30'
    when difference_from_award<=90 then '31-90' when difference_from_award<=365 then '91-365'
    when difference_from_award>365 then 'over 365' else 'unknown' end issue_band from indexed;
 create or replace table day_summary as
 select era,municipal,method,issue_band,count(*) award_lines, sum(month_first) firsts,sum(weekend) weekends,
 count(close_day) dated_closes,count(*) filter(early_vs_close) earlier_than_closing,
 count(*) filter(batch_notices>=5) multiple_issue,count(*) filter(batch_notices>=5 and month_first) b_firsts
 from date_diagnostics group by all order by 1,2,3,4;
 create or replace table terminal_variation as
 select r.raw_id,r.period_id,r.seao,r.listed,r.day_60,count(distinct a.ending) end_versions,
 min(a.ending) earliest_field,max(a.ending) latest_field,count(distinct a.contract_amount) amount_versions,
 min(a.contract_amount) minimum_field,max(a.contract_amount) maximum_field
 from continuation_triage r join award_versions a using(raw_id)
 where r.terminal_field and r.end_in_screen_after60 group by all
 """)
    export(d, "day_summary", RESULTS / "statistics/date_diagnostics.csv")
    export(d, "terminal_variation", LIFE / "terminal_variation.csv")
    export(
        d,
        "select * from date_diagnostics where early_vs_close order by 1",
        LIFE / "dates_before_closing.csv",
    )
    checkpoint(
        "calendar_quality",
        dict(
            award_dates=d.execute(
                "select count(*),sum(month_first),sum(weekend),count(close_day),sum(early_vs_close) from date_diagnostics"
            ).fetchone(),
            terminal=d.execute(
                "select count(*),sum(end_versions>1),sum(amount_versions>1),sum(earliest_field<listed),sum(end_versions>1 or amount_versions>1) from terminal_variation"
            ).fetchone(),
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
