"""Recreate the 24 archived register dates with private files pinned by digest.

Accept only the audited historical byte streams and layouts. This is not a
general PDF extractor. New captures require a separate validation pass.
"""

import argparse
import csv
import hashlib
import json
import html
import re
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from bisect import bisect_right
from time import sleep

RESULT_HASH = "659ff5925b1a7d416c054f6204ad5ff509ee8b075d59a988e3a3b6586b7fe6c2"

KEEP = [
    "NEQ",
    "Nom_entreprise",
    "Inscription_registre",
    "Fin_inadmissibilite",
    "Decision_AMP",
    "Categorie",
    "Infraction",
    "Informations_complementaires",
]
HEAD = [
    "NEQ",
    "Nom entreprise",
    "Adresse",
    "Nom personne physique",
    "Nom personne liée",
    "Nom de l'actionnaire majoritaire",
    "Municipalité de résidence de la personne",
    "Inscription registre",
    "Fin inadmissibilité",
    "Infraction",
    "Décision AMP",
    "Informations complémentaires",
    "Catégorie",
]
KEYS = [
    "NEQ",
    "Nom_entreprise",
    "_address",
    "_physical",
    "_linked",
    "_majority",
    "_municipality",
    "Inscription_registre",
    "Fin_inadmissibilite",
    "Infraction",
    "Decision_AMP",
    "Informations_complementaires",
    "Categorie",
]
ISO = r"\d{4}-\d{2}-\d{2}"


def val(s):
    if s is None:
        return ""
    return str(s).replace("\r\n", "\n").replace("\r", "\n").strip()


def subset(row):
    return {k: val(row.get(k)) for k in KEEP}


def xml(data):
    assert b"<!DOCTYPE" not in data and b"<!ENTITY" not in data
    partial = b"</rena>" not in data
    if partial:
        assert len(data) == 1048576 and b"</inscription>" in data
        # only complete source elements, no recovery of cut records
        pos = data.rindex(b"</inscription>") + len(b"</inscription>")
        data = data[:pos] + b"</rena>"
    else:
        data = data[: data.index(b"</rena>") + 7]
    doc = ET.fromstring(data)
    assert doc.tag == "rena"
    items = []
    for node in doc:
        assert node.tag == "inscription"
        row = {z.tag: z.text for z in node}
        assert set(KEEP) <= row.keys()
        items.append(subset(row))
    return doc.attrib["date"], items, partial


def jsonfile(data):
    doc = json.loads(data.decode("utf-8-sig"))
    if isinstance(doc, list):
        assert all(set(z) == set(HEAD) for z in doc)
        return "", [subset({k: z[h] for k, h in zip(KEYS, HEAD)}) for z in doc], False
    return doc["rena"]["@attributes"]["date"], [subset(z) for z in doc["rena"]["inscription"]], False


def xls(data):
    s = data.decode("utf-8-sig")
    partial = "</table>" not in s.lower()
    if partial:
        s = s[: s.rindex("</tr>") + 5] + "</table>"
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", s, re.I | re.S)

    def cells(tr):
        return [
            val(html.unescape(re.sub(r"<br\s*/?>", "\n", x, flags=re.I)))
            for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.I | re.S)
        ]

    m = re.search(ISO + r" \d\d:\d\d:\d\d", rows[0])
    stamp = m.group() if m else ""
    assert cells(rows[1]) == HEAD
    items = []
    for i, r in enumerate(rows[2:]):
        fields = cells(r)
        assert len(fields) == len(HEAD), (i, len(fields))
        items.append(subset(dict(zip(KEYS, fields))))
    return stamp, items, partial


def pdf_strings(raw):
    return (
        re.sub(
            rb"\\(\\|\(|\)|[0-7]{1,3}|n|t|r|b|f)",
            lambda m: {b"n": b"\n", b"t": b"\t", b"r": b"\r", b"b": b"\b", b"f": b"\f"}.get(
                m[1], bytes([int(m[1], 8)]) if m[1][:1].isdigit() else m[1]
            ),
            raw,
        )
        .decode("cp1252")
        .strip()
    )


def streamrows(data):
    obj = {int(i[1]): i[2] for i in re.finditer(rb"(?m)^(\d+) 0 obj\s*(.*?)endobj", data, re.S)}
    pages = [
        (key, int(re.search(rb"/Contents (\d+) 0 R", v)[1]))
        for key, v in obj.items()
        if b"/Type/Page/" in v
    ]
    assert len(pages) == data.count(b"/Type/Page/")
    partial = b"%%EOF" not in data
    assert not partial or (len(data) == 1048576 and len(pages) == 398)
    records = []
    anchor = []
    carryovers = 0
    cells_count = 0
    stamp = None
    page_ids = []
    for pn, (pid, ix) in enumerate(pages, 1):
        m = re.fullmatch(
            rb"<</Length (\d+)/Filter/FlateDecode>>stream\n(.*?)\nendstream\s*", obj[ix], re.S
        )
        assert m and len(m[2]) == int(m[1]), (pn, ix)
        d = zlib.decompress(m[2])
        page_ids.append(pid)
        if pn == 1:
            stamp = re.search(rb"Liste du RENA en date du (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", d)[
                1
            ].decode()
        cells = [
            [float(num) for num in row]
            for row in re.findall(rb"(?m)^([.\d]+) ([.\d]+) ([.\d]+) ([.\d]+) re$", d)
        ]
        x = sorted(set(round(r[0], 1) for r in cells))
        y = sorted(set(round(612 - r[1] - r[3], 1) for r in cells))
        assert len(x) in (12, 13) and len(cells) == len(x) * len(y), (pn, len(cells), len(x), len(y))
        keys = KEYS if len(x) == 13 else [k for k in KEYS if k != "_majority"]
        grid = [[[] for _ in x] for _ in y]
        spans = re.findall(rb"1 0 0 1 ([-.\d]+) ([-.\d]+) Tm\n(?:/F\d+ \d+ Tf\n)?\(([^\n]*)\)Tj", d)
        assert d.count(b")Tj") - len(spans) == 2 * (pn == 1) and d.count(b" Tm") == len(spans)
        for sx, sy, raw in spans:
            left, top = float(sx), 612 - float(sy)
            iy = bisect_right(y, top) - 1
            ix = bisect_right(x, left) - 1
            assert iy >= 0 and ix >= 0
            text = pdf_strings(raw)
            grid[iy][ix].append((top, left, text))
            if keys[ix] == "Inscription_registre" and re.fullmatch(ISO, text):
                anchor.append(text)
        for idx, cells in enumerate(grid):
            if idx == 0:
                assert "NEQ" in [item[2] for item in cells[0]]
                continue
            cells_count += 1
            z = subset(
                {
                    k: " ".join(t.strip() for yy, xx, t in sorted(cell) if t.strip())
                    for k, cell in zip(keys, cells)
                }
            )
            if (
                not z["Inscription_registre"]
                and not z["Fin_inadmissibilite"]
                and not z["NEQ"]
                and idx == 1
                and records
            ):
                carryovers += 1
                for fld in [
                    "Nom_entreprise",
                    "Decision_AMP",
                    "Categorie",
                    "Infraction",
                    "Informations_complementaires",
                ]:
                    records[-1][fld] = val(records[-1][fld] + " " + z[fld])
                records[-1]["page_last"] = pn
                continue
            assert re.fullmatch(ISO, z["Inscription_registre"]) and (
                not z["Fin_inadmissibilite"] or re.fullmatch(ISO, z["Fin_inadmissibilite"])
            ), (pn, idx)
            records.append(dict(**z, page=pn, page_last=pn, row_on_page=idx))
    assert (
        len(records) + carryovers == cells_count
        and [z["Inscription_registre"] for z in records] == anchor
    )
    assert sorted(set(page_ids)) == page_ids
    if partial:
        # Without the next page, a final row continued there could be missed. Exclude it.
        records.pop()
    return stamp, records, partial


MANIFEST = "f2c19aac3f6bca9102f720adef5159096f7a54d89a420b67430247a497aa8e0b"


def pinned_file(entry, cache, online):
    name = entry["source_filename"]
    if not re.fullmatch(r"(?:amp|qc)-\d{14}\.(?:json|xls|pdf|xml)", name):
        raise ValueError("Unexpected filename")
    path = cache / name
    url = entry["source_url"]
    if not url.startswith("https://web.archive.org/web/"):
        raise ValueError("Unexpected archive URL")
    expected = int(entry["bytes"])
    if path.exists():
        payload = path.read_bytes()
    elif online:
        import urllib.request

        class SameHost(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if not newurl.startswith("https://web.archive.org/web/"):
                    raise ValueError("Archive redirect outside scope")
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        client = urllib.request.build_opener(SameHost)
        sleep(2)
        with client.open(
            urllib.request.Request(
                url,
                headers={
                    "User-Agent": "RENA-Watch research archive verification",
                    "Accept-Encoding": "identity",
                },
            ),
            timeout=120,
        ) as conn:
            payload = conn.read(expected + 1)
    else:
        raise FileNotFoundError(f"Supply {path}. Online retrieval is opt-in. See docs/REPLAY.md.")
    if len(payload) != expected or hashlib.sha256(payload).hexdigest() != entry["sha256"]:
        raise ValueError(f"Refusing an unpinned payload at {path}")
    if not path.exists():
        cache.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f:
            f.write(payload)
    return payload


def restore(manifest, cache, destination, online=False):
    if not __debug__:
        raise RuntimeError("Run without -O. Layout checks require assertions.")
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST:
        raise ValueError("This parser covers only the frozen archive sources.")
    with manifest.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    copies = {}
    result = []
    for entry in rows:
        payload = pinned_file(entry, cache, online)
        parse = {".json": jsonfile, ".xml": xml, ".xls": xls, ".pdf": streamrows}[
            Path(entry["source_filename"]).suffix
        ]
        stamp, items, partial = parse(payload)
        assert stamp == entry["embedded_stamp"] and len(items) == int(entry["rows"])
        assert int(partial) == int(entry["partial"])
        dt = stamp[:10] if stamp else entry["ckan_modified"][:10]
        assert dt and dt == entry["observed_date"]
        if entry["included"] == "0":
            assert items == copies[dt]
            continue
        assert dt not in copies
        copies[dt] = items
        ref = {
            k: entry[k] for k in ("snapshot_id", "observed_date", "partial", "date_basis", "source_url")
        }
        for index, row in enumerate(items, 1):
            result.append(
                dict(
                    **ref,
                    row_number=index,
                    page=row.get("page", ""),
                    page_last=row.get("page_last", ""),
                    row_on_page=row.get("row_on_page", ""),
                    **subset(row),
                )
            )
    assert len(result) == 42901 and len(copies) == 24
    destination.parent.mkdir(exist_ok=True, parents=True)
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() != RESULT_HASH:
            raise FileExistsError("Output exists with different content. Choose a new directory.")
    import io

    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(result[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)
    generated = buf.getvalue().encode()
    if hashlib.sha256(generated).hexdigest() != RESULT_HASH:
        raise ValueError("Parsed output digest mismatch")
    if not destination.exists():
        with destination.open("xb") as f:
            f.write(generated)
    print("Validated 28 payloads, 24 observation dates and 42,901 rows.", RESULT_HASH)
    return len(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("benchmark/archive_sources.csv"))
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument(
        "--online",
        action="store_true",
        help="Attempt missing public archive payloads subject to applicable terms",
    )
    args = parser.parse_args()
    if (
        args.dest.resolve().is_relative_to(Path.cwd().resolve())
        and (Path.cwd() / "src/rena_watch").is_dir()
    ):
        parser.error("Choose an output outside the checkout")
    restore(args.manifest, args.cache, args.dest, args.online)


if __name__ == "__main__":
    main()
