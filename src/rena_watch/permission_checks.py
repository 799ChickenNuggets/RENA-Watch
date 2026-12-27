"""Independent register cross-checks. A suspension of authorization is not a RENA listing."""

import json
import re
from datetime import date
from pathlib import Path

import pyarrow as pa
import pymupdf as pdf

from .common import HISTORY, LEADS, RAW, checkpoint, connect, count, export, filehash, init


def pdf_input(name):
    f = RAW / "amp" / name
    return pdf.open(f), json.loads(Path(str(f) + ".receipt").read_text())["url"], filehash(f)


def read_rea():
    doc, url, sha = pdf_input("rea-supplement.pdf")
    stamp_ = doc[0].get_text()
    if "23 décembre 2026" not in stamp_:
        raise ValueError("revalidate changed edition")
    found = []
    for page in doc:
        words = page.get_text("words")
        for word in words:
            if word[4] != "Suspendue":
                continue
            y = word[1]
            matches = [
                w[4]
                for w in words
                if 680 < w[0] < 730 and abs(w[1] - y) < 1.5 and re.fullmatch(r"20\d\d-\d\d-\d\d", w[4])
            ]
            neqs = [
                w[4]
                for w in words
                if 420 < w[0] < 470 and abs(w[1] - y) < 1.5 and re.fullmatch(r"\d{10}", w[4])
            ]
            if len(matches) != 1 or len(neqs) > 1:
                raise ValueError((page.number, y, len(matches), len(neqs)))
            found.append(
                dict(
                    doc_id="amp/rea-supplement.pdf",
                    sha256=sha,
                    source_url=url,
                    page=page.number + 1,
                    y_pt=round(y, 1),
                    neq=neqs[0] if neqs else None,
                    suspension=date.fromisoformat(matches[0]),
                    as_at=date(2026, 12, 23),
                    excerpt="Suspendue " + matches[0],
                    confidence="column and baseline match",
                    claim_mode="explicit",
                )
            )
    doc.close()
    if len(found) != 990 or sum(bool(x["neq"]) for x in found) != 961:
        raise ValueError("check edition and geometry")
    return found


def read_sap():
    doc, url, sha = pdf_input("sap.pdf")
    if "2026-12-18" not in doc[0].get_text():
        raise ValueError("revalidate changed edition")
    hits = [[], [], []]
    for p in doc:
        tx = " ".join(p.get_text().split()).replace(
            "Date du manquement : 14 septembre 2023", "Date du manquement : 2023-09-14"
        )
        for bucket, pattern in zip(
            hits,
            [
                r"NEQ\s*:\s*(\d{10})",
                r"Date du manquement\s*:\s*(\d{4}-\d\d-\d\d)",
                r"Article (\d+ \(\d+\))",
            ],
        ):
            bucket.extend((p.number + 1, m[1]) for m in re.finditer(pattern, tx))
    if [len(k) for k in hits] != [53, 53, 53]:
        raise ValueError("revisit extraction")
    out = []
    for i, (ident, dt, prov) in enumerate(zip(*hits), 1):
        pp = sorted(set([ident[0], dt[0], prov[0]]))
        if len(pp) > 1 and pp != [17, 18]:
            raise ValueError("unexpected page crossing")
        out.append(
            dict(
                doc_id="amp/sap.pdf",
                sha256=sha,
                source_url=url,
                page_span="–".join(map(str, pp)),
                seq=i,
                neq=ident[1],
                day_=date.fromisoformat(dt[1]),
                article=prov[1],
                as_at=date(2026, 12, 18),
                excerpt="Article " + prov[1],
                confidence="ordered columns, pp. 17–18 bridged",
                claim_mode="explicit, review status separate",
            )
        )
    doc.close()
    return out


def main():
    init()
    d = connect()
    for tab, func in [("rea_suspensions", read_rea), ("amp_sanctions", read_sap)]:
        d.register("incoming", pa.Table.from_pylist(func()))
        d.execute("create or replace table " + tab + " as from incoming")
        d.unregister("incoming")
        export(d, tab, HISTORY / (tab + ".csv"))
    d.execute("""
      CREATE OR REPLACE TABLE authorization_triage AS
      SELECT r.neq,r.suspension,r.page,r.as_at,a.raw_id,a.seao,a.reference,a.name,a.buyer,a.award_on,a.pub_start,a.close_day,
        a.amount,a.total_amount,a.category,a.municipal,a.method_id,a.url,r.source_url,
        EXISTS(SELECT 1 FROM augmented_intervals p WHERE p.neq=r.neq AND a.award_on BETWEEN p.listed AND p.screen_end) separate_rena_screen,
        CASE WHEN a.category='services' THEN greatest(a.amount,a.total_amount)>=1000000
             WHEN a.category='works' THEN greatest(a.amount,a.total_amount)>=5000000 END general_threshold_hint,
        'screen only, reconstruct threshold, original authorization, bids, interim relief and parties' AS caution
        FROM rea_suspensions r JOIN ledger a ON r.neq=a.resolved AND a.award_on BETWEEN r.suspension AND r.as_at;
      CREATE OR REPLACE TABLE authorization_bid_triage AS
      SELECT b.neq,b.name,r.page,r.suspension,r.as_at,b.ocid,split_part(b.ocid,'-',3) seao,b.pub_start,b.close_day,b.bid_amount,
         b.reference,b.buyer,b.title,p.category,p.municipal,b.admissible,b.conform,b.status,
         b.src,b.row_no,b.url,r.source_url,b.pub_start>r.suspension AS opened_later,
         CASE WHEN p.category='services' THEN b.bid_amount>=1000000
              WHEN p.category='works' THEN b.bid_amount>=5000000 END general_threshold_hint,
         EXISTS(SELECT 1 FROM ledger l WHERE l.ocid=b.ocid AND l.resolved=b.neq) AS awarded,
         EXISTS(SELECT 1 FROM augmented_intervals s WHERE s.neq=b.neq AND b.close_day BETWEEN s.listed AND s.screen_end) AS separate_rena_screen,
         'reported bid price only. Test gross/net, tender categories and estimate, options, time at submission and authorizations' caution
        FROM bid_scope b JOIN rea_suspensions r ON b.neq=r.neq AND b.close_day BETWEEN r.suspension AND r.as_at
          JOIN processes p ON p.ocid=b.ocid WHERE b.evidence='bid';
      CREATE OR REPLACE TABLE sanction_triage AS
      SELECT s.*,p.period_id,p.listed,p.screen_end,
        s.day_ BETWEEN p.listed AND p.screen_end AS overlap_screen,
        (SELECT count(*) FROM ledger x WHERE s.neq=x.resolved AND x.award_on=s.day_) AS same_day_awards,
        (SELECT count(*) FROM bid_scope x WHERE s.neq=x.neq AND x.close_day=s.day_ AND x.evidence='bid') AS same_day_closings
        FROM amp_sanctions s LEFT JOIN augmented_intervals p USING(neq);
    """)
    tabs = ["authorization_triage", "sanction_triage", "authorization_bid_triage"]
    for t in tabs:
        export(d, t, LEADS / (t + ".csv"))
    checkpoint("permissions", {t: count(d, t) for t in ["amp_sanctions", "rea_suspensions"] + tabs})
    d.close()


if __name__ == "__main__":
    main()
