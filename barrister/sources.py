"""Free UK legal sources:
- legislation.gov.uk (statutes and SIs, current revised text)
- The National Archives "Find Case Law" (judgments from ~2001 onwards)
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import quote_plus

import requests

UA = {"User-Agent": "personal-barrister-app/1.0 (private research tool)"}
TIMEOUT = 20
LEG = "https://www.legislation.gov.uk"
TNA = "https://caselaw.nationalarchives.gov.uk"


@dataclass
class Source:
    kind: str          # "legislation" or "case"
    title: str
    citation: str
    url: str
    text: str = ""

    def as_prompt(self, max_chars: int = 4000) -> str:
        body = self.text[:max_chars] + ("…" if len(self.text) > max_chars else "")
        return f"[{self.kind.upper()}] {self.title} — {self.citation}\nURL: {self.url}\n{body}".strip()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- case law
def parse_caselaw_feed(xml_text: str) -> list[Source]:
    out = []
    root = ET.fromstring(xml_text)
    for entry in root:
        if _local(entry.tag) != "entry":
            continue
        title, url, cite, summary = "", "", "", ""
        for el in entry:
            name = _local(el.tag)
            if name == "title":
                title = _clean(el.text or "")
            elif name == "link" and el.get("rel", "alternate") == "alternate" and not url:
                url = el.get("href", "")
            elif name == "identifier" and (el.get("type") or "").lower() in ("ukncn", "ncn") and not cite:
                cite = _clean(el.text or "")
            elif name in ("summary", "content"):
                summary = _clean("".join(el.itertext()))
        if title:
            out.append(Source("case", title, cite or "(neutral citation not given)", url, summary))
    return out


def search_caselaw(query: str, limit: int = 5) -> list[Source]:
    r = requests.get(
        f"{TNA}/atom.xml",
        params={"query": query, "per_page": limit, "order": "-relevance"},
        headers=UA,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return parse_caselaw_feed(r.text)[:limit]


def fetch_judgment_text(url: str, max_chars: int = 6000) -> str:
    """Fetch a judgment's XML and return its opening text (headnote/intro)."""
    if not url:
        return ""
    try:
        r = requests.get(url.rstrip("/") + "/data.xml", headers=UA, timeout=TIMEOUT)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        return _clean(" ".join(root.itertext()))[:max_chars]
    except Exception:
        return ""


# ------------------------------------------------------------- legislation
KNOWN_LEGISLATION = {
    "insolvencyact1986": ("ukpga/1986/45", "Insolvency Act 1986"),
    "insolvencyenglandandwalesrules2016": ("uksi/2016/1024", "Insolvency (England and Wales) Rules 2016"),
    "companydirectorsdisqualificationact1986": ("ukpga/1986/46", "Company Directors Disqualification Act 1986"),
    "companiesact2006": ("ukpga/2006/46", "Companies Act 2006"),
    "corporateinsolvencyandgovernanceact2020": ("ukpga/2020/12", "Corporate Insolvency and Governance Act 2020"),
    "enterpriseact2002": ("ukpga/2002/40", "Enterprise Act 2002"),
    "limitationact1980": ("ukpga/1980/58", "Limitation Act 1980"),
    "bankruptcyscotlandact2016": ("asp/2016/21", "Bankruptcy (Scotland) Act 2016"),
}


def search_legislation(title: str) -> tuple[str, str] | None:
    """Return (path, title) for the best match, e.g. ('ukpga/1986/45', 'Insolvency Act 1986')."""
    known = KNOWN_LEGISLATION.get(re.sub(r"\W+", "", title.lower()))
    if known:
        return known
    year = re.search(r"(\d{4})", title)
    params = {"title": re.sub(r"\s*\d{4}\s*$", "", title).strip()}
    if year:
        params["year"] = year.group(1)
    for scope in ("primary", "secondary"):
        try:
            r = requests.get(f"{LEG}/{scope}/data.feed", params=params, headers=UA, timeout=TIMEOUT)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
        except Exception:
            continue
        for entry in root:
            if _local(entry.tag) != "entry":
                continue
            eid, etitle = "", ""
            for el in entry:
                n = _local(el.tag)
                if n == "id":
                    eid = el.text or ""
                elif n == "title":
                    etitle = _clean(el.text or "")
            m = re.search(r"legislation\.gov\.uk/(?:id/)?([a-z]+/\d{4}/\d+)", eid)
            if m:
                return m.group(1), etitle
    return None


def provision_paths(path: str, provision: str) -> list[str]:
    """Turn '214', 'Sch B1 para 14', 'r10.5', 'A1' into legislation.gov.uk URL paths to try."""
    p = str(provision).strip()
    m = re.match(r"(?i)sch(?:edule)?\.?\s*([A-Z0-9]+)\s*(?:para(?:graph)?\.?\s*([A-Z0-9]+))?", p)
    if m:
        sch, para = m.group(1).upper(), m.group(2)
        return [f"{path}/schedule/{sch}/paragraph/{para}" if para else f"{path}/schedule/{sch}"]
    m = re.match(r"(?i)(?:r|rule)\.?\s*([\d.A-Z]+)", p)
    if m and "." in m.group(1):
        return [f"{path}/rule/{m.group(1)}"]
    num = re.sub(r"(?i)^(s|section|reg|regulation|art|article)\.?\s*", "", p)
    return [f"{path}/{kind}/{quote_plus(num)}" for kind in ("section", "regulation", "article", "rule")]


def fetch_section(path: str, provision: str, max_chars: int = 5000) -> tuple[str, str]:
    """Return (text, url) for a provision, or ('', '') if not found."""
    for p in provision_paths(path, provision):
        try:
            r = requests.get(f"{LEG}/{p}/data.xml", headers=UA, timeout=TIMEOUT)
            if r.status_code == 200:
                root = ET.fromstring(r.content)
                body = [el for el in root if _local(el.tag) in ("Primary", "Secondary", "Body")]
                text = " ".join(" ".join(b.itertext()) for b in body) or " ".join(root.itertext())
                return _clean(text)[:max_chars], f"{LEG}/{p}"
        except Exception:
            continue
    return "", ""


def fetch_web_text(title: str, url: str, max_chars: int = 15000) -> Source | None:
    try:
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        r.raise_for_status()
        html = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", r.text)
        m = re.search(r"(?is)<main[^>]*>(.*?)</main>", html)
        text = re.sub(r"<[^>]+>", " ", m.group(1) if m else html)
        text = _clean(text.replace("&nbsp;", " ").replace("&amp;", "&"))
        return Source("rules", title, "", url, text[:max_chars]) if text else None
    except Exception:
        return None


# ---------------------------------------------------------------- gather
def gather_sources(brief: dict, max_cases_per_query: int = 3, log=print,
                   web_sources: list[tuple[str, str]] | None = None) -> list[Source]:
    sources: list[Source] = []
    seen = set()

    for title, url in web_sources or []:
        src = fetch_web_text(title, url)
        log(f"{'Fetched' if src else 'Could not fetch'} {title}")
        if src:
            sources.append(src)

    for item in merge_legislation(brief.get("legislation", []))[:8]:
        title = item.get("title", "")
        if not title:
            continue
        try:
            hit = search_legislation(title)
        except Exception as e:
            log(f"Legislation search failed for {title}: {e}")
            continue
        if not hit:
            log(f"Not found on legislation.gov.uk: {title}")
            continue
        path, real_title = hit
        log(f"Found {real_title}")
        for s in item.get("sections", [])[:12]:
            text, url = fetch_section(path, s)
            if text:
                sources.append(Source("legislation", real_title, s, url, text))
            else:
                log(f"  could not fetch {real_title} {s}")
        if not item.get("sections"):
            sources.append(Source("legislation", real_title, path, f"{LEG}/{path}/contents", ""))

    for q in brief.get("case_law_queries", [])[:6]:
        try:
            hits = search_caselaw(q, max_cases_per_query)
        except Exception as e:
            log(f"Case-law search failed for '{q}': {e}")
            continue
        for h in hits:
            if h.url in seen:
                continue
            seen.add(h.url)
            h.text = fetch_judgment_text(h.url) or h.text
            sources.append(h)
        log(f"Case-law search '{q}': {len(hits)} result(s)")

    return sources


def merge_legislation(items: list[dict]) -> list[dict]:
    """Combine duplicate statutes (e.g. preset + model-suggested) into one entry each."""
    merged: dict[str, dict] = {}
    for it in items:
        key = re.sub(r"\W+", "", (it.get("title") or "").lower())
        if not key:
            continue
        cur = merged.setdefault(key, {"title": it["title"], "sections": []})
        for s in it.get("sections", []):
            if s not in cur["sections"]:
                cur["sections"].append(s)
    return list(merged.values())


def sources_to_prompt(sources: list[Source]) -> str:
    if not sources:
        return "(No sources were retrieved. Every authority you cite must be tagged [UNVERIFIED].)"
    return "\n\n---\n\n".join(s.as_prompt() for s in sources)
