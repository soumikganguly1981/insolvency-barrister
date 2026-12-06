"""Find every case citation in a piece of text and check it against Find Case Law.

Status meanings:
  VERIFIED      - judgment found at The National Archives; compare the title with the name cited
  NOT FOUND     - neutral citation looks valid for a covered court but no judgment exists: treat as likely fake
  CHECK MANUALLY - older law report or court outside Find Case Law coverage; check BAILII / Westlaw / Lexis
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import requests

from .sources import TNA, UA, search_caselaw

NEUTRAL = re.compile(
    r"\[(?P<year>(?:19|20)\d{2})\]\s+"
    r"(?P<court>UKSC|UKPC|UKHL|EWCA\s+Civ|EWCA\s+Crim|EWHC|EWFC|EWCOP|UKUT|UKFTT|EAT|UKEAT|"
    r"CSIH|CSOH|HCJAC|NICA|NIQB|NICh|UKIPTrib|EWCC)\s+"
    r"(?P<num>\d+)"
    r"(?:\s*\((?P<div>[A-Za-z]+(?:\s[A-Za-z]+)?)\))?"
)
REPORT = re.compile(
    r"[\[(](?P<year>1[6-9]\d{2}|20\d{2})[\])]\s+(?:\d+\s+)?"
    r"(?P<series>AC|QB|KB|Ch|Fam|WLR|All\s?ER(?:\s\(Comm\))?|ICR|IRLR|Lloyd's\s?Rep|BCLC|BCC|P\s?&\s?CR|EGLR|HLR|Cr\s?App\s?R|"
    r"Bus\s?LR|FSR|RPC|EMLR|CLC|BLR|Con\s?LR|L\s?&\s?TR)\s+\d+"
)

EWHC_DIVS = {
    "admin": "admin", "ch": "ch", "kb": "kb", "qb": "qb", "fam": "fam", "comm": "comm",
    "tcc": "tcc", "ipec": "ipec", "pat": "pat", "costs": "costs", "scco": "scco",
    "admlty": "admlty", "mercantile": "mercantile",
}
UKUT_DIVS = {"iac": "iac", "lc": "lc", "tcc": "tcc", "aac": "aac"}
UKFTT_DIVS = {"tc": "tc", "grc": "grc"}
NOT_COVERED = {"UKHL", "CSIH", "CSOH", "HCJAC", "NICA", "NIQB", "NICh", "UKIPTrib", "UKEAT"}


@dataclass
class CitationCheck:
    cited_as: str
    context: str
    status: str
    found_title: str = ""
    url: str = ""
    note: str = ""


def tna_path(year: str, court: str, num: str, div: str | None) -> str | None:
    court = re.sub(r"\s+", " ", court)
    d = (div or "").lower().replace(" ", "")
    simple = {"UKSC": "uksc", "UKPC": "ukpc", "EWFC": "ewfc", "EWCOP": "ewcop", "EAT": "eat",
              "EWCA Civ": "ewca/civ", "EWCA Crim": "ewca/crim", "EWCC": "ewcc"}
    if court in simple:
        return f"{simple[court]}/{year}/{num}"
    if court == "EWHC" and d in EWHC_DIVS:
        return f"ewhc/{EWHC_DIVS[d]}/{year}/{num}"
    if court == "UKUT" and d in UKUT_DIVS:
        return f"ukut/{UKUT_DIVS[d]}/{year}/{num}"
    if court == "UKFTT" and d in UKFTT_DIVS:
        return f"ukftt/{UKFTT_DIVS[d]}/{year}/{num}"
    return None


def extract(text: str) -> list[tuple[str, str, re.Match, str]]:
    """Return (kind, citation, match, context) for each unique citation."""
    found, seen = [], set()
    for kind, rx in (("neutral", NEUTRAL), ("report", REPORT)):
        for m in rx.finditer(text):
            cite = re.sub(r"\s+", " ", m.group(0)).strip()
            if cite in seen:
                continue
            seen.add(cite)
            line_start = text.rfind("\n", 0, m.start()) + 1
            ctx = text[max(line_start, m.start() - 90) : m.end() + 15].replace("\n", " ").strip()
            found.append((kind, cite, m, ctx))
    return found


def _page_title(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    return re.sub(r"\s+", " ", m.group(1)).split(" - Find Case Law")[0].strip() if m else ""


def check_one(kind: str, cite: str, m: re.Match, ctx: str) -> CitationCheck:
    if kind == "report":
        return CitationCheck(cite, ctx, "CHECK MANUALLY",
                             note="Law-report citation: not freely verifiable. Check BAILII, Westlaw or Lexis.")
    year, court, num, div = m.group("year"), re.sub(r"\s+", " ", m.group("court")), m.group("num"), m.group("div")
    if court in NOT_COVERED or int(year) < 2001:
        return CitationCheck(cite, ctx, "CHECK MANUALLY",
                             note="Court/year outside Find Case Law coverage. Check BAILII (bailii.org).")
    path = tna_path(year, court, num, div)
    if path:
        url = f"{TNA}/{path}"
        try:
            r = requests.get(url, headers=UA, timeout=20)
            if r.status_code == 200:
                return CitationCheck(cite, ctx, "VERIFIED", _page_title(r.text), url,
                                     "Judgment exists. Check the title matches the case name cited.")
            if r.status_code == 404:
                return CitationCheck(cite, ctx, "NOT FOUND", url=url,
                                     note="No judgment at this citation. Likely wrong or invented.")
        except Exception as e:
            return CitationCheck(cite, ctx, "CHECK MANUALLY", note=f"Lookup failed: {e}")
    # Fallback: text search for the citation
    try:
        hits = search_caselaw(f'"{cite}"', 3)
        for h in hits:
            if cite.replace(" ", "").lower() in h.citation.replace(" ", "").lower():
                return CitationCheck(cite, ctx, "VERIFIED", h.title, h.url,
                                     "Found by search. Check the title matches the case name cited.")
        return CitationCheck(cite, ctx, "CHECK MANUALLY",
                             note="Not found by search. Could be unreported, outside coverage, or invented.")
    except Exception as e:
        return CitationCheck(cite, ctx, "CHECK MANUALLY", note=f"Lookup failed: {e}")


def check_citations(*texts: str) -> list[CitationCheck]:
    combined = "\n".join(t for t in texts if t)
    return [check_one(*item) for item in extract(combined)]
