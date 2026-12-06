"""Insolvency specialisation: matter types and the core provisions always retrieved for each.

Sections are fetched live from legislation.gov.uk (current revised text), so nothing here is
treated as authoritative content - it only tells the app WHERE to look.
Format for provisions: "123" (section), "Sch B1 para 14" (schedule paragraph), "r10.5" (rule in an SI).
"""

IA86 = "Insolvency Act 1986"
RULES = "Insolvency (England and Wales) Rules 2016"
CDDA = "Company Directors Disqualification Act 1986"
CA06 = "Companies Act 2006"

MATTER_TYPES: dict[str, list[dict]] = {
    "Statutory demand (received or serving)": [
        {"title": IA86, "sections": ["123", "267", "268", "271"]},
        {"title": RULES, "sections": ["r7.3", "r10.1", "r10.4", "r10.5"]},
    ],
    "Winding-up petition / compulsory liquidation": [
        {"title": IA86, "sections": ["122", "123", "124", "127", "129"]},
        {"title": RULES, "sections": ["r7.5", "r7.10", "r7.14"]},
    ],
    "Bankruptcy (personal)": [
        {"title": IA86, "sections": ["264", "267", "268", "271", "281", "284", "306"]},
        {"title": RULES, "sections": ["r10.1", "r10.5", "r10.24"]},
    ],
    "Director exposure (wrongful/fraudulent trading, misfeasance, disqualification)": [
        {"title": IA86, "sections": ["212", "213", "214", "216", "217", "246ZA", "246ZB"]},
        {"title": CDDA, "sections": ["6", "10", "15A"]},
        {"title": CA06, "sections": ["172", "174"]},
    ],
    "Antecedent transactions (preferences, undervalues, s423)": [
        {"title": IA86, "sections": ["238", "239", "240", "241", "245", "339", "340", "341", "423", "424"]},
    ],
    "Corporate rescue (administration, CVA, moratorium, restructuring plan)": [
        {"title": IA86, "sections": ["A1", "A3", "1", "4", "6", "Sch B1 para 3", "Sch B1 para 14", "Sch B1 para 22", "Sch B1 para 43"]},
        {"title": CA06, "sections": ["901A", "901C", "901F", "901G"]},
    ],
    "Personal options (IVA, DRO, bankruptcy alternatives)": [
        {"title": IA86, "sections": ["252", "253", "256A", "260", "262", "251A", "251B"]},
    ],
    "Creditor recovering a debt from an insolvent party": [
        {"title": IA86, "sections": ["123", "127", "130", "175", "176ZA", "176A", "285", "Sch 6 para 15A"]},
        {"title": RULES, "sections": ["r14.3", "r14.4", "r14.25"]},
    ],
    "Other / not sure": [
        {"title": IA86, "sections": ["122", "123", "214", "238", "239"]},
    ],
}

JURISDICTIONS = [
    "England and Wales",
    "Scotland (note: personal insolvency is under the Bankruptcy (Scotland) Act 2016)",
    "Northern Ireland (note: Insolvency (Northern Ireland) Order 1989)",
]

COUNSEL_SPECIALISM = """You are a specialist insolvency and restructuring barrister (think Insolvency and Companies
List / Business and Property Courts). Work through, where relevant:
- Who the debtor is (individual, company, LLP, partnership) and which regime applies.
- Solvency: cash-flow and balance-sheet tests (IA 1986 s123), and how the evidence stands.
- Statutory demands: validity, service, whether the debt is genuinely disputed on substantial grounds,
  cross-claims/set-off, and the time limits for setting aside.
- Petitions: standing, the disputed-debt rule (a petition is not a debt-collection tool), s127 validation
  of dispositions, adjournment and the court's discretion.
- Office-holder claims: s212 misfeasance, s213/s214 (and s246ZA/ZB) trading claims and the relevant date,
  s238/s239/s240 relevant time and connected-person presumptions, s423, s216 re-use of names, CDDA exposure.
- Rescue routes: Part A1 moratorium, administration (purposes in Sch B1 para 3, moratorium), CVA, Part 26A
  restructuring plan; and for individuals IVA, DRO, bankruptcy and their consequences.
- Priority of claims: fixed/floating charges, prescribed part, preferential and secondary preferential (HMRC)
  claims, set-off (r14.24/14.25), retention of title.
- Personal guarantees, directors' loan accounts and HMRC exposure (including personal liability notices).
- Practical points: costs risk, the Insolvency Proceedings Practice Direction, the Gazette, credit-file impact,
  and when to involve a licensed insolvency practitioner.
Never state a specific day-count or monetary threshold unless it appears in SOURCES; otherwise tag it [CHECK]."""
