"""Small HTTP range reads of the public Common Crawl CDXJ index. No WARC fetched.
Store counts and official Québec URLs only. See https://commoncrawl.org/cdxj-index.
"""

import bisect
import gzip
import hashlib
import json
import re
import sys
import time
from urllib.parse import urlsplit

import requests
from urllib3.util.retry import Retry

from .common import RAW, save_json, stamp

TARGETS = [
    "quebec,amp,rena)/rena/",
    "ca,donneesquebec)/recherche/dataset/14d93d62-16bf-48da-ae4f-4be21a32e2ad/",
    "ca,donneesquebec)/recherche/dataset/registre-des-entreprises-non-admissibles-aux-contrats-publics-rena/",
    "quebec,amp,rea)/rea/",
]
ROOT_CC = "https://data.commoncrawl.org/cc-index/collections/"


def find(stamp_id, out):
    if not re.fullmatch(r"20\d\d-\d\d", stamp_id):
        raise ValueError("crawl YYYY-NN expected")
    home = ROOT_CC + f"CC-MAIN-{stamp_id}/indexes/"
    index = home + "cluster.idx"
    log = []
    rows = []
    audits = []
    client = requests.Session()
    client.headers["User-Agent"] = "RENA-Watch research (read only public CDXJ index; small ranges)"
    client.mount(
        "https://",
        requests.adapters.HTTPAdapter(
            max_retries=Retry(total=2, backoff_factor=1, status_forcelist=[502, 503, 504])
        ),
    )
    cache = {}

    def part(url, start, length):
        if (url, start, length) in cache:
            return cache[url, start, length]
        if (
            not url.startswith(home)
            or not re.fullmatch("cluster.idx|cdx-[0-9]+[.]gz", url.split("/")[-1])
            or not 1 <= length <= 4000000
        ):
            raise ValueError("bounds")
        t = stamp()
        with client.get(
            url,
            headers={"Range": f"bytes={start}-{start + length - 1}", "Accept-Encoding": "identity"},
            stream=True,
            allow_redirects=False,
            timeout=24,
        ) as r:
            if r.status_code != 206 or not r.headers.get("Content-Range", "").startswith(
                f"bytes {start}-"
            ):
                raise ValueError((url, r.status_code, r.headers.get("Content-Range")))
            body = r.raw.read(length + 1)
            if len(body) != length:
                raise ValueError("partial")
            log.append(
                dict(
                    url=url,
                    at=t,
                    range=r.headers["Content-Range"],
                    sha256=hashlib.sha256(body).hexdigest(),
                )
            )
            cache[url, start, length] = body
            time.sleep(0.16)
            return body

    def read(start):
        length = min(size - start, 32768)
        lines = part(index, start, length).split(b"\n")
        lines = lines[1 if start else 0 : -1]
        if not lines:
            raise ValueError("no complete lines")
        return [v.split(b"\t") for v in lines]

    def search(prefix):
        lo, hi = 0, size
        while True:
            st = max(0, (lo + hi) // 2 - 16384)
            st = min(st, max(0, size - 32768))
            vv = read(st)
            kk = [r[0] for r in vv]
            n = bisect.bisect_right(kk, prefix)
            if 0 < n < len(kk):
                return vv[n - 1]
            if n == 0:
                hi = st + 512
            else:
                lo = st + 32256
            if lo >= hi or hi - lo < 10:
                raise ValueError("index edge or excessively long key")

    try:
        h = client.head(index, timeout=25)
        h.raise_for_status()
        size = int(h.headers["Content-Length"])
        if not 1000000 < size < 2000000000:
            raise ValueError("index size")
        for p in TARGETS:
            k = p.encode()
            a = search(k)
            b = search(k + b"\xff")
            # Avoid accidental expansion beyond a single capture block.
            for rec in [a] + ([b] if a != b else []):
                block = gzip.decompress(
                    part(home + rec[1].decode(), int(rec[2]), int(rec[3]))
                ).splitlines()
                hits = 0
                for item in block:
                    if not item.startswith(k):
                        continue
                    key, dt, props = item.split(b" ", 2)
                    info = json.loads(props)
                    q = urlsplit(info["url"])
                    if q.query or q.username or q.password:
                        continue
                    if q.hostname not in [
                        "rena.amp.quebec",
                        "rea.amp.quebec",
                        "www.donneesquebec.ca",
                        "donneesquebec.ca",
                    ]:
                        continue
                    rows.append(
                        {
                            "capture": dt.decode(),
                            **{
                                key: info.get(key)
                                for key in [
                                    "url",
                                    "status",
                                    "mime",
                                    "digest",
                                    "length",
                                    "offset",
                                    "filename",
                                ]
                            },
                        }
                    )
                    hits += 1
                audits.append(
                    dict(
                        prefix=p,
                        block=rec[1].decode(),
                        offset=int(rec[2]),
                        hits=hits,
                        unscanned_middle=a != b,
                    )
                )
        result = dict(status="done", checks=audits, relevant=rows, requests=log)
    except Exception as e:
        result = dict(
            status="incomplete", reason=str(e)[:250], checks=audits, relevant=rows, requests=log
        )
    finally:
        client.close()
    save_json(out, result)
    print(
        stamp_id,
        result["status"],
        len(log),
        len(rows),
        {a["prefix"].split(")")[0]: a["hits"] for a in audits},
        result.get("reason", ""),
        flush=True,
    )


def main():
    loc = RAW / "crawl_checks"
    loc.mkdir(exist_ok=True, parents=True)
    for code in sys.argv[1:]:
        dest = loc / (code + ".json")
        if not dest.exists():
            find(code, dest)
        if json.loads(dest.read_text())["status"] != "done":
            break


if __name__ == "__main__":
    main()
