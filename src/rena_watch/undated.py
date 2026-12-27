"""Recover invitations with a price and no closing date. Keep award proxies out of the dated bid count."""

from .common import LEADS, RESULTS, checkpoint, connect, export
from .lifecycle import attach, stage


def main():
    d = connect()
    attach(d)
    stage(
        d,
        "undated invitations",
        """
    create or replace table missing_clock_context as
    with selection as (
      select b.*,p.listed,p.period_id,p.screen_end from bids b join historical_intervals p on b.neq=p.neq
      where b.close_day is null and b.evidence='bid'),
    companion as (
      select c.ocid,count(distinct c.close_day) other_closings,min(c.close_day) other_deadline,
        count(distinct c.award_on) other_awards,min(c.award_on) earliest_award,max(c.award_on) last_award,
        bool_or(c.active_award) any_active
      from resolved_contracts c group by 1)
    select s.ocid,s.neq,s.reference,s.buyer,s.title,s.name,s.method,s.status,s.bid_amount,s.listed,s.period_id,
      s.screen_end,s.admissible,s.conform,s.pub_start,s.extract_end,s.url,s.src,s.row_no,c.* exclude(ocid),
      coalesce(s.pub_start between greatest(s.listed,date '2021-12-27') and s.screen_end,false) published_in,
      exists(select 1 from resolved_contracts a where a.ocid=s.ocid and
       a.award_on between greatest(s.listed,date '2021-12-27') and s.screen_end) award_in,
      exists(select 1 from resolved_contracts a where a.ocid=s.ocid and a.active_award and a.neq=s.neq and
       a.award_on between greatest(s.listed,date '2021-12-27') and s.screen_end) own_award_in,
      exists(select 1 from reviewed_bid_events r where s.ocid=r.ocid and s.neq=r.neq) dated_elsewhere
    from selection s left join companion c using(ocid);
    create or replace table missing_clock_crosscheck as
    with undated as (
      select b.src,b.member,b.row_no,b.ocid,neq_id(b.neq) as id_,b.name,b.bid_price,
             r.reference,r.buyer,r.method,r.url,p.period_id,p.listed,p.screen_end
      from v_bids b join historical_intervals p on neq_id(b.neq)=p.neq
      join v_releases r on r.src=b.src and r.member is not distinct from b.member and r.ocid=b.ocid and r.row_no=b.row_no
      where b.evidence='bid' and coalesce(r.method,'')!='direct' and try_cast(r.closing as date) is null)
    select 'json' format_, b.src,b.member,b.row_no,split_part(b.ocid,'-',3) seao,b.id_ as neq,b.name,
           try_cast(b.bid_price as decimal(24,6)) as bid_price,b.reference,b.buyer,b.method,b.url,b.period_id,
           b.listed,b.screen_end,try_cast(a.award_date as date) as award_on,
           neq_id(a.neq)=b.id_ as same_supplier,a.a_status as award_status
    from undated b join v_awards a on a.src=b.src and a.member is not distinct from b.member and a.row_no=b.row_no and a.ocid=b.ocid
        and try_cast(a.award_date as date) between greatest(b.listed,date '2021-12-27') and b.screen_end
    union all
    select 'xml',x.src,x.member,x.row_no,x.seao,x.neq,x.name,try_cast(x.price as decimal(24,6)),x.reference,x.buyer,x.method,x.url,
        p.period_id,p.listed,p.screen_end,x.award_on,x.winner='1',null
    from xml_award_history x join historical_intervals p on x.neq=p.neq
    where x.close_day is null and x.award_on between greatest(p.listed,date '2021-12-27') and p.screen_end
      and try_cast(x.price as decimal(24,6))>0;
    create or replace table unresolved_award_clocks as
    select c.seao,c.reference,c.buyer,c.neq,c.resolved,c.name,c.amount,c.signed_field,c.pub_start,c.close_day,c.active_award,
       c.src,c.row_no,c.url,e.listed,e.screen_end
    from resolved_contracts c join historical_intervals e on c.resolved=e.neq where c.award_on is null;
    create or replace table missing_clock_summary as
    select (select count(*) from bids where close_day is null and evidence='bid') no_closing,
       (select count(*) from restored_clocks) eligible_clock_rows,
       (select count(*) from restored_clocks where repeated_party) confirmed_clock_rows,
       (select count(*) from reviewed_bid_events) retained_closings,
       count(*) filter(published_in) issue_or_start,
       count(*) filter(published_in and last_award<listed) prior_awards,
       count(*) filter(award_in) any_award,
       count(*) filter(award_in and own_award_in) own_award,
       count(*) filter(award_in and not own_award_in and not dated_elsewhere) other_party
    from missing_clock_context;
    """,
    )
    export(
        d,
        "select * from missing_clock_context where published_in or award_in or dated_elsewhere order by ocid,neq,listed",
        LEADS / "missing_clock_context.csv",
    )
    export(
        d,
        "select * from missing_clock_crosscheck order by seao,neq,award_on,src,member,row_no",
        LEADS / "missing_clock_crosscheck.csv",
    )
    export(d, "unresolved_award_clocks", LEADS / "unresolved_award_clocks.csv")
    export(d, "missing_clock_summary", RESULTS / "diagnostics/missing_clock_summary.csv")
    checkpoint(
        "undated_bids",
        dict(
            summary=d.execute("select * from missing_clock_summary").fetchone(),
            versions=d.execute(
                "select format_,count(*),count(distinct(seao,neq)) from missing_clock_crosscheck group by 1 order by 1"
            ).fetchall(),
        ),
    )
    d.close()


if __name__ == "__main__":
    main()
