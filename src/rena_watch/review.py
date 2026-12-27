"""Local retrieval and provenance checks. Annotations are private, optional and never trained into the extractor."""

import csv
import json
import math
import re
from collections import Counter

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from .common import RAW, RESULTS, VERIFIED, checkpoint, connect, count, export, init
from .documents import DST, QUESTIONS
from .identity import name_key
from .statistics import save

OUT = VERIFIED / "evidence_review"
AN = RAW / "annotations"
CUES = {
    "declaration": [
        r"fauss\w* (declaration|attestation|ou trompeuse|information)",
        r"(?<!sous )soumission|appel d ?offres",
        r"attestation|declare|declaration",
        r"(falsifi|faussement|mensonger|affirmant a tort)",
    ],
    "nominee": [r"prete[s]? nom", r"dissimul|reel|de fait", r"dirigeant|control|administrat"],
    "succession": [
        r"est (la |une )?continuite",
        r"(inscri\w+ au|effets de).{0,26}rena",
        r"contourn|poursuiv|activites|repris",
    ],
    "subcontract": [
        r"sous (?:contrat|trait)",
        r"apres .{0,30}inscri|malgre .{0,30}inscri|une fois inscri",
        r"rena",
        r"execut|poursuiv",
    ],
    "continuation": [
        r"60 jours|soixante jours",
        r"maintenu|poursuiv|poursui|mis fin|mettre fin",
        r"rena|inadmissib",
        r"toujours en cours|au dela du delai|aucune demande|expiration du delai",
    ],
    "award": [
        r"conclu|adjuge|attribue",
        r"non admissib|inadmissib|rena",
        r"malgre|alors qu|apres .{0,35}inscri",
    ],
    "stay": [
        r"sursis|controle judiciaire",
        r"suspendu|retir|annul",
        r"rena|non admissibles",
        r"cour superieure|tribunal",
    ],
    "exception": [
        r"permission|autorisation",
        r"interet public|exceptionnel|urgence",
        r"poursuivre|conclure",
        r"25 0 [23]|conseil du tresor",
    ],
    "verification": [
        r"verifi",
        r"rena|admissibilite|autorisation de contracter",
        r"a omis|defaut de|sans avoir|aurait du",
    ],
    "renewal": [
        r"option de renouvellement|avenant",
        r"exerc|obligation|autorise",
        r"prolong|duree|renouvellement",
    ],
    "concealment_en": [
        r"contourn|dissimul|conceal",
        r"prete[s]? nom|controle reel|reels dirigeants|de facto|nominee",
        r"continuite|nouvelle entreprise|new company",
    ],
    "post_bid": [
        r"soumission|depos\w* une offre",
        r"apres .{0,26}inscri|malgre .{0,26}inscri|depuis .{0,16}inscri",
        r"rena|inadmissib",
        r"rejet|ecarte",
    ],
}


def tokenize(x):
    drop = set(
        "que les des par pour ses aux une son avec elle les ces cet sur fait sous this from sont est un ont non son des".split()
    )
    return [t for t in name_key(x).split() if (len(t) > 2 or t.isdigit()) and t not in drop]


def order_by_family(vals, labels):
    return list(dict.fromkeys(labels[i]["family"] for i in np.argsort(-vals, kind="stable")))


def rank(d):
    if not (DST / "semantic_scores.parquet").exists():
        return
    rows = pq.read_table(DST / "semantic_scores.parquet").to_pylist()
    pages = {
        (doc, p): s for doc, p, s in d.sql("select doc_id,page,content from document_pages").fetchall()
    }
    for r in rows:
        r["text"] = pages[(r["doc_id"], r["page"])][r["start"] : r["stop"]]
        r["norm"] = name_key(r["text"])
    tokens = [Counter(tokenize(r["text"])) for r in rows]
    n = len(rows)
    lengths = np.array([sum(c.values()) for c in tokens])
    avg = lengths.mean()
    adj = 1.2 * (0.25 + 0.75 * lengths / avg)
    output = []
    tests = []
    diagnostics = []
    gold = (
        json.loads((AN / "retrieval_controls.json").read_text())
        if (AN / "retrieval_controls.json").exists()
        else {}
    )
    assert set(sum(gold.values(), [])) <= set(x["family"] for x in rows)

    # Within each query combine rank at the passage level, then take best representative in each source family.
    def ranks(v):
        # Shared rank for ties. Terms absent get zero credit in rank fusion.
        return 1 + np.searchsorted(np.sort(-v), -v)

    for topic, text in QUESTIONS.items():
        bm = np.zeros(n)
        for t in dict.fromkeys(tokenize(text)):
            z = np.array([c.get(t, 0) for c in tokens])
            df = np.count_nonzero(z)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            bm += 2.2 * idf * z / (z + adj)
        sem = np.array([x[topic] for x in rows])
        rules = [re.compile(p) for p in CUES[topic]]
        hits = np.array([sum(bool(p.search(r["norm"])) for p in rules) for r in rows])
        rrf = 1 / (60 + ranks(sem)) + np.where(bm > 0, 1 / (60 + ranks(bm)), 0)
        cue = hits.astype(float) + rrf
        for model, vals in [("dense", sem), ("bm25", bm), ("rrf", rrf), ("assisted", cue)]:
            methods = order_by_family(vals, rows)
            if topic in gold:
                pos = [methods.index(id_) + 1 for id_ in gold[topic]]
                for k, r in zip(gold[topic], pos):
                    tests.append(dict(topic=topic, model=model, positive=k, rank=r))
                diagnostics.append(
                    dict(
                        topic=topic,
                        model=model,
                        positive_count=len(pos),
                        best=min(pos),
                        found_5=sum(x <= 5 for x in pos),
                        found_10=sum(x <= 10 for x in pos),
                        found_30=sum(x <= 30 for x in pos),
                    )
                )
            seen = set()
            for i in np.argsort(-vals, kind="stable"):
                h = rows[i]
                if h["family"] in seen:
                    continue
                seen.add(h["family"])
                output.append(
                    dict(
                        topic=topic,
                        method=model,
                        rank=len(seen),
                        family=h["family"],
                        doc_id=h["doc_id"],
                        page=h["page"],
                        start=h["start"],
                        stop=h["stop"],
                        score=float(vals[i]),
                        cue_hits=int(hits[i]),
                        excerpt=h["text"],
                    )
                )
                if len(seen) >= 30:
                    break
    pq.write_table(pa.Table.from_pylist(output), DST / "ranked.parquet", compression="zstd")
    d.execute(
        "CREATE OR REPLACE TABLE ranked_passages AS FROM read_parquet(?)", [str(DST / "ranked.parquet")]
    )
    save(tests, OUT / "family_tests.csv")
    save(diagnostics, RESULTS / "retrieval_diagnostics.csv")


def enrich(d):
    inputs = ["declarations.csv", "claims.csv"]
    if not all((AN / f).exists() for f in inputs):
        return
    dd, cc = [list(csv.DictReader((AN / f).open())) for f in inputs]
    ptab = {(r["doc_id"], r["page"] or 0): r for r in pq.read_table(DST / "pages.parquet").to_pylist()}
    links = {
        i: [n, r, u.isoformat()]
        for i, n, r, u in d.sql(
            "select doc_id,entity,legal_name,listed from amp_links where best=1"
        ).fetchall()
    }

    def point(doc, pg, quote):
        x = ptab[(doc, int(pg or 0))]
        if quote not in x["content"]:
            raise ValueError((doc, pg, quote))
        offset = x["content"].index(quote)
        return dict(
            doc_id=doc,
            family=x["family"],
            source_url=x["url"],
            page=pg or "HTML",
            sha256=x["sha256"],
            source_path=x["path"],
            text_method=x["method"],
            start=offset,
            end=offset + len(quote),
            excerpt_original=quote,
            exact_match=True,
        )

    records = []
    statements = []
    for i, r in enumerate(dd, 1):
        doc = "exc-" + r["document"]
        parent = doc.removesuffix("-pdf")
        met = point(doc, r["page"], r["calage"])
        entity, firm, day = links[parent]
        older = ptab[(doc, int(r["page"] or 0))]["source_date_hint"]
        r0 = dict(
            claim_id="D%03d" % i,
            case_or_theme="declarations",
            authority="AMP",
            entity_candidate=entity,
            legal_name_candidate=firm,
            linked_start=day,
            source_date=older,
            publication_date="",
            date_limit="Date de décision. Date de diffusion initiale non établie.",
            event_on=r["date_fait"],
            reference=r["no_appel"],
            role=r["rôle"],
            kind=r["type"],
            claim_or_limit=r["conclusion_limitée"],
            mode="Constat explicite résumé. Rapprochement de société dérivé.",
            confidence="élevée pour le texte seulement",
            **met,
        )
        records.append(r0)
        statements.append(r0)
    for i, r in enumerate(cc, 1):
        met = point(r["doc_id"], r["page"], r["quote"])
        records.append(
            dict(
                claim_id="P%03d" % i,
                case_or_theme=r["tag"],
                source_date=r["source_date"],
                publication_date=r["publication"],
                date_limit="Diffusion identifiée"
                if r["publication"]
                else "Diffusion initiale non établie",
                event_on=r["event_on"],
                kind=r["topic"],
                claim_or_limit=r["claim"] + " " + r["limit"],
                mode="Extrait explicite, portée précisée séparément",
                confidence="élevée pour l’extrait, sous réserve de la portée",
                **met,
            )
        )
    save(records, OUT / "claims.csv")
    save(statements, OUT / "declarations.csv")
    d.execute(
        "create or replace table annotated_claims as from read_csv(?,header=true,all_varchar=true)",
        [str(OUT / "claims.csv")],
    )
    # Information extraction evaluated on the *literal* references in HTML. Do not silently fill missing catalog references.
    d.execute(r"""
     CREATE OR REPLACE TABLE declaration_anchors AS
      WITH f AS (
        SELECT p.doc_id, a.entity,a.legal_name,a.listed,
          unnest(regexp_extract_all(p.content,'20[12][0-9]-[0-9]{4}-[0-9]{2}')) reftext
         FROM document_pages p JOIN amp_links a ON p.doc_id=a.doc_id AND a.best=1 WHERE p.doc_id LIKE 'exc-___')
      SELECT f.*,p.ocid,p.reference,p.close_day,
        EXISTS(SELECT 1 FROM bid_scope b WHERE b.ocid=p.ocid AND b.neq=f.entity AND b.evidence='bid') as bid_in_scope,
        EXISTS(SELECT 1 FROM ledger l WHERE l.ocid=p.ocid AND l.resolved=f.entity) as award_in_scope
      FROM f LEFT JOIN processes p ON starts_with(p.reference,f.reftext);
     CREATE OR REPLACE TABLE named_mentions AS
      WITH phrases AS (
         SELECT doc_id,page,family,unnest(regexp_extract_all(content,
          '(?i)\b(?:[0-9]{4}[- ‑][0-9]{4}\s+(?:qu[eé]bec|qc)|[0-9]{7,8}\s+canada)(?:\s+inc[.]?)?\b')) mention
           FROM document_pages),
       dd AS (SELECT *,regexp_extract(regexp_replace(mention,'[ ‑-]','','g'),'^[0-9]+') dig FROM phrases),
       n AS (SELECT DISTINCT neq, regexp_extract(nm,'^[0-9]+') dig,nm,valid_from,valid_until FROM req_names
        WHERE regexp_matches(nm,'^[0-9]{7,8} (canada|quebec)'))
       SELECT DISTINCT dd.doc_id,dd.page,dd.family,dd.mention,dd.dig,n.neq,n.nm,n.valid_from,n.valid_until
        FROM dd LEFT JOIN n ON dd.dig=n.dig AND contains(n.nm,if(contains(lower(dd.mention),'canada'),'canada','quebec'));
    """)
    export(d, "select * from declaration_anchors order by 1,2", OUT / "declaration_anchors.csv")
    export(d, "named_mentions", OUT / "name_mentions.parquet")


def main():
    init()
    d = connect()
    OUT.mkdir(parents=True, exist_ok=True)
    rank(d)
    enrich(d)
    existing = {r[0] for r in d.sql("show tables").fetchall()}
    checkpoint(
        "review",
        {
            x: count(d, x)
            for x in ["ranked_passages", "annotated_claims", "declaration_anchors", "named_mentions"]
            if x in existing
        },
    )
    d.close()


if __name__ == "__main__":
    main()
