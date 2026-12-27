"""Complete the captured AMP sitemap for secondary news and procedure suspension notices. No case status is inferred."""

import csv
import hashlib
import html
import re
import time
from urllib.parse import quote, urlparse

from bs4 import BeautifulSoup

from .common import RAW, checkpoint
from .fetch import fetch


def run():
    base = RAW / "amp"
    with (base / "decision_index.csv").open() as stream:
        have = {x["url"] for x in csv.DictReader(stream)}
    urls = [html.unescape(u) for u in re.findall(r"<loc>([^<]+)", (base / "map.xml").read_text())]
    state = base / "supplement.csv"
    tmp = state.with_suffix(".tmp")
    n = 0
    bad = 0
    blocked = 0
    with tmp.open("w") as stream:
        w = csv.writer(stream)
        w.writerow(["id", "url", "title", "summary", "pdf_url", "filename", "error"])
        for u in urls:
            if u in have or not re.search(r"/(?:communiques?|actualites|decisions/suspensions)/", u):
                continue
            if urlparse(u).hostname not in {"www.amp.quebec", "amp.quebec"}:
                continue
            n += 1
            key = ("susp-" if "/decisions/suspensions/" in u else "news-") + hashlib.sha256(
                u.encode()
            ).hexdigest()[:12]
            dest = base / "pages" / (key + ".html")
            title = summary = err = ""
            try:
                if not dest.exists():
                    time.sleep(0.80)
                fetch(
                    quote(u, safe=":/?&%=._-"),
                    dest,
                    meta=dict(
                        dataset="AMP supplementary index", name=key, license="private evidence only"
                    ),
                    timeout=55,
                )
                soup = BeautifulSoup(dest.read_bytes(), "lxml")
                main = soup.find("main") or soup
                title = soup.title.get_text(strip=True)
                for el in main.select("script,style,noscript,nav,footer,form"):
                    el.decompose()
                summary = " ".join(main.get_text(" ", strip=True).split())
                blocked = 0
            except Exception as e:
                err = str(e)[:250]
                bad += 1
                if any(c in err for c in ("401", "403", "429")):
                    blocked += 1
            w.writerow([key, u, title, summary, "", "", err])
            stream.flush()
            if blocked >= 2:
                raise RuntimeError("Access limited. Stop.")
    tmp.replace(state)
    checkpoint("amp_extra", dict(selected=n, errors=bad))


if __name__ == "__main__":
    run()
