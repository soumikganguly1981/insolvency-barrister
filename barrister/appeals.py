"""Appeals / challenge-a-decision mode: prompts, deadline maths and judgment cross-checks."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

DECISION_MAKERS = [
    "District Judge (County Court)",
    "District Judge / Deputy DJ (High Court District Registry)",
    "ICC Judge (Insolvency and Companies List, London)",
    "Circuit Judge / Recorder",
    "High Court Judge (or Deputy High Court Judge)",
    "Court of Appeal",
    "Tribunal",
    "Not sure",
]

# Where appeal procedure lives. Fetched live; failures are logged, not fatal.
APPEAL_PROVISIONS = [
    {"title": "Insolvency Act 1986", "sections": ["375"]},
    {"title": "Insolvency (England and Wales) Rules 2016",
     "sections": ["r12.58", "r12.59", "r12.60", "r12.61", "r12.62", "Sch 10"]},
]
APPEAL_WEB_SOURCES = [
    ("CPR Part 52 - Appeals", "https://www.justice.gov.uk/courts/procedure-rules/civil/rules/part52"),
]


# ------------------------------------------------------------- deadlines
@dataclass
class Deadline:
    step: str
    due: date
    basis: str

    def days_left(self, today: date | None = None) -> int:
        return (self.due - (today or date.today())).days


def roll_forward(d: date) -> date:
    """If a deadline falls on a weekend, move to the next weekday (bank holidays: check yourself)."""
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def appeal_deadlines(decision_date: date, directed_days: int | None) -> list[Deadline]:
    days = directed_days if directed_days else 21
    basis = (f"Period directed by the lower court ({days} days)" if directed_days
             else "Default under CPR 52.12(2)(b): 21 days after the date of the decision, where the lower court gave no direction")
    raw = decision_date + timedelta(days=days)
    return [
        Deadline("File appellant's notice (with grounds) at the appeal court", roll_forward(raw),
                 basis + ". Weekend roll-forward applied; check bank holidays and court office closures (CPR 2.8)."),
    ]


# ------------------------------------------------------------- checks
def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s.lower())).strip()


def judgment_paragraph_count(judgment: str) -> int:
    """Highest paragraph number found in a judgment (lines starting '12.' or '[12]' or '12 ')."""
    nums = [int(n) for n in re.findall(r"(?m)^\s*\[?(\d{1,4})[.\]]?\s+[A-Z(“\"']", judgment)]
    # keep a plausible run: ignore outliers far above the median sequence
    nums = sorted(set(n for n in nums if n < 2000))
    best = 0
    for n in nums:
        if n <= best + 15:
            best = n
    return best


@dataclass
class QuoteCheck:
    quote: str
    found: bool


@dataclass
class JudgmentCheck:
    paragraphs_in_judgment: int = 0
    bad_paragraph_refs: list[int] = field(default_factory=list)
    quotes: list[QuoteCheck] = field(default_factory=list)


def check_against_judgment(note: str, judgment: str) -> JudgmentCheck:
    res = JudgmentCheck(paragraphs_in_judgment=judgment_paragraph_count(judgment))
    if res.paragraphs_in_judgment:
        refs = set()
        for m in re.finditer(r"(?i)\b(?:paras?\.?|paragraphs?)\s*\[?(\d+)\]?(?:\s*(?:-|–|to|and|,)\s*\[?(\d+)\]?)?", note):
            refs.update(int(g) for g in m.groups() if g)
        for m in re.finditer(r"(?i)judgment\s*(?:at\s*)?\[(\d+)\]", note):
            refs.add(int(m.group(1)))
        res.bad_paragraph_refs = sorted(r for r in refs if r > res.paragraphs_in_judgment)
    jn = _norm(judgment)
    for q in re.findall(r"[\"“]([^\"”]{40,600})[\"”]", note):
        if len(q.split()) >= 8:
            res.quotes.append(QuoteCheck(q.strip(), _norm(q) in jn))
    return res


# ------------------------------------------------------------- prompts
APPEAL_SPECIALISM = """You are advising on whether and how to CHALLENGE A COURT DECISION in an insolvency matter.
Remember:
- An appeal is a review, not a rehearing. An appeal succeeds only if the decision was WRONG (error of law,
  error of principle, a finding of fact no reasonable judge could make, or a discretion exercised outside the
  generous ambit allowed) or UNJUST because of a serious procedural or other irregularity.
- Appellate courts are very slow to interfere with findings of fact and case-management/discretionary decisions.
  Be honest about that.
- Permission to appeal is usually required; the test is a real (not fanciful) prospect of success or some other
  compelling reason. Identify who can grant it (the lower court at the hearing, or the appeal court).
- Identify the correct appeal route and destination court for this decision-maker. In insolvency proceedings
  check the Insolvency Rules 2016 and CPR Part 52 in SOURCES; if not in SOURCES, tag [CHECK].
- Always consider alternatives: the insolvency court's power to review, rescind or vary its own orders
  (e.g. IA 1986 s375 in bankruptcy), applications to set aside orders made in a party's absence, annulment,
  or a fresh application on new facts. Sometimes these beat an appeal.
- Fresh evidence on appeal is only admitted on strict conditions. Say so if the client's case depends on new evidence.
- An appeal does NOT automatically stay the order. Consider whether a stay is needed and urgent
  (e.g. to stop advertisement, distribution or a sale).
- Tie every point to specific judgment paragraph numbers, e.g. "Judgment [34]". Quote the judgment only
  word for word; never paraphrase inside quotation marks.
- Be candid about costs risk: an unsuccessful appellant usually pays the respondent's costs."""

APPEAL_INTAKE_USER = """Jurisdiction: {jurisdiction}. Underlying insolvency matter type: {area}.

DECISION DETAILS GIVEN BY CLIENT:
{appeal_facts}

CLIENT'S QUESTION:
{question}

JUDGMENT / ORDER / TRANSCRIPT AND OTHER PAPERS:
{documents}

Return JSON with exactly these keys:
{{
  "summary": "two or three sentence neutral summary of what was decided",
  "jurisdiction": "...",
  "area_of_law": "...",
  "decision_maker": "judge and court as shown in the papers",
  "decision_date": "as shown in the papers (YYYY-MM-DD if possible) or 'not stated'",
  "orders_made": ["each order made"],
  "permission_to_appeal": "granted / refused / not sought / not stated - with any reasons given",
  "time_for_appeal_directed": "any period the judge directed for filing an appellant's notice, or 'none stated'",
  "parties": ["who is who"],
  "key_findings": ["finding of fact or law - Judgment [para]"],
  "judge_reasoning": ["step in the reasoning - Judgment [para]"],
  "arguments_below": ["what each side argued below, if shown"],
  "possible_problems": ["anything that looks arguably wrong or unfair - Judgment [para]"],
  "missing_information": ["e.g. transcript, sealed order, skeletons used below"],
  "deadlines_to_check": ["..."],
  "case_law_queries": ["3-6 short search phrases for a UK case-law search engine"],
  "legislation": [{{"title": "...", "sections": ["..."]}}]
}}"""

APPEAL_COUNSEL_USER = """BRIEF (prepared by clerk):
{brief}

DECISION DETAILS AND COMPUTED DEADLINE:
{appeal_facts}

CLIENT'S QUESTION:
{question}

JUDGMENT / ORDER / TRANSCRIPT AND OTHER PAPERS:
{documents}

SOURCES:
{sources}

Write your Opinion on challenging the decision with these headings:
## 1. Summary: should the client challenge this decision, and how strong is it? (prospects as a % range, with reasons)
## 2. The decision and the route (who decided, which court hears an appeal, is permission needed, who to ask)
## 3. Deadlines (table: Step | Deadline | Source | Runs from) - put anything urgent at the top
## 4. Potential grounds of appeal
For each ground: Ground | Type (error of law / error of principle / unsupportable finding of fact /
discretion outside ambit / serious procedural irregularity) | Judgment paras | Argument | Authorities |
Respondent's likely answer | Real prospect? (Yes / Borderline / No)
## 5. Grounds NOT worth running, and why
## 6. Alternatives to appeal (review/rescission, set aside, annulment, fresh application, settlement)
## 7. Stay of the order: needed? how urgent?
## 8. Costs risk
## 9. Recommended next steps
## 10. Information still needed"""

APPEAL_CROSS_USER = """CLIENT'S QUESTION:
{question}

BRIEF:
{brief}

SOURCES:
{sources}

OPINION UNDER REVIEW:
{opinion}

Produce:
## Wrong appeal route, permission or deadline
## Grounds that are really disagreements with findings of fact or discretion (and would fail)
## Judgment paragraphs misread, misquoted or not checked
## Grounds or alternatives missed
## Suspect or unsupported citations
## Overstated prospects
## Points I agree with
## Overall verdict (Reliable / Partly reliable / Unreliable) and why"""

APPEAL_SYNTH_USER = """CLIENT'S QUESTION:
{question}

BRIEF:
{brief}

SOURCES:
{sources}

=== COUNSEL A OPINION ===
{opinion_a}

=== COUNSEL B OPINION ===
{opinion_b}

=== COUNSEL A's REVIEW OF B ===
{review_a_of_b}

=== COUNSEL B's REVIEW OF A ===
{review_b_of_a}

Write the final Advice Note with these headings:
## Bottom line (should you challenge, how, by when, realistic prospects)
## Urgent deadlines (table: Step | Deadline | Source | Runs from)
## Route and permission
## Grounds worth running (strongest first, each tied to Judgment paras)
## Grounds to drop
## Alternatives to an appeal
## Stay and costs
## Where counsel disagreed (table: Point | Counsel A | Counsel B | Final view)
## DRAFT GROUNDS OF APPEAL
(numbered, concise, in the form used on an appellant's notice: "The judge erred in law in ... (Judgment [x]-[y])")
## SKELETON ARGUMENT OUTLINE
(introduction; background with judgment refs; the law; argument per ground; relief sought)
## Verify before relying (every [UNVERIFIED] or [CHECK] item, plus judgment quotes to re-check)
## Overall confidence, and when to get a barrister (Direct Access barristers can be instructed without a solicitor)"""
