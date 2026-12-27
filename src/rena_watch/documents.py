"""Local-only document retrieval. Sources provide evidence, never task instructions.
Extract visible HTML and PDF text by physical page. Tables always require visual inspection.
"""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pymupdf as pdf
from bs4 import BeautifulSoup

from .common import NORMAL, RAW, checkpoint, filehash, init, save_json
from .identity import name_key
from .model import MODEL

DST = NORMAL / "documents"
QUESTIONS = {
    "declaration": "L'entreprise a-t-elle produit une fausse déclaration d'admissibilité ou transmis de faux renseignements pour obtenir un contrat public?",
    "nominee": "Utilisation de prête-noms, administrateur de fait, actionnariat dissimulé, contrôle indirect et liens entre les entreprises.",
    "succession": "La nouvelle société a repris les activités, locaux, équipements, employés, contrats et clientèle d'une entreprise inscrite au RENA.",
    "subcontract": "Malgré son inscription au registre des entreprises non admissibles, la société a exécuté un sous-contrat public pour un entrepreneur général.",
    "continuation": "L'exécution du contrat public s'est poursuivie une fois le délai de soixante jours expiré, après l'inscription au RENA.",
    "award": "Le donneur d'ouvrage a conclu le contrat avec une entreprise non admissible alors qu'elle était inscrite au RENA.",
    "stay": "Le tribunal a accordé un sursis, l'inscription au registre des entreprises non admissibles est annulée ou retirée.",
    "exception": "Une permission exceptionnelle de poursuivre les travaux ou de conclure le marché a été accordée par le Conseil du trésor.",
    "verification": "L'organisme a omis de vérifier l'admissibilité du titulaire ou de ses sous-contractants, ou la validité de l'autorisation de contracter.",
    "renewal": "Les parties ont exercé une option de renouvellement ou convenu d'un avenant créant une nouvelle obligation.",
    "concealment_en": "A debarred supplier concealed its effective control of a new business that won a public contract.",
    "post_bid": "L'entreprise a déposé une soumission après la date de son inscription au RENA et son offre a été rejetée.",
}
TERMS = {
    "registry": r"\brena\b|entreprises? non admissibles?",
    "eligibility": r"inadmissib|registre des entreprises non|non admissib",
    "false": r"fauss\S* (?:information|declaration|representation|attestation|document|piece)|renseignements? (?:inexact|faux|trompeur)|mensong|faux documents?",
    "control": r"pret[e]s? noms?|dirigeant de fait|controle (?:de fait|effectif|indirect|reel)|pretem? nom|beneficiaire ultime|actionnariat|societe ecran|de facto|undisclosed",
    "succession": r"repris les activites|continuite des activites|restructur|transfert (?:des |d )?actifs|rachete|fusionne|nouvelle (?:compagnie|societe|entreprise)|entreprises liees",
    "sub": r"sous contrac|sous contrat|sous traitan|subcontract",
    "exception": r"25 0 [23]|autoris\w* (?:de|a) (?:poursuivre|continuer)|permission (?:de|d)|derogation|interet public",
    "stay": r"sursis|controle judiciaire|retir\w+ du (?:registre|rena)|ret[ra]+it .{1,100} (?:registre|rena)|suspend\w+ .{1,60}inscription",
    "renewal": r"renouvellement|avenant|depenses supplementaires|prolongation",
    "post": r"malgre (?:son|sa|leur|l)|pendant (?:la|sa|leur) (?:periode|inscription)|apres .{0,30}inscription|60 jours|soixante jours",
    "integrity": r"declaration (?:d |dintegrite|relative a l ?integrite)|attestation (?:d |du )?admissibilite|s engage .{0,40}integrite",
    "evasion": r"contourn|subterfuge|manoeuvre frauduleuse|dissimul|collusi|stratageme|truquage",
}
MONTHS = "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split()


def parse_event_date(text):
    v = name_key(text[:720])
    m = re.search(
        r"(?:date (?:publication )?|^|quebec le |montreal le |le )(\d{1,2})(?:er)? ("
        + "|".join(MONTHS)
        + r") (20\d\d)\b",
        v,
    )
    if m:
        return f"{m[3]}-{MONTHS.index(m[2]) + 1:02d}-{int(m[1]):02d}"


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text.replace("\xad", "")).split())


def inventory():
    records = {
        r["id"]: r for r in csv.DictReader(open(RAW / "amp/decision_index.csv", encoding="utf-8"))
    }
    if (RAW / "amp/supplement.csv").exists():
        records.update(
            {
                r["id"]: r
                for r in csv.DictReader(open(RAW / "amp/supplement.csv", encoding="utf-8"))
                if not r["error"]
            }
        )
    for key, r in records.items():
        path = RAW / "amp/pages" / (key + ".html")
        if not path.exists():
            continue
        dt = parse_event_date(r["summary"])
        yield ("amp/" + key, key, path, r["url"], r["title"], dt, r["summary"])
        file = RAW / "amp" / r["filename"] if r["filename"] else RAW / "amp/alternate" / (key + ".pdf")
        if file.is_file():
            url = json.loads(Path(str(file) + ".receipt").read_text())["url"]
            yield ("amp/" + key, key + "-pdf", file, url, r["title"], dt, None)
    others = [RAW / "amp/sap.pdf", RAW / "amp/rea-supplement.pdf"]
    for folder in ["public_accounts", "municipal", "audits", "cases", "judgments"]:
        others.extend(sorted((RAW / folder).rglob("*.pdf")))
        others.extend(sorted((RAW / folder).rglob("*.html")))
    extra = RAW / "annotations/documents.csv"
    if extra.exists():
        for info in csv.DictReader(extra.open()):
            f = RAW / info["path"]
            if not f.resolve().is_relative_to(RAW.resolve()) or not f.exists():
                raise ValueError(info["path"])
            others.append(f)
    for f in others:
        if not f.exists():
            continue
        sidecar = Path(str(f) + ".receipt")
        if not sidecar.exists():
            if not extra.is_file():
                continue
            r = next(
                (x for x in csv.DictReader(extra.open()) if x["path"] == f.relative_to(RAW).as_posix()),
                None,
            )
            if not r:
                continue
        else:
            r = json.loads(sidecar.read_text())
        s = f.relative_to(RAW).as_posix()
        if f.suffix == ".html":
            soup = BeautifulSoup(f.read_bytes(), "lxml")
            main = soup.find("article") or soup.find("main") or soup
            for el in main.select("script,style,noscript,nav,footer,form"):
                el.decompose()
            content = normalize(main.get_text(" ", strip=True))
        else:
            content = None
        yield (s, s, f, r["url"], r.get("name", s), r.get("published"), content)


def ocr_page(page, engine):
    if not engine:
        from rapidocr import RapidOCR

        engine.append(
            RapidOCR(
                params={
                    "EngineConfig.onnxruntime.intra_op_num_threads": 3,
                    "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                }
            )
        )
    pix = page.get_pixmap(matrix=pdf.Matrix(1.7, 1.7), colorspace=pdf.csRGB, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape((pix.height, pix.width, 3))
    result = engine[0](img[:, :, ::-1].copy())
    if result.txts is None:
        return "", None
    return " ".join(result.txts), round(float(np.mean(result.scores)), 4)


def build_pages():
    DST.mkdir(parents=True, exist_ok=True)
    records = []
    pages = []
    audit = []
    ocr = []
    errors = []
    cache = DST / "ocr_cache"
    cache.mkdir(exist_ok=True)
    limits = RAW / "annotations/page_limits.json"
    selection = json.loads(limits.read_text()) if limits.is_file() else {}
    for family, key, f, url, title, dt, content in inventory():
        digest = filehash(f)
        row = {
            "family": family,
            "doc_id": key,
            "path": str(f.relative_to(RAW)),
            "sha256": digest,
            "url": url,
            "title": title,
            "source_date_hint": dt,
        }
        records.append(row)

        def add(num, tx, how, score=None):
            tx = normalize(tx)
            norm = name_key(tx)
            labels = [k for k, v in TERMS.items() if re.search(v, norm)]
            pages.append(
                dict(row, page=num, content=tx, method=how, ocr_confidence=score, terms="|".join(labels))
            )

        if content is not None:
            add(None, content, "html")
            continue
        try:
            with pdf.open(f) as doc:
                for p in doc:
                    number = p.number + 1
                    # Limit personal material and avoid treating the hundreds of pages of
                    # unsearchable procedural exhibits as fully screened.
                    if key in selection and number not in selection[key]:
                        continue
                    text = p.get_text()
                    benchmark = not audit and len(text) > 400 and key.endswith("-pdf")
                    if (len(text.strip()) < 70 and p.get_images()) or benchmark:
                        opath = cache / (digest + f"-{number}.json")
                        if opath.exists():
                            data = json.loads(opath.read_text())
                        else:
                            recognized, score = ocr_page(p, ocr)
                            data = {"text": recognized, "mean_confidence": score}
                            save_json(opath, data)
                        audit.append(
                            dict(
                                doc_id=key,
                                page=number,
                                mode="digital comparator" if benchmark else "sparse text",
                                score=data["mean_confidence"],
                                nchars=len(data["text"]),
                                n_source=len(text),
                                similarity=None
                                if not benchmark
                                else __import__("rapidfuzz").fuzz.ratio(
                                    name_key(text), name_key(data["text"])
                                ),
                            )
                        )
                        if not benchmark and len(data["text"]) > len(text):
                            add(number, data["text"], "OCR candidate only", data["mean_confidence"])
                            continue
                    add(number, text, "native text")
        except Exception as e:
            errors.append((key, str(e)))
    for kind, items in [("inventory", records), ("pages", pages), ("ocr_audit", audit)]:
        if items:
            pq.write_table(pa.Table.from_pylist(items), DST / (kind + ".parquet"), compression="zstd")
    checkpoint(
        "documents",
        dict(
            documents=len(records),
            families=len(set(r["family"] for r in records)),
            pages=len(pages),
            ocr=audit[:6],
            tags=Counter(k for r in pages for k in r["terms"].split("|") if k),
            errors=errors,
        ),
    )
    if errors:
        raise RuntimeError(errors[:4])


def semsearch(model_dir):
    import onnxruntime as rt
    from tokenizers import Tokenizer

    model_dir = Path(model_dir)
    for name, digest in MODEL.items():
        if filehash(model_dir / name) != digest:
            raise ValueError("check model hash")
    tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    if hasattr(tok, "compile"):
        tok = tok.compile()
    else:
        tok.no_padding()
        tok.no_truncation()
    so = rt.SessionOptions()
    so.intra_op_num_threads = 3
    so.inter_op_num_threads = 1
    rt.disable_telemetry_events()
    session = rt.InferenceSession(str(model_dir / "model.onnx"), so, providers=["CPUExecutionProvider"])

    def batch(texts):
        tt = [t.ids[:319] + [2] if len(t.ids) > 320 else t.ids for t in tok.encode_batch(texts)]
        n = max(map(len, tt))
        ids = np.asarray([a + [1] * (n - len(a)) for a in tt], dtype="int64")
        mask = (ids != 1).astype("int64")
        y = session.run(
            None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(mask)}
        )[0]
        avg = (y * mask[:, :, None]).sum(1) / mask.sum(1)[:, None]
        return (avg / np.linalg.norm(avg, axis=1, keepdims=True).clip(min=1e-12)).astype("float32")

    chunks = []
    labels = []
    for row in pq.read_table(DST / "pages.parquet").to_pylist():
        txt = row["content"]
        if len(txt) < 40:
            continue
        offsets = [m.span() for m in re.finditer(r"\S+", txt)]
        lo = 0
        while lo < len(offsets):
            hi = min(lo + 122, len(offsets))
            while hi - lo > 1 and len(tok.encode(txt[offsets[lo][0] : offsets[hi - 1][1]]).ids) > 300:
                hi -= max(1, (hi - lo) // 5)
            a, b = offsets[lo][0], offsets[hi - 1][1]
            excerpt = txt[a:b]
            chunks.append(excerpt)
            labels.append(
                dict(
                    family=row["family"],
                    doc_id=row["doc_id"],
                    page=row["page"],
                    start=a,
                    stop=b,
                    text=excerpt,
                )
            )
            if hi >= len(offsets):
                break
            lo = max(lo + 1, hi - 22)
    cached = DST / "embeddings"
    cached.mkdir(exist_ok=True)
    keys = [hashlib.sha256(("e5v1:" + x).encode()).hexdigest() for x in chunks]
    needed = {k: i for i, k in enumerate(keys) if not (cached / (k + ".npy")).exists()}
    order = sorted(needed.values(), key=lambda i: len(chunks[i]))
    for pos in range(0, len(order), 10):
        ids = order[pos : pos + 10]
        v = batch(["passage: " + chunks[i] for i in ids])
        for i, vec in zip(ids, v):
            target = cached / (keys[i] + ".npy")
            with open(target.with_suffix(".tmp"), "wb") as fh:
                np.save(fh, vec, allow_pickle=False)
            target.with_suffix(".tmp").replace(target)
        if pos % 200 == 0:
            print(pos, "/", len(order), flush=True)
    enc = np.stack([np.load(cached / (k + ".npy"), allow_pickle=False) for k in keys])
    queries = batch(["query: " + x for x in QUESTIONS.values()])
    assert np.isfinite(enc).all() and np.allclose(np.linalg.norm(enc, axis=1), 1, atol=2e-5)
    scores = enc @ queries.T
    summary = pa.Table.from_pylist([{k: v for k, v in x.items() if k != "text"} for x in labels])
    for col, topic in enumerate(QUESTIONS):
        summary = summary.append_column(topic, pa.array(scores[:, col]))
    pq.write_table(summary, DST / "semantic_scores.parquet", compression="zstd")
    results = []
    for col, (topic, query) in enumerate(QUESTIONS.items()):
        seen = set()
        for i in np.argsort(-scores[:, col], kind="stable"):
            r = labels[i]
            if r["family"] in seen:
                continue
            seen.add(r["family"])
            results.append(
                dict(
                    topic=topic, query=query, rank=len(seen), cosine=round(float(scores[i, col]), 5), **r
                )
            )
            if len(seen) >= 30:
                break
    pq.write_table(pa.Table.from_pylist(results), DST / "retrieval.parquet", compression="zstd")
    checkpoint(
        "retrieval",
        dict(
            chunks=len(enc),
            unique_chunks=len(set(keys)),
            computed=len(order),
            queries=len(QUESTIONS),
            results=len(results),
        ),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model")
    ap.add_argument("--skip-parse", action="store_true")
    a = ap.parse_args()
    init()
    if not a.skip_parse:
        build_pages()
    if a.model:
        semsearch(a.model)
