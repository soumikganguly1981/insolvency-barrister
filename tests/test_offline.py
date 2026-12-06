"""Offline tests (no network, no API keys). Run: pytest -q"""
from barrister.citations import extract, tna_path
from barrister.docs import build_redactor
from barrister.llm import parse_json
from barrister.sources import merge_legislation, parse_caselaw_feed, provision_paths


def test_neutral_citations_and_paths():
    text = ("See Re Hydrodam [1994] 2 BCLC 180 and BTI 2014 LLC v Sequana SA [2022] UKSC 25, "
            "also Re X Ltd [2023] EWHC 1234 (Ch) and Bloggs v Smith [2019] EWCA Civ 99.")
    cites = {c for _, c, _, _ in extract(text)}
    assert "[2022] UKSC 25" in cites
    assert "[2023] EWHC 1234 (Ch)" in cites
    assert "[2019] EWCA Civ 99" in cites
    assert any("BCLC" in c for c in cites)
    assert tna_path("2022", "UKSC", "25", None) == "uksc/2022/25"
    assert tna_path("2023", "EWHC", "1234", "Ch") == "ewhc/ch/2023/1234"
    assert tna_path("2019", "EWCA Civ", "99", None) == "ewca/civ/2019/99"


def test_provision_paths():
    p = "ukpga/1986/45"
    assert provision_paths(p, "Sch B1 para 14") == [f"{p}/schedule/B1/paragraph/14"]
    assert provision_paths("uksi/2016/1024", "r10.5") == ["uksi/2016/1024/rule/10.5"]
    assert provision_paths(p, "214")[0] == f"{p}/section/214"
    assert provision_paths(p, "s.246ZB")[0] == f"{p}/section/246ZB"


def test_merge_legislation():
    m = merge_legislation([
        {"title": "Insolvency Act 1986", "sections": ["123", "214"]},
        {"title": "insolvency act 1986", "sections": ["214", "239"]},
    ])
    assert len(m) == 1 and m[0]["sections"] == ["123", "214", "239"]


def test_feed_parse():
    xml = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:tna="https://caselaw.nationalarchives.gov.uk">
      <entry><title>BTI 2014 LLC v Sequana SA</title>
        <link rel="alternate" href="https://caselaw.nationalarchives.gov.uk/uksc/2022/25"/>
        <tna:identifier type="ukncn">[2022] UKSC 25</tna:identifier></entry></feed>"""
    out = parse_caselaw_feed(xml)
    assert out[0].citation == "[2022] UKSC 25" and out[0].url.endswith("uksc/2022/25")


def test_redaction_roundtrip():
    mapping, red, unred = build_redactor("John Smith, Acme Trading Ltd")
    s = "John Smith is a director of Acme Trading Ltd."
    r = red(s)
    assert "John" not in r and "Party" in r
    assert unred(r) == s


def test_parse_json():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Here you go: {"a": 2} thanks') == {"a": 2}


def test_known_legislation_no_network():
    from barrister.sources import search_legislation
    assert search_legislation("Insolvency Act 1986") == ("ukpga/1986/45", "Insolvency Act 1986")
    assert search_legislation("Insolvency (England and Wales) Rules 2016")[0] == "uksi/2016/1024"


# ---------------------------------------------------------------- appeals
from datetime import date

from barrister.appeals import appeal_deadlines, check_against_judgment, judgment_paragraph_count

JUDGMENT = """Approved Judgment
1. This is an application to set aside a statutory demand.
2. The applicant says the debt is disputed on substantial grounds.
3. I am not satisfied that the dispute about the quality of the goods is genuine or substantial.
4. The application is dismissed.
"""


def test_default_deadline_21_days_and_weekend_rollforward():
    d = appeal_deadlines(date(2026, 11, 2), None)[0]       # Mon 2 Nov + 21 = Mon 23 Nov
    assert d.due == date(2026, 11, 23)
    d = appeal_deadlines(date(2026, 11, 7), None)[0]       # Sat 7 Nov + 21 = Sat 28 Nov -> Mon 30 Nov
    assert d.due == date(2026, 11, 30)
    d = appeal_deadlines(date(2026, 11, 2), 14)[0]         # directed period
    assert d.due == date(2026, 11, 16)


def test_judgment_checks():
    assert judgment_paragraph_count(JUDGMENT) == 4
    note = ('At para 3 the judge said "I am not satisfied that the dispute about the quality of the goods '
            'is genuine or substantial" and at para 9 she said "the respondent was an entirely credible '
            'witness whose evidence I accept in full".')
    jc = check_against_judgment(note, JUDGMENT)
    assert jc.bad_paragraph_refs == [9]
    assert [q.found for q in jc.quotes] == [True, False]


def test_appeal_pipeline_with_fake_models(monkeypatch):
    from barrister import pipeline
    from barrister.llm import LLM
    monkeypatch.setattr(pipeline, "gather_sources", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "check_citations", lambda *a: [])
    seen = {}

    class Fake(LLM):
        def __post_init__(self): pass
        def claude(self, s, u, m=8000):
            seen.setdefault("prompts", []).append(u)
            if "clerk" in s:
                return '{"summary":"SD set-aside refused","legislation":[],"case_law_queries":[]}'
            return 'Judgment [3]: "I am not satisfied that the dispute about the quality of the goods is genuine or substantial".'
        def gpt(self, s, u, m=16000): return self.claude(s, u)

    dl = appeal_deadlines(date(2026, 11, 2), None)
    r = pipeline.run(Fake("a", "b"), "Can I appeal?", JUDGMENT, "England and Wales",
                     "Statutory demand (received or serving)", log=lambda *_: None,
                     mode="appeal", appeal_facts="Decision date 2 Nov", deadlines=dl, judgment_text=JUDGMENT)
    assert r.mode == "appeal" and r.judgment_check.quotes[0].found
    titles = [l["title"] for l in r.brief["legislation"]]
    assert "Insolvency (England and Wales) Rules 2016" in titles
    assert any("DRAFT GROUNDS OF APPEAL" in p for p in seen["prompts"])


def test_app_renders_both_modes():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception
    at.sidebar.radio[0].set_value("appeal").run()
    assert not at.exception
    assert any("appellant's notice" in e.value for e in [*at.info, *at.warning, *at.error])
