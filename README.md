# ⚖️ Insolvency Barrister

A personal second-opinion tool for UK insolvency and restructuring matters. Claude and GPT each
write an independent counsel's opinion, cross-examine each other, and a "Head of Chambers"
writes one final advice note. Every case citation is checked against The National Archives.

> **This is a research aid, not legal advice.** Use it to understand your position and prepare
> for a solicitor, barrister or licensed insolvency practitioner. Check every deadline yourself.

## How it works

1. **Clerk (intake)**: extracts parties, amounts, key dates, procedure stage and legal questions.
2. **Sources**: pulls current text of the core provisions for your matter type from
   legislation.gov.uk (Insolvency Act 1986, Insolvency Rules 2016, CDDA 1986, CA 2006 Part 26A),
   plus relevant judgments from The National Archives' Find Case Law.
3. **Two opinions**: Claude (Counsel A) and GPT (Counsel B) write in parallel.
4. **Cross-examination**: each critiques the other's opinion.
5. **Final advice note**: includes a disagreement table, deadline table and a
   "verify before relying" list.
6. **Citation check**: ✅ verified · ❌ not found (likely invented) · ⚠️ check by hand.

## Two modes

**Advice on a matter**: the default, described above.

**Challenge a decision (appeal / review)**: upload the judgment, approved transcript or sealed order,
enter the decision date and who decided it, and you get:
- A **deadline countdown** for the appellant's notice (default 21 days under CPR 52.12 unless the
  judge set a different period; weekends rolled forward; check bank holidays and your sealed order).
- Analysis of the appeal route, whether permission is needed and who can grant it.
- Each potential ground classed as error of law / error of principle / unsupportable finding /
  discretion / procedural irregularity, tied to judgment paragraph numbers, with a frank
  "real prospect?" rating, plus grounds to drop.
- **Alternatives to appealing**: review or rescission (e.g. IA 1986 s375 in bankruptcy), setting aside,
  annulment, fresh application, and whether you need a stay urgently.
- **Draft grounds of appeal** and a **skeleton argument outline**.
- A **Judgment check**: every quotation from the judgment is matched word for word, and paragraph
  references beyond the end of the judgment are flagged.

Scanned orders and judgments are transcribed by Claude (toggle in the sidebar).

### Matter types
Statutory demands · Winding-up petitions · Bankruptcy · Director exposure (s212/213/214, CDDA) ·
Antecedent transactions (s238/239/423) · Corporate rescue (Part A1 moratorium, administration, CVA,
restructuring plan) · Personal options (IVA, DRO) · Creditor recovery · Other.
Edit `barrister/insolvency.py` to change which provisions each type retrieves.

## Setup (about 5 minutes)

```bash
git clone <your-private-repo-url> insolvency-barrister
cd insolvency-barrister
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # then add your keys
streamlit run app.py
```

Get keys at console.anthropic.com and platform.openai.com. Change the models in
`secrets.toml` or the sidebar (default: `claude-opus-5-5` and `gpt-5`; use whatever current
OpenAI model your account has).

## Privacy

- Run it **locally**. If you put it on GitHub, make the repo **private**. `.gitignore` already
  excludes `secrets.toml`.
- Your documents go to Anthropic and OpenAI via their APIs. Check each provider's API
  data-retention terms.
- Use **"Redact these names"** in the sidebar: names become Party A, Party B… before
  anything is sent, and are restored only on your screen.
- Don't deploy to Streamlit Community Cloud unless you restrict viewers. Apps there can be public.

## Limits to know

- The appeal deadline shown is a starting point. Always check the sealed order and CPR Part 52 /
  Insolvency Rules Part 12, and file early. If time has passed, an extension is possible but not
  guaranteed.
- The Judgment check confirms that quotes and paragraph numbers exist, not that they support the
  argument. Read every cited paragraph yourself.

- Find Case Law covers judgments from about 2001. Older or law-report-only cases (e.g. BCLC)
  show ⚠️ and need checking on BAILII, Westlaw or Lexis.
- legislation.gov.uk text is the **current revised** version. If your facts predate an
  amendment, check the version in force at the time.
- Scotland and Northern Ireland have different insolvency regimes. The app flags this,
  but its preset provisions are for England and Wales.
- Cost: a full run (two opinions, two reviews, synthesis) on a 20-page bundle is typically
  well under a few pounds. Switch off cross-examination to roughly halve it.

## Tests

```bash
pytest -q    # offline, no keys needed
```
