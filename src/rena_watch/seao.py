"""Lossless keys, reduced attributes. One Parquet partition per source and object type.
Monetary fields are strings until the SQL DECIMAL conversion. Dates retain local calendar day.
"""

import json
import re
import time
import traceback
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import orjson
import pyarrow as pa
import pyarrow.parquet as pq
from lxml import etree

from .common import NORMAL, RAW, checkpoint, init, save_json

COLUMNS = {
    "releases": "ocid rid issue tags buyer_id buyer municipal buyer_locality buyer_fsa reference title status method detail rationale category subcat item class_code region opening closing url n_disclosed",
    "awards": "ocid cid aid a_status award_date initial ceiling currency fo name neq locality fsa supplier_count lot c_status signed begin_date end_date revised",
    "bids": "ocid fo name neq locality fsa admissible conform bid_price unit lot evidence",
    "changes": "ocid cid change_id nature change_date amount currency reason",
    "xml_awards": "seao reference buyer municipal title method category sector region class_code issued closing entered award_date url name neq locality fsa winner admissible conform price initial ceiling",
    "xml_changes": "seao reference name neq change_date published amount reason",
    "xml_finals": "seao reference name neq end_date published amount",
}
COLUMNS = {k: v.split() for k, v in COLUMNS.items()}


def s(v):
    if v is None or v == "":
        return None
    if isinstance(v, (list, dict)):
        return orjson.dumps(v).decode()
    return str(v).strip() or None


def day(v):
    return str(v)[:10] if v else None


def fsa(addr):
    p = re.sub(r"[^A-Z0-9]", "", str(addr or "").upper())
    return p[:3] if re.fullmatch("[A-Z][0-9][A-Z][0-9][A-Z][0-9]", p) else None


def first(a):
    return (a or [{}])[0]


def party(p):
    addr = p.get("address") or {}
    det = p.get("details") or {}
    idt = p.get("identifier") or {}
    neq = det.get("neq") or det.get("NEQ") or (idt.get("id") if idt.get("scheme") == "CA-QC" else None)
    return neq, addr.get("locality"), fsa(addr.get("postalCode"))


class Sink:
    def __init__(self, out, base, member=None):
        self.out = out
        self.base = base
        self.member = member
        self.data = defaultdict(list)
        self.writers = {}
        self.n = Counter()

    def add(self, typ, row, *args):
        if len(args) != len(COLUMNS[typ]):
            raise ValueError((typ, len(args), len(COLUMNS[typ])))
        self.data[typ].append((self.base, self.member, row, *map(s, args)))
        self.n[typ] += 1
        if len(self.data[typ]) >= 50000:
            self.flush(typ)

    def flush(self, typ):
        seq = self.data[typ]
        if not seq:
            return
        names = ["src", "member", "row_no"] + COLUMNS[typ]
        table = pa.Table.from_arrays(
            [pa.array(x, type=pa.int64() if i == 2 else pa.string()) for i, x in enumerate(zip(*seq))],
            names=names,
        )
        if typ not in self.writers:
            dest = self.out / typ
            dest.mkdir(exist_ok=True, parents=True)
            self.writers[typ] = pq.ParquetWriter(
                dest / (self.base + ".tmp"), table.schema, compression="zstd"
            )
        self.writers[typ].write_table(table)
        seq.clear()

    def close(self):
        for typ in self.data:
            self.flush(typ)
        for typ, w in self.writers.items():
            w.close()
            tmp = self.out / typ / (self.base + ".tmp")
            tmp.replace(tmp.with_suffix(".parquet"))


def releases(doc, sink):
    variants = defaultdict(Counter)
    issues = Counter()
    for no, r in enumerate(doc["releases"], 1):
        oc = r.get("ocid")
        tags = ",".join(r.get("tag", []))
        parts = r.get("parties") or []
        lookup = {}
        ambig = set()
        for p in parts:
            pid = s(p.get("id"))
            if not pid:
                continue
            if pid in lookup:
                if party(lookup[pid])[0] and party(p)[0] and party(lookup[pid])[0] != party(p)[0]:
                    ambig.add(pid)
                if not party(p)[0] and party(lookup[pid])[0]:
                    continue
            lookup[pid] = p
        for pid in ambig:
            lookup.pop(pid, None)
        issues["ambiguous_party_ids"] += len(ambig)
        t = r.get("tender") or {}
        b = r.get("buyer") or t.get("procuringEntity") or {}
        bp = lookup.get(s(b.get("id")), {})
        det = bp.get("details") or {}
        addr = bp.get("address") or {}
        it = first(t.get("items"))
        cl = it.get("classification") or {}
        per = t.get("tenderPeriod") or {}
        sink.add(
            "releases",
            no,
            oc,
            r.get("id"),
            r.get("date"),
            tags,
            b.get("id"),
            b.get("name") or bp.get("name"),
            det.get("municipal", det.get("Municipal")),
            addr.get("locality"),
            fsa(addr.get("postalCode")),
            t.get("id"),
            t.get("title"),
            t.get("status"),
            t.get("procurementMethod"),
            t.get("procurementMethodDetails"),
            t.get("procurementMethodRationale"),
            t.get("mainProcurementCategory"),
            t.get("additionalProcurementCategories"),
            it.get("id"),
            cl.get("id"),
            t.get("deliveryArea", t.get("deliveryarea")),
            day(per.get("startDate")),
            day(per.get("endDate")),
            first(t.get("documents")).get("url"),
            t.get("numberOfTenderers"),
        )
        awards = r.get("awards") or []
        cs = r.get("contracts") or []
        for label, objects in [
            ("release", [r]),
            ("tender", [t]),
            ("award", awards),
            ("contract", cs),
            ("bid", r.get("bids") or []),
            ("party", parts),
        ]:
            for obj in objects:
                variants[label].update(obj.keys())
        byaward = defaultdict(list)
        for c in cs:
            byaward[s(c.get("awardID") or c.get("id"))].append(c)
        matched = set()

        def award(a, c):
            val = a.get("value") or {}
            revised = c.get("value") or {}
            per = c.get("period") or {}
            sup = a.get("suppliers") or []
            sp = first(sup) if len(sup) == 1 else {}
            fo = s(sp.get("id"))
            p = lookup.get(fo, {})
            if len(sup) > 1:
                issues["multi_supplier_awards"] += 1
            if fo and not p:
                issues["supplier_unresolved"] += 1
            sink.add(
                "awards",
                no,
                oc,
                c.get("id") or a.get("id"),
                a.get("id") or c.get("awardID"),
                a.get("status"),
                day(a.get("date")),
                val.get("amount"),
                val.get("totalAmount", val.get("totalamount")),
                val.get("currency"),
                fo,
                sp.get("name") or p.get("name"),
                *party(p),
                len(sup),
                a.get("relatedLots"),
                c.get("status"),
                day(c.get("dateSigned")),
                day(per.get("startDate")),
                day(per.get("endDate")),
                revised.get("amount"),
            )

        for a in awards:
            k = s(a.get("id"))
            matched.add(k)
            for c in byaward.get(k, [{}]):
                award(a, c)
        for c in cs:
            if s(c.get("awardID") or c.get("id")) not in matched:
                award({}, c)
            for kind, events in (
                ("amendment", c.get("amendments")),
                ("additional_expense", (c.get("implementation") or {}).get("transactions")),
            ):
                for event in events or []:
                    val = event.get("value") or {}
                    sink.add(
                        "changes",
                        no,
                        oc,
                        c.get("id") or c.get("awardID"),
                        event.get("id"),
                        kind,
                        day(event.get("date")),
                        val.get("amount") if isinstance(val, dict) else val,
                        val.get("currency") if isinstance(val, dict) else None,
                        event.get("rationale") or event.get("source") or event.get("description"),
                    )
                    variants[kind].update(event.keys())
        bids = r.get("bids") or t.get("bids") or []
        names = {s(p.get("id")): p.get("name") for p in t.get("tenderers") or []}
        recorded = set()

        def bid(fo, v, proof):
            p = lookup.get(fo, {})
            val = v.get("value")
            sink.add(
                "bids",
                no,
                oc,
                fo,
                names.get(fo) or p.get("name"),
                *party(p),
                v.get("admissible"),
                v.get("conform"),
                val.get("amount") if isinstance(val, dict) else val,
                v.get("valueUnit"),
                v.get("relatedLots"),
                proof,
            )

        for v in bids:
            fo = s(v.get("id"))
            recorded.add(fo)
            bid(fo, v, "bid")
        for fo in names.keys() - recorded:
            bid(fo, {}, "roster")
        for fo, p in lookup.items():
            if "tenderer" in p.get("roles", []) and fo not in names and fo not in recorded:
                bid(fo, {}, "party")
    return dict(
        rows=len(doc["releases"]),
        published=doc.get("publishedDate"),
        version=doc.get("version"),
        issues=dict(issues),
        fields={k: dict(v) for k, v in variants.items()},
    )


def xml(z, member, sink):
    field = Counter()
    n = 0
    is_final = "contrat" in Path(member).name.lower()
    is_exp = "depense" in Path(member).name.lower()
    tags = ("contrat", "avis")
    with z.open(member) as f:
        for _, el in etree.iterparse(
            f, events=("end",), tag=tags, resolve_entities=False, no_network=True, load_dtd=False
        ):
            if el.getparent() is not None and el.getparent().getparent() is not None:
                continue
            n += 1
            d = {x.tag.lower(): x.text for x in el}
            field.update(d.keys())
            common = [d.get("numeroseao"), d.get("numero")]
            if is_final or "datefinale" in d:
                sink.add(
                    "xml_finals",
                    n,
                    *common,
                    d.get("nomcontractant"),
                    d.get("neqcontractant"),
                    day(d.get("datefinale")),
                    day(d.get("datepublicationfinale")),
                    d.get("montantfinal"),
                )
            elif is_exp or "depenses" in d:
                for x in el.findall(".//depense"):
                    v = {k.tag.lower(): k.text for k in x}
                    field.update("depense." + k for k in v)
                    sink.add(
                        "xml_changes",
                        n,
                        *common,
                        v.get("nomcontractant"),
                        v.get("neqcontractant"),
                        day(v.get("datedepense")),
                        day(v.get("datepublicationdepense")),
                        v.get("montantdepense"),
                        v.get("description"),
                    )
            else:
                for x in el.findall(".//fournisseur"):
                    v = {k.tag.lower(): k.text for k in x}
                    field.update("fournisseur." + k for k in v)
                    sink.add(
                        "xml_awards",
                        n,
                        *common,
                        d.get("organisme"),
                        d.get("municipal"),
                        d.get("titre"),
                        d.get("type"),
                        d.get("nature"),
                        d.get("categorieseao"),
                        d.get("regionlivraison"),
                        d.get("unspscprincipale"),
                        day(d.get("datepublication")),
                        day(d.get("datefermeture")),
                        day(d.get("datesaisieadjudication")),
                        day(d.get("dateadjudication")),
                        d.get("hyperlienseao"),
                        v.get("nomorganisation"),
                        v.get("neq"),
                        v.get("ville"),
                        fsa(v.get("codepostal")),
                        v.get("adjudicataire"),
                        v.get("admissible"),
                        v.get("conforme"),
                        v.get("montantsoumis"),
                        v.get("montantcontrat"),
                        v.get("montanttotalcontrat"),
                    )
            el.clear()
            while el.getprevious() is not None:
                del el.getparent()[0]
    return dict(rows=n, fields=dict(field))


def one(src):
    out = NORMAL / "seao"
    meta = out / "meta" / (src.name + ".json")
    receipt = json.loads(Path(str(src) + ".receipt").read_text())
    if meta.exists() and json.loads(meta.read_text()).get("sha256") == receipt["sha256"]:
        return False
    sink = Sink(out, src.name)
    detail = {}

    def read(b):
        doc = orjson.loads(b.removeprefix(b"\xef\xbb\xbf"))
        return releases(doc, sink)

    if src.suffix.lower() == ".zip":
        with zipfile.ZipFile(src) as z:
            for name in z.namelist():
                if name.startswith("__MACOSX/") or Path(name).name.startswith("."):
                    continue
                sink.member = name
                if name.lower().endswith(".json"):
                    detail[name] = read(z.read(name))
                elif name.lower().endswith(".xml"):
                    detail[name] = xml(z, name, sink)
                elif name.lower().endswith(".zip"):
                    import io

                    with zipfile.ZipFile(io.BytesIO(z.read(name))) as sub:
                        for subname in sub.namelist():
                            if not subname.lower().endswith(".xml"):
                                continue
                            sink.member = name + "/" + subname
                            detail[sink.member] = xml(sub, subname, sink)
        if not detail:
            raise ValueError("no recognized members")
    else:
        detail["file"] = read(src.read_bytes())
    sink.close()
    meta.parent.mkdir(parents=True, exist_ok=True)
    save_json(meta, dict(sha256=receipt["sha256"], members=detail, counts=dict(sink.n)))
    return True


def run():
    init()
    start = time.monotonic()
    files = [
        f
        for f in (RAW / "seao").iterdir()
        if f.suffix.lower() in (".json", ".zip") and Path(str(f) + ".receipt").exists()
    ]
    failed = {}
    done = 0
    for f in sorted(files, key=lambda f: ("hebdo" in f.name, f.name)):
        try:
            if one(f):
                done += 1
                print(f.name, "done", round(time.monotonic() - start, 1), flush=True)
        except Exception as e:
            failed[f.name] = str(e)
            traceback.print_exc()
            if len(failed) >= 4:
                break
    checkpoint(
        "seao_parse",
        dict(
            files_available=len(files),
            new_partitions=done,
            failed=failed,
            elapsed=round(time.monotonic() - start, 2),
        ),
    )
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    run()
