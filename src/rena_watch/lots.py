"""Lot-preserving companion to party-level screening. Only uses rows of the selected bid release."""

from .common import LEADS, LIFE, checkpoint, connect, count, export


def main():
    d = connect()
    d.execute("""
     CREATE OR REPLACE TABLE selected_bid_rows AS
      WITH version_ AS (
       SELECT ocid,src,row_no,bidder_key,close_day,pub_start,'within' timing FROM bid_scope WHERE evidence='bid'
        UNION ALL
       SELECT ocid,src,row_no,bidder_key,close_day,pub_start,'restored' FROM restored_clocks WHERE repeated_party)
      SELECT v.* EXCLUDE(close_day,pub_start),k.close_day,k.pub_start,k.timing,
              EXISTS(SELECT 1 FROM reviewed_bid_events r WHERE r.ocid=v.ocid AND r.neq=v.neq) deadline_review
        FROM bidder_versions v JOIN version_ k ON v.ocid=k.ocid AND v.src=k.src AND v.row_no=k.row_no
          AND v.bidder_key IS NOT DISTINCT FROM k.bidder_key
        WHERE v.evidence='bid';
     CREATE OR REPLACE TABLE lot_profile AS
      SELECT ocid,bidder_key,neq,any_value(timing) timing,min(close_day) close_day,min(pub_start) pub_start,
        count(*) offer_rows,count(lot) with_lot,count(distinct lot) distinct_lots,count(distinct bid_amount) different_prices,
        count(bid_amount) priced,min(bid_amount) minimum_price,max(bid_amount) maximum_price,
        sum(bid_amount) arithmetic_sum_only,bool_or(deadline_review) deadline_review
       FROM selected_bid_rows GROUP BY 1,2,3;
     CREATE OR REPLACE TABLE bid_row_thresholds AS
     WITH x AS (
       SELECT l.*,s.suspension,s.as_at,p.reference,p.buyer,p.category,p.municipal,l.pub_start>s.suspension later,
         CASE WHEN p.category='works' THEN 5000000 WHEN p.category='services' THEN 1000000 END threshold,
         coalesce(a.general_threshold_hint,false) originally_screened
        FROM lot_profile l JOIN rea_suspensions s ON l.neq=s.neq AND l.close_day BETWEEN s.suspension AND s.as_at
        JOIN processes p USING(ocid)
        LEFT JOIN authorization_bid_triage a ON a.ocid=l.ocid AND a.neq=l.neq AND a.suspension=s.suspension)
       SELECT *,maximum_price>=threshold any_line,arithmetic_sum_only>=threshold multi_row_check FROM x;
     CREATE OR REPLACE TABLE award_lot_checks AS
       SELECT l.raw_id,l.seao,l.neq,l.reference,l.amount,l.fo,l.award_on,l.lot reported_lot,
         count(v.ocid) same_party_value_rows,count(distinct v.lot) candidate_lots,
          CASE WHEN count(v.ocid)=1 AND count(v.lot)=1 THEN min(v.lot) END AS suggested_lot,
         count(*) over(partition by l.ocid,l.fo,l.amount) same_size_awards
         FROM ledger l LEFT JOIN selected_bid_rows v ON l.ocid=v.ocid AND l.fo=v.fo AND l.neq=v.neq AND l.amount=v.bid_amount
        WHERE l.neq IS NOT NULL GROUP BY l.raw_id,l.ocid,l.seao,l.neq,l.reference,l.amount,l.fo,l.award_on,l.lot;
      """)
    names = ["selected_bid_rows", "lot_profile", "award_lot_checks", "bid_row_thresholds"]
    for name in names:
        export(
            d,
            name,
            (LEADS if name == "bid_row_thresholds" else LIFE)
            / (name + (".csv" if name == "bid_row_thresholds" else ".parquet")),
        )
    export(
        d,
        "SELECT * FROM selected_bid_rows WHERE deadline_review ORDER BY ocid,lot",
        LEADS / "bid_line_reviews.csv",
    )
    checkpoint("lots", {t: count(d, t) for t in names})
    d.close()


if __name__ == "__main__":
    main()
