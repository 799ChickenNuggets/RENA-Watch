"""Alternative to direct CSV exports. Use only the City's published datastore_search API."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

import orjson

from .fetch import fetch


def collect(root):
    root = Path(root)
    cat = json.load((root / "catalog/municipal.json").open())["result"]["results"]
    chosen = {
        "vmtl-contrats-octroyes-par-les-fonctionnaires-ville-centrale": 0,
        "vmtl-contrats-transaction-deneigement": 1,
        "vmtl-contrats-conseils-d-arrondissement": 2,
        "vmtl-contrats-comite-executif": 5,
        "vmtl-contrats-conseil-municipal-et-conseil-d-agglomeration": 7,
        "vmtl-liste-des-fournisseurs": 22,
        "vmtl-bilan-de-la-consommation-des-ententes-cadres": 31,
    }

    def one(spec):
        ds, j, x = spec
        i = chosen[ds["name"]]
        base = f"m{i}_{j}"
        ident = x["url"].split("/resource/")[1].split("/")[0]
        offset = 0
        total = None
        seen = set()
        try:
            while True:
                u = "https://donnees.montreal.ca/api/3/action/datastore_search?" + urlencode(
                    dict(resource_id=ident, limit=10000, offset=offset, sort="_id asc")
                )
                path = root / "mtl" / f"{base}_{offset:08d}.json"
                fetch(
                    u,
                    path,
                    meta=dict(
                        dataset="mtl",
                        name=x["name"],
                        published=x["created"],
                        updated=x["last_modified"],
                        license=ds["license_title"],
                        license_url=ds.get("license_url"),
                        resource_id=ident,
                    ),
                )
                p = orjson.loads(path.read_bytes())["result"]
                records = p["records"]
                if total is None:
                    total = p["total"]
                if p["total"] != total:
                    raise ValueError("dataset changed during reading")
                if not records and offset < total:
                    raise ValueError("early EOF")
                seen.update(r["_id"] for r in records)
                offset += len(records)
                if offset >= total:
                    break
                time.sleep(0.12)
            if len(seen) != total:
                raise ValueError(f"{len(seen)} IDs for {total} records")
            print(base, x["name"], total, flush=True)
        except Exception as e:
            print("ERROR", base, x["name"], offset, total, str(e)[:280], flush=True)

    jobs = [
        (d, j, r)
        for d in cat
        if d["name"] in chosen
        for j, r in enumerate(d["resources"])
        if r["format"] == "CSV" and (chosen[d["name"]] != 1 or j <= 12)
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(one, jobs))


if __name__ == "__main__":
    collect(sys.argv[1])
