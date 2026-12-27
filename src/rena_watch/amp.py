"""Download linked decisions from the public AMP sitemap with small, rate-limited queues."""

import csv
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup

if __package__:
    from .fetch import fetch, now
else:
    from fetch import fetch, now


def run(root):
    root = Path(root)
    base = root / "amp"
    urls = re.findall(r"<loc>([^<]+)", (base / "map.xml").read_text())
    selected = [
        u
        for u in urls
        if re.search(r"/decisions/(?:exclusions|recommandations?|ordonnances?)/", u)
        or re.search(
            r"/(?:communiques?|actualites)/.*(?:rena|integri|contourn|retrait|sous-contrat|fausse|main-d-oeuvre|sante|collusi|sanction|registre)",
            u,
        )
    ]
    groups = {}
    with (base / "decision_index.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(["id", "url", "title", "summary", "pdf_url", "filename", "error"])
        for u in selected:
            group = u.split("/")[4] if "/decisions/" in u else "news"
            groups[group] = groups.get(group, 0) + 1
            id_ = {"recommandation": "rsn", "ordonnance": "osn"}.get(
                group, group[:3]
            ) + f"-{groups[group]:03}"
            dest = base / "pages" / (id_ + ".html")
            title = summary = link = pdf = error = ""
            try:
                if not dest.exists():
                    time.sleep(0.45)
                fetch(
                    quote(u, safe=":/?&%=._-"),
                    dest,
                    meta=dict(dataset="AMP index", name=id_, license="private evidence only"),
                )
                soup = BeautifulSoup(dest.read_bytes(), "lxml")
                main = soup.find("main") or soup
                title = soup.title.get_text(strip=True)
                summary = " ".join(main.get_text(" ", strip=True).split())
                links = [
                    a["href"]
                    for a in main.select("a[href]")
                    if ".pdf" in a["href"].lower() and "organigramme" not in a["href"].lower()
                ]
                if links and group != "news":
                    link = quote(urljoin(u, links[0]), safe=":/?&%=._-")
                    if urlparse(link).hostname not in [
                        "www.amp.quebec",
                        "amp.quebec",
                        "prod.adminweb.amp-quebec.ca",
                    ]:
                        raise ValueError("external PDF, review")
                    pdf = "pdf/" + id_ + ".pdf"
                    if not (base / pdf).exists():
                        time.sleep(0.45)
                    fetch(
                        link,
                        base / pdf,
                        meta=dict(
                            dataset="AMP decisions",
                            name=title,
                            license="private evidence, consult publisher",
                            parent=u,
                        ),
                    )
            except Exception as e:
                error = str(e)[:250]
                print("error", u, error, flush=True)
            w.writerow([id_, u, title, summary, link, pdf if not error else "", error])
            out.flush()
    print(now(), groups, flush=True)


if __name__ == "__main__":
    run(sys.argv[1])
