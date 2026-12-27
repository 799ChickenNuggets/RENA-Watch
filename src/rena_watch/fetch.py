"""Download frozen public CKAN resources. Raw files never belong in the repository."""

import argparse
import hashlib
import json
import subprocess
import time
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

CK = "https://www.donneesquebec.ca/recherche/api/3/action/package_show?id="
CAT = dict(
    seao="systeme-electronique-dappel-doffres-seao",
    rena="registre-des-entreprises-non-admissibles-aux-contrats-publics-rena",
    req="registre-des-entreprises",
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fetch(url, dest, *, size=None, meta=None, timeout=1200):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    receipt = dest.with_name(dest.name + ".receipt")
    if dest.exists() and receipt.exists():
        info = json.loads(receipt.read_text())
        if info["url"] == url and info["bytes"] == dest.stat().st_size:
            return info
        raise RuntimeError(f"path collision or modified copy at {dest}")
    if not url.startswith("https://") or not urlparse(url).hostname:
        raise ValueError(url)
    tmp = dest.with_name(dest.name + ".part")
    t0 = time.monotonic()
    tstamp = now()
    # Only append a partial file when the server supports HTTP resume.
    for attempt in range(3):
        cmd = [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--connect-timeout",
            "20",
            "--max-time",
            str(timeout),
            "--speed-limit",
            "1000",
            "--speed-time",
            "75",
            "-w",
            "%{http_code}\t%{content_type}\t%{url_effective}",
            "-o",
            str(tmp),
        ]
        if tmp.exists() and tmp.stat().st_size:
            cmd += ["-C", "-"]
        r = subprocess.run(cmd + ["--", url], capture_output=True, text=True)
        if r.returncode == 0:
            break
        if r.returncode in (33, 36) or r.stdout.startswith("416"):
            tmp.unlink(missing_ok=True)
        elif r.stdout.startswith(("401", "403", "404", "410", "451")):
            break
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:250] + " " + url)
    with tmp.open("rb") as f:
        header = f.read(4096).lstrip(b"\xef\xbb\xbf \t\n\r")
        if not header:
            raise ValueError("empty " + url)
        kind = dest.suffix.lower()
        if kind not in [".html", ".htm"] and (
            header.startswith(b"<html") or header.lower().startswith(b"<!doctype html")
        ):
            tmp.unlink()
            raise ValueError("HTML instead of data " + url)
        if kind == ".zip" and not zipfile.is_zipfile(tmp):
            raise ValueError("not ZIP " + url)
        if kind == ".json" and header[:1] not in [b"{", b"["]:
            raise ValueError("not JSON " + url)
        if kind == ".pdf" and b"%PDF-" not in header:
            raise ValueError("not PDF " + url)
        f.seek(0)
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    length = tmp.stat().st_size
    info = dict(
        meta or {},
        url=url,
        filename=dest.name,
        started=tstamp,
        extracted_at=now(),
        bytes=length,
        sha256=sha,
        seconds=round(time.monotonic() - t0, 2),
        size_reported=size,
        warning="size mismatch" if size and size != length else "",
        http=r.stdout,
    )
    tmp.replace(dest)
    receipt.write_text(json.dumps(info, ensure_ascii=False, indent=2))
    return info


def harvest(root, which, workers=3):
    root = Path(root)
    tasks = []
    for group in which:
        catalogue = root / (group + ".json")
        if not catalogue.exists():
            fetch(CK + CAT[group], catalogue, meta={"dataset": group, "format": "CKAN"})
        pack = json.loads(catalogue.read_text())["result"]
        print(
            group,
            pack["title"],
            pack["metadata_modified"],
            pack["license_title"],
            len(pack["resources"]),
            flush=True,
        )
        names = Counter(unquote(urlparse(x["url"]).path.split("/")[-1]) for x in pack["resources"])
        for row in pack["resources"]:
            url = row["url"]
            fn = unquote(urlparse(url).path.split("/")[-1])
            fmt = row["format"].lower()
            if names[fn] > 1:
                fn = Path(fn).stem + "__" + row["id"] + Path(fn).suffix
            if group == "req" and fmt == "zip":
                fn = "JeuDonnees.zip"
            if not fn or fn in [".", ".."] or "/" in fn or not url.startswith("https://"):
                print("Review resource manually", row["name"], url, flush=True)
                continue
            if group != "seao" and fmt not in [
                "json",
                "csv",
                "zip",
                "pdf",
                "xml",
                "xlsx",
                "xls",
                "txt",
                "geojson",
            ]:
                print("Review format", fmt, url, flush=True)
                continue
            metadata = dict(
                dataset=group,
                resource_id=row["id"],
                name=row["name"],
                published=row["created"],
                updated=row["last_modified"],
                format=row["format"],
                license=pack["license_title"],
                license_url=pack.get("license_url"),
            )
            rank = (
                0
                if fmt == "pdf" or group == "rena"
                else 1
                if group == "req" or row["position"] in (0, 189, 429)
                else 2
                if "mensuel" in fn.lower() or fmt in ("xml", "zip")
                else 3
            )
            tasks.append((rank, url, root / group / fn, row["size"], metadata))
    errors = []

    def do(t):
        rank, url, dest, size, metadata = t
        try:
            a = fetch(url, dest, size=size, meta=metadata)
            if a.get("warning"):
                print(dest, a["warning"], flush=True)
        except Exception as e:
            errors.append((url, str(e)))
            print("ERROR", str(e), flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(do, sorted(tasks, key=lambda x: x[0])))
    print(now(), len(tasks) - len(errors), "ok", len(errors), "failed", flush=True)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("raw", type=Path)
    p.add_argument("groups", nargs="+", choices=CAT)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    harvest(a.raw, a.groups, a.workers)
