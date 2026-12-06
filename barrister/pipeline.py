"""The review pipeline: intake -> sources -> two opinions -> cross-examination -> synthesis -> checks.

Two modes:
  "advice" - advice on an insolvency matter
  "appeal" - challenging a court decision (appeal, review, set aside)
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import appeals as A
from . import prompts as P
from .citations import CitationCheck, check_citations
from .insolvency import COUNSEL_SPECIALISM, MATTER_TYPES
from .llm import LLM, parse_json
from .sources import Source, gather_sources, sources_to_prompt


@dataclass
class Result:
    mode: str = "advice"
    brief: dict = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    opinion_claude: str = ""
    opinion_gpt: str = ""
    review_claude_of_gpt: str = ""
    review_gpt_of_claude: str = ""
    final: str = ""
    citations: list[CitationCheck] = field(default_factory=list)
    deadlines: list[A.Deadline] = field(default_factory=list)
    judgment_check: A.JudgmentCheck | None = None


def run(
    llm: LLM,
    question: str,
    documents: str,
    jurisdiction: str,
    area: str,
    use_sources: bool = True,
    cross_examine: bool = True,
    judge: str = "claude",
    log=print,
    mode: str = "advice",
    appeal_facts: str = "",
    deadlines: list[A.Deadline] | None = None,
    judgment_text: str = "",
) -> Result:
    res = Result(mode=mode, deadlines=deadlines or [])
    docs = documents or "(No documents supplied.)"
    fmt = dict(jurisdiction=jurisdiction, area=area)
    is_appeal = mode == "appeal"

    log("Clerk is preparing the brief…")
    intake_user = (A.APPEAL_INTAKE_USER.format(question=question, documents=docs, appeal_facts=appeal_facts, **fmt)
                   if is_appeal else P.INTAKE_USER.format(question=question, documents=docs, **fmt))
    raw = llm.claude(P.INTAKE_SYSTEM, intake_user, 6000)
    try:
        res.brief = parse_json(raw)
    except Exception:
        res.brief = {"summary": raw, "case_law_queries": [], "legislation": []}

    presets = MATTER_TYPES.get(area, []) + (A.APPEAL_PROVISIONS if is_appeal else [])
    res.brief["legislation"] = presets + list(res.brief.get("legislation") or [])
    brief_txt = json.dumps(res.brief, indent=2, ensure_ascii=False)

    if use_sources:
        log("Searching legislation.gov.uk, procedure rules and Find Case Law…")
        res.sources = gather_sources(res.brief, log=log, web_sources=A.APPEAL_WEB_SOURCES if is_appeal else None)
        log(f"Retrieved {len(res.sources)} source(s).")
    src_txt = sources_to_prompt(res.sources)

    sys_c = P.COUNSEL_SYSTEM.format(specialism=COUNSEL_SPECIALISM, **fmt)
    if is_appeal:
        sys_c += "\n\n" + A.APPEAL_SPECIALISM
        user_c = A.APPEAL_COUNSEL_USER.format(brief=brief_txt, appeal_facts=appeal_facts, question=question,
                                              documents=docs, sources=src_txt)
    else:
        user_c = P.COUNSEL_USER.format(brief=brief_txt, question=question, documents=docs, sources=src_txt)

    log("Counsel A (Claude) and Counsel B (GPT) are writing opinions…")
    with ThreadPoolExecutor(2) as ex:
        fa = ex.submit(llm.claude, sys_c, user_c, 12000)
        fb = ex.submit(llm.gpt, sys_c, user_c, 20000)
        res.opinion_claude, res.opinion_gpt = fa.result(), fb.result()

    # Reviewers need the judgment too in appeal mode, to catch misreadings.
    review_sources = src_txt + (f"\n\n=== JUDGMENT AND PAPERS ===\n{docs}" if is_appeal else "")
    if cross_examine:
        log("Cross-examination: each counsel reviews the other's opinion…")
        sys_x = P.CROSS_SYSTEM.format(**fmt) + ("\n\n" + A.APPEAL_SPECIALISM if is_appeal else "")
        tmpl = A.APPEAL_CROSS_USER if is_appeal else P.CROSS_USER
        mk = lambda op: tmpl.format(question=question, brief=brief_txt, sources=review_sources, opinion=op)
        with ThreadPoolExecutor(2) as ex:
            fa = ex.submit(llm.claude, sys_x, mk(res.opinion_gpt))
            fb = ex.submit(llm.gpt, sys_x, mk(res.opinion_claude))
            res.review_claude_of_gpt, res.review_gpt_of_claude = fa.result(), fb.result()

    log(f"Head of Chambers ({'Claude' if judge == 'claude' else 'GPT'}) is writing the final advice…")
    synth_sys = P.SYNTH_SYSTEM.format(**fmt) + ("\n\n" + A.APPEAL_SPECIALISM if is_appeal else "")
    synth_tmpl = A.APPEAL_SYNTH_USER if is_appeal else P.SYNTH_USER
    res.final = llm.ask(
        judge,
        synth_sys,
        synth_tmpl.format(
            question=question, brief=brief_txt, sources=review_sources,
            opinion_a=res.opinion_claude, opinion_b=res.opinion_gpt,
            review_a_of_b=res.review_claude_of_gpt or "(skipped)",
            review_b_of_a=res.review_gpt_of_claude or "(skipped)",
        ),
        16000 if judge == "claude" else 24000,
    )

    log("Checking every case citation…")
    res.citations = check_citations(res.final, res.opinion_claude, res.opinion_gpt)
    if is_appeal and judgment_text:
        log("Checking quotes and paragraph references against the judgment…")
        res.judgment_check = A.check_against_judgment(res.final, judgment_text)
    log("Done.")
    return res
