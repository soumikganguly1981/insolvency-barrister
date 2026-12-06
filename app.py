"""Insolvency Barrister — a personal second-opinion tool.

Run:  streamlit run app.py
"""
from __future__ import annotations

import os
from datetime import date, datetime

import streamlit as st

from barrister.appeals import DECISION_MAKERS, appeal_deadlines
from barrister.docs import build_redactor, read_upload
from barrister.insolvency import JURISDICTIONS, MATTER_TYPES
from barrister.llm import LLM
from barrister.pipeline import run

st.set_page_config(page_title="Insolvency Barrister", page_icon="⚖️", layout="wide")


def secret(name: str, default: str = "") -> str:
    try:
        return st.secrets.get(name, os.environ.get(name, default))
    except Exception:
        return os.environ.get(name, default)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Settings")
    anthropic_key = secret("ANTHROPIC_API_KEY") or st.text_input("Anthropic API key", type="password")
    openai_key = secret("OPENAI_API_KEY") or st.text_input("OpenAI API key", type="password")
    claude_model = st.text_input("Claude model", secret("CLAUDE_MODEL", "claude-opus-5-5"))
    gpt_model = st.text_input("OpenAI model", secret("OPENAI_MODEL", "gpt-5"))

    st.divider()
    mode = st.radio("What do you need?", ["advice", "appeal"],
                    format_func=lambda m: "Advice on a matter" if m == "advice" else "Challenge a decision (appeal / review)")
    jurisdiction = st.selectbox("Jurisdiction", JURISDICTIONS)
    matter = st.selectbox("Underlying matter type" if mode == "appeal" else "Matter type", list(MATTER_TYPES))
    with st.expander("Provisions always retrieved for this matter"):
        for item in MATTER_TYPES[matter]:
            st.caption(f"**{item['title']}**: " + ", ".join(item["sections"]))

    st.divider()
    use_sources = st.toggle("Retrieve UK legislation and case law", value=True)
    cross = st.toggle("Cross-examination round", value=True, help="Each model critiques the other. Doubles cost, catches most errors.")
    judge = st.radio("Head of Chambers (final synthesis)", ["claude", "gpt"], horizontal=True,
                     format_func=lambda x: "Claude" if x == "claude" else "GPT")
    read_scans = st.toggle("Read scanned PDFs with Claude", value=True,
                           help="Scanned orders and judgments are transcribed by Claude. Adds cost per page.")
    force_ocr = st.toggle("Always read PDFs as images", value=False,
                          help="Use if a PDF's text comes out garbled. Slower and costs more.")
    max_doc_chars = st.number_input("Max document characters sent", 10_000, 400_000, 150_000, 10_000)

    st.divider()
    redact_names = st.text_area(
        "Redact these names (comma-separated)",
        placeholder="e.g. John Smith, Acme Trading Ltd, HSBC",
        help="Replaced with Party A, Party B… before anything is sent to the APIs, and restored in the final note on your screen.",
    )

# ------------------------------------------------------------------ main
st.title("⚖️ Insolvency Barrister")
st.caption(
    "Two AI counsel (Claude and GPT) write independent opinions, cross-examine each other, "
    "and a Head of Chambers writes the final advice. Every case citation is checked against "
    "The National Archives. **A research aid, not legal advice. Check every deadline yourself.**"
)

appeal_facts, deadlines, judgment_files = "", [], []
if mode == "appeal":
    st.subheader("The decision you want to challenge")
    c1, c2 = st.columns(2)
    with c1:
        decision_date = st.date_input("Date of the decision (the hearing/hand-down date, not when you got the order)",
                                      value=date.today(), format="DD/MM/YYYY")
        decision_maker = st.selectbox("Who made it?", DECISION_MAKERS)
    with c2:
        directed = st.number_input("Did the judge set a period for appealing? (days, 0 = no / don't know)", 0, 365, 0)
        permission = st.selectbox("Permission to appeal at the hearing",
                                  ["Not asked for", "Asked for and refused", "Granted", "Don't know"])
    deadlines = appeal_deadlines(decision_date, directed or None)
    for d in deadlines:
        left = d.days_left()
        msg = f"**{d.step}: {d.due:%A %d %B %Y}** ({left} days {'left' if left >= 0 else 'AGO'})"
        (st.error if left <= 7 else st.warning if left <= 14 else st.info)(msg)
        st.caption(d.basis + " Confirm against your sealed order; the judge may have set a different period.")
    appeal_facts = (
        f"Decision date (per client): {decision_date:%d %B %Y}\nDecision-maker (per client): {decision_maker}\n"
        f"Period for appeal directed by judge (per client): {directed or 'none / unknown'} days\n"
        f"Permission to appeal at hearing: {permission}\n"
        + "\n".join(f"Computed deadline: {d.step} by {d.due:%d %B %Y} ({d.basis})" for d in deadlines)
    )
    judgment_files = st.file_uploader("Judgment / approved transcript / sealed order (PDF, Word, text)",
                                      type=["pdf", "docx", "txt", "md"], accept_multiple_files=True, key="judgment")

files = st.file_uploader("Other papers (witness statements, skeletons, demands, correspondence)" if mode == "appeal"
                         else "Upload papers (PDF, Word, text)",
                         type=["pdf", "docx", "txt", "md"], accept_multiple_files=True)
question = st.text_area(
    "What do you want advice on?",
    height=160,
    placeholder=("e.g. The ICC Judge refused to set aside the statutory demand even though we showed the debt was "
                 "disputed. I think she ignored our evidence about defective goods. Can I appeal, and what are my options?")
    if mode == "appeal" else
    ("e.g. My company received a statutory demand from a supplier for £38k. We dispute £20k of it "
     "because of defective goods. It was served on 1 December. What are our options and deadlines?"),
)

ready = question.strip() and anthropic_key and openai_key and (mode == "advice" or judgment_files)
go = st.button("Get advice", type="primary", disabled=not ready)
if not (anthropic_key and openai_key):
    st.info("Add both API keys in the sidebar (or in .streamlit/secrets.toml) to start.")
elif mode == "appeal" and not judgment_files:
    st.info("Upload the judgment, transcript or order you want to challenge.")

if go:
    mapping, redact, unredact = build_redactor(redact_names or "")
    llm = LLM(anthropic_key, openai_key, claude_model, gpt_model)
    ocr = llm.read_pdf if read_scans else None

    def read_all(uploads, label):
        out = []
        for f in uploads or []:
            try:
                with st.spinner(f"Reading {f.name}…"):
                    out.append(f"=== {label}: {f.name} ===\n{read_upload(f.name, f.getvalue(), ocr, force_ocr)}")
            except Exception as e:
                st.warning(f"Could not read {f.name}: {e}")
        return "\n\n".join(out)

    judgment_text = redact(read_all(judgment_files, "JUDGMENT / ORDER"))
    other_text = redact(read_all(files, "DOCUMENT"))
    # Judgment goes first so it survives truncation.
    doc_text = "\n\n".join(t for t in (judgment_text, other_text) if t)[: int(max_doc_chars)]
    q = redact(question)

    with st.status("Working…", expanded=True) as status:
        try:
            result = run(llm, q, doc_text, jurisdiction, matter, use_sources, cross, judge, log=st.write,
                         mode=mode, appeal_facts=appeal_facts, deadlines=deadlines, judgment_text=judgment_text)
            status.update(label="Advice ready", state="complete", expanded=False)
        except Exception as e:
            status.update(label="Something went wrong", state="error")
            st.exception(e)
            st.stop()

    st.session_state["result"] = result
    st.session_state["mapping"] = mapping
    st.session_state["unredact"] = unredact
    st.session_state["usage"] = {k: (v.input_tokens, v.output_tokens) for k, v in llm.usage.items()}
    st.session_state["meta"] = {"matter": matter, "jurisdiction": jurisdiction, "question": question,
                                "mode": mode, "when": datetime.now().strftime("%Y-%m-%d %H:%M")}

# ------------------------------------------------------------------ results
if "result" in st.session_state:
    res = st.session_state["result"]
    unredact = st.session_state["unredact"]
    meta = st.session_state["meta"]

    bad = [c for c in res.citations if c.status == "NOT FOUND"]
    manual = [c for c in res.citations if c.status == "CHECK MANUALLY"]
    jc = res.judgment_check
    if jc and (jc.bad_paragraph_refs or any(not q.found for q in jc.quotes)):
        st.error("Some judgment quotes or paragraph references could not be matched. See the Judgment check tab.")
    if bad:
        st.error(f"{len(bad)} citation(s) could not be found and may be invented. See the Citation check tab.")
    elif manual:
        st.warning(f"{len(manual)} citation(s) need checking by hand. See the Citation check tab.")

    tabs = st.tabs(["Final advice", "Counsel A (Claude)", "Counsel B (GPT)", "Cross-examination",
                    "Brief", "Sources", "Citation check", "Judgment check", "Usage"])

    with tabs[0]:
        final = unredact(res.final)
        st.markdown(final)
        report = (
            f"# {'Appeal advice' if meta['mode'] == 'appeal' else 'Advice note'} — {meta['matter']}\n\n*{meta['when']} · {meta['jurisdiction']} · "
            f"AI-generated research aid, not legal advice*\n\n## Question\n{meta['question']}\n\n{final}\n\n"
            "## Citation check\n" + "\n".join(
                f"- **{c.status}** {c.cited_as} {('— ' + c.found_title) if c.found_title else ''} {c.url}"
                for c in res.citations) + "\n"
        )
        st.download_button("Download advice (Markdown)", report, file_name=f"advice-{meta['when'][:10]}.md")

    with tabs[1]:
        st.markdown(unredact(res.opinion_claude))
    with tabs[2]:
        st.markdown(unredact(res.opinion_gpt))
    with tabs[3]:
        if res.review_claude_of_gpt:
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("Claude reviewing GPT")
                st.markdown(unredact(res.review_claude_of_gpt))
            with c2:
                st.subheader("GPT reviewing Claude")
                st.markdown(unredact(res.review_gpt_of_claude))
        else:
            st.info("Cross-examination was switched off.")
    with tabs[4]:
        st.json(res.brief)
        if st.session_state["mapping"]:
            st.caption("Redaction map (kept on your machine): " +
                       ", ".join(f"{v} = {k}" for k, v in st.session_state["mapping"].items()))
    with tabs[5]:
        if not res.sources:
            st.info("No sources retrieved.")
        for s in res.sources:
            with st.expander(f"{'📜' if s.kind == 'legislation' else '⚖️'} {s.title} — {s.citation}"):
                st.markdown(f"[Open source]({s.url})")
                st.write(s.text[:3000] or "(no text)")
    with tabs[6]:
        if not res.citations:
            st.info("No case citations found in the opinions.")
        icon = {"VERIFIED": "✅", "NOT FOUND": "❌", "CHECK MANUALLY": "⚠️"}
        for c in res.citations:
            st.markdown(f"{icon.get(c.status, '')} **{c.cited_as}** — {c.status}")
            st.caption(f"Cited as: …{unredact(c.context)}…")
            if c.found_title:
                st.caption(f"Found: {c.found_title} · {c.url}")
            st.caption(c.note)
    with tabs[7]:
        if not jc:
            st.info("Only used in 'Challenge a decision' mode.")
        else:
            st.write(f"Paragraphs detected in the judgment: **{jc.paragraphs_in_judgment or 'none detected'}**")
            if jc.bad_paragraph_refs:
                st.error("Paragraph references beyond the end of the judgment: " +
                         ", ".join(f"[{n}]" for n in jc.bad_paragraph_refs))
            elif jc.paragraphs_in_judgment:
                st.success("All paragraph references fall within the judgment.")
            st.caption("This checks that paragraph numbers exist, not that they say what the advice claims. "
                       "Open the judgment and read each cited paragraph.")
            for q in jc.quotes:
                st.markdown(f"{'✅' if q.found else '❌'} “{unredact(q.quote)[:300]}”")
            if not jc.quotes:
                st.caption("No long quotations from the judgment to check.")
    with tabs[8]:
        for who, (i, o) in st.session_state["usage"].items():
            st.metric(f"{who.upper()} tokens", f"{i:,} in / {o:,} out")
        st.caption("Check your provider dashboards for exact cost.")
