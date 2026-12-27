"""Deterministic blocking keys. None of the name keys establishes identity or control."""

import re
import unicodedata as ud
from functools import lru_cache


def normalize_neq(raw):
    if raw is None:
        return None
    val = re.sub(r"[\s.\-]", "", str(raw))
    return val if re.fullmatch("[0-9]{10}", val) and val != "0000000000" else None


@lru_cache(maxsize=250000)
def name_key(raw):
    if raw is None:
        return ""
    n = str(raw).casefold().replace("œ", "oe").replace("æ", "ae")
    n = "".join(c for c in ud.normalize("NFKD", n) if not ud.combining(c))
    n = re.sub(r"(?<=\w)[’'\x60´](?=\w)", "", n)
    n = n.replace("&", " et ")
    n = re.sub(r"(?<=\d)[- ](?=\d{4}\s+(?:quebec|qc|canada)\b)", "", n)
    n = re.sub(
        r"\bs\.?(?:\s*e\.?\s*n\.?\s*c\.?|\s*e\.?\s*c\.?)(?=\s|$)",
        lambda m: re.sub("[. ]", "", m.group()),
        n,
    )
    return " ".join(re.findall(r"[a-z0-9]+", n))


@lru_cache(maxsize=250000)
def loose_key(raw):
    n = name_key(raw)
    n = re.sub(r"\b(?:qc|que)\b", "quebec", n)
    n = re.sub(r"\band\b", "et", n)
    n = re.sub(r"\b(?:cie|compagnie|company)\b", "co", n)
    n = re.sub(r"\b(?:st|ste)\b", lambda m: "saint" if m[0] == "st" else "sainte", n)
    n = re.sub(
        r"(^|\s)(inc|incorporated|incorporee|corp|corporation|limitee|ltee|limited|ltd|senc|sec|llp|l l p|s a|llc)$",
        "",
        n,
    )
    return n.strip()


def consortium(raw):
    return bool(
        re.search(
            r"\b(consortium|joint venture|coentreprise|co entreprise|groupement|en coentreprise|en partenariat)\b",
            name_key(raw),
        )
        or re.search(r"\s[/+]\s|\binc\.?\s*[-/&+]\s*\w", str(raw), re.I)
    )


def address_key(raw):
    return " ".join(
        {
            "av": "avenue",
            "boul": "boulevard",
            "blvd": "boulevard",
            "ch": "chemin",
            "rte": "route",
            "suite": "bureau",
            "ouest": "o",
            "west": "o",
            "nord": "n",
            "est": "e",
            "sud": "s",
        }.get(w, w)
        for w in name_key(raw).split()
    )


def macros(db):
    db.execute(r"""
    CREATE OR REPLACE MACRO neq_id(v) AS
      CASE WHEN regexp_full_match(regexp_replace(v,'[\s.\-]','','g'),'[0-9]{10}')
        THEN nullif(regexp_replace(v,'[\s.\-]','','g'),'0000000000') END;
    CREATE OR REPLACE MACRO block_key(v) AS
      trim(regexp_replace(regexp_replace(replace(replace(replace(replace(replace(lower(strip_accents(v)),'œ','oe'),'æ','ae'),'&',' et '),'''',''),'’',''),
        '([0-9]{4})[- ]([0-9]{4}) (quebec|qc|canada)\b','\1\2 \3','g'),'[^a-z0-9]+',' ','g'));
    """)
