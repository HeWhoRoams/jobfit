#!/usr/bin/env python3
"""Render a job-fit assessment (fit.json) into a Markdown report and an Excel workbook.

Usage:
    python build_fit_report.py fit.json --out-dir OUTPUT_DIR [--name job_fit]

Writes OUTPUT_DIR/<name>_report.md and OUTPUT_DIR/<name>_matrix.xlsx, and prints
the ranking. All scoring, years math, tiers and ranking happen here so that one
resume and five hundred resumes are judged by exactly the same logic.
The JSON format is documented in references/fit-json.md.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

STATUSES = ["Exceeds", "Met", "Partial", "Missing", "Unclear"]
ORDER = {"Exceeds": 0, "Met": 1, "Partial": 2, "Missing": 3, "Unclear": 4}
POINTS = {"Exceeds": 1.0, "Met": 1.0, "Partial": 0.5, "Missing": 0.0}
# Only traffic-light dots; Exceeds shares Met's green and Confirm has no dot.
ICON = {"Exceeds": "🟢 Exceeds", "Met": "🟢 Met", "Partial": "🟡 Partial",
        "Missing": "🔴 Missing", "Unclear": "Confirm"}
DEFAULT_WEIGHT = {"Required": 3, "Implied": 2, "Preferred": 1}
PRIORITY_RANK = {"Required": 0, "Implied": 1, "Preferred": 2}
TIER_VALUE = {"Strong": 4, "Good": 3, "Stretch": 2, "Not qualified": 1}
STRONG_AT, GOOD_AT = 0.75, 0.60


# ---------------------------------------------------------------- years math
def parse_date(s, is_end, today):
    s = str(s).strip().lower()
    if s in ("present", "current", "now", "today", ""):
        return today
    m = re.match(r"^(\d{4})(?:-(\d{1,2}))?", s)
    if not m:
        raise ValueError(f"unrecognised date: {s!r} (use YYYY, YYYY-MM or 'present')")
    y, mo = int(m.group(1)), m.group(2)
    # Year-only dates count from January, so '2018-2021' = 3.0 years and
    # back-to-back year-only roles don't double count their shared year.
    return dt.date(y, int(mo) if mo else 1, 1)


def union_years(intervals):
    """Total years covered by (start, end) date intervals, overlaps counted once."""
    iv = sorted((a, b) for a, b in intervals if b > a)
    total, cur_s, cur_e = 0, None, None
    for a, b in iv:
        if cur_e is None or a > cur_e:
            if cur_e is not None:
                total += (cur_e - cur_s).days
            cur_s, cur_e = a, b
        else:
            cur_e = max(cur_e, b)
    if cur_e is not None:
        total += (cur_e - cur_s).days
    return round(total / 365.25, 1)


def candidate_years(cand, req_ids_with_years, today):
    roles = cand.get("roles", [])
    spans = []
    for r in roles:
        spans.append((parse_date(r["start"], False, today), parse_date(r.get("end", "present"), True, today), r))
    total = union_years([(a, b) for a, b, _ in spans])
    relevant = union_years([(a, b) for a, b, r in spans if r.get("relevant") or r.get("relevant_to")])
    per_req = {}
    for rid, paths in req_ids_with_years.items():
        res = []
        for path in paths:
            tag = f"{rid}:{path['id']}" if path["id"] else rid
            sel = [(a, b, r) for a, b, r in spans
                   if tag in r.get("relevant_to", []) or rid in r.get("relevant_to", [])]
            res.append((path, union_years([(a, b) for a, b, _ in sel]),
                        [f"{r.get('title', '')} @ {r.get('org', '')}".strip(" @") for _, _, r in sel]))
        per_req[rid] = res
    return total, relevant, per_req


# ---------------------------------------------------------------- scoring
def assess(data, today):
    reqs = data["requirements"]
    for r in reqs:
        r.setdefault("priority", "Required")
        r.setdefault("must_have", False)
        r.setdefault("weight", DEFAULT_WEIGHT.get(r["priority"], 2))
        r.setdefault("label", r["text"][:40])
    year_reqs = {}
    for r in reqs:
        if r.get("paths"):
            year_reqs[r["id"]] = [{"id": p["id"], "min_years": p["min_years"], "label": p.get("label", p["id"]),
                                   "qualifier": p.get("qualifier") or r.get("qualifier")} for p in r["paths"]]
        elif r.get("min_years"):
            year_reqs[r["id"]] = [{"id": "", "min_years": r["min_years"], "label": "", "qualifier": r.get("qualifier")}]
    warnings = []
    for c in data["candidates"]:
        c.setdefault("assessments", {})
        total, relevant, per_req = candidate_years(c, year_reqs, today)
        c["_total_years"], c["_relevant_years"] = total, relevant
        for r in reqs:
            a = c["assessments"].setdefault(r["id"], {})
            if r["id"] in year_reqs and not a.get("override"):
                best = None
                for path, yrs, roles in per_req[r["id"]]:
                    need = path["min_years"]
                    st = ("Exceeds" if yrs >= need * 1.5 else "Met" if yrs >= need
                          else "Partial" if yrs >= need / 2 else "Missing")
                    note = (f"{yrs} yrs {('as ' + path['label'] + ' ') if path['label'] else ''}relevant vs {need} required"
                            + (f" ({'; '.join(roles)})" if roles else ""))
                    gap = f"Short by {round(need - yrs, 1)} yrs" if yrs < need else ""
                    if path["qualifier"] and st != "Missing":
                        q = a.get("qualifier_status")
                        if q not in STATUSES[:4]:
                            warnings.append(f"{c['name']} {r['id']}: path needs qualifier_status for "
                                            f"{path['qualifier']!r}; treated as Met")
                            q = "Met"
                        if ORDER[q] > ORDER[st]:
                            st = q
                            note += f"; '{path['qualifier']}' only {q}"
                            gap = gap or f"Not fully shown: {path['qualifier']}"
                    if best is None or ORDER[st] < ORDER[best[0]]:
                        best = (st, note, gap)
                derived, note, gap = best
                if a.get("status") and a["status"] != derived:
                    warnings.append(f"{c['name']} {r['id']}: status {a['status']} replaced by computed {derived} "
                                    f"(set \"override\": \"reason\" to keep yours)")
                a["status"] = derived
                a["evidence"] = note + (f". {a['evidence']}" if a.get("evidence") else "")
                if derived in ("Partial", "Missing") and not a.get("gap"):
                    a["gap"] = gap or "Below the years required"
            if a.get("status") not in STATUSES:
                warnings.append(f"{c['name']} {r['id']}: missing/invalid status {a.get('status')!r}; set to Missing")
                a["status"] = "Missing"
                a.setdefault("evidence", "No evidence found")
        earned = possible = 0.0
        must_missing = must_partial = exceeds = 0
        for r in reqs:
            s = c["assessments"][r["id"]]["status"]
            if s != "Unclear":
                possible += r["weight"]
                earned += r["weight"] * POINTS[s]
            exceeds += s == "Exceeds"
            if r["must_have"]:
                must_missing += s == "Missing"
                must_partial += s == "Partial"
        match = earned / possible if possible else 0.0
        if must_missing:
            tier = "Not qualified"
        elif must_partial == 0 and match >= STRONG_AT:
            tier = "Strong"
        elif match >= GOOD_AT:
            tier = "Good"
        else:
            tier = "Stretch"
        must_total = sum(r["must_have"] for r in reqs)
        must_met = sum(1 for r in reqs if r["must_have"]
                       and c["assessments"][r["id"]]["status"] in ("Met", "Exceeds"))
        must_unclear = sum(1 for r in reqs if r["must_have"] and c["assessments"][r["id"]]["status"] == "Unclear")
        c.update(_must_unclear=must_unclear, _match=match, _tier=tier, _exceeds=exceeds, _must_missing=must_missing,
                 _must_partial=must_partial, _must_met=must_met, _must_total=must_total,
                 _key=TIER_VALUE[tier] * 1000 + round(match * 100, 1) + exceeds * 0.01)
    data["candidates"].sort(key=lambda c: (-c["_key"], -c["_relevant_years"]))
    for i, c in enumerate(data["candidates"], 1):
        c["_rank"] = i
    return warnings


def gap_order(r, a):
    s = a["status"]
    if s == "Unclear":
        return (3, 0, PRIORITY_RANK.get(r["priority"], 1), -r["weight"])
    return (0 if r["must_have"] else 1, 0 if s == "Missing" else 1,
            PRIORITY_RANK.get(r["priority"], 1), -r["weight"])


def gaps(data, c):
    out = [(r, c["assessments"][r["id"]]) for r in data["requirements"]
           if c["assessments"][r["id"]]["status"] in ("Missing", "Partial", "Unclear")]
    return sorted(out, key=lambda x: gap_order(*x))


def must_str(c):
    return f"{c['_must_met']}/{c['_must_total']}" + (f" (+{c['_must_unclear']} to confirm)" if c["_must_unclear"] else "")


def pct(x):
    return f"{round(x * 100)}%"


def cell(s):
    return str(s or "").replace("|", "/").replace("\n", " ")


def req_tag(r):
    t = r["priority"]
    if r["must_have"]:
        t = "**Must-have**"
    return t


# ---------------------------------------------------------------- markdown
def render_md(data):
    reqs, cands = data["requirements"], data["candidates"]
    title = data.get("role", "Role") + (f" — {data['organization']}" if data.get("organization") else "")
    L = []
    hiring = data.get("audience", "hiring") == "hiring"
    L.append(f"# Job Fit {'Screen' if hiring else 'Report'}: {title}")
    L.append(f"*Assessed {data['_as_of']} against {len(reqs)} requirements from the posting"
             + (f" ({data['posting_source']})" if data.get("posting_source") else "") + ". "
             "Legend: 🟢 Met or Exceeds · 🟡 Partial · 🔴 Missing · Confirm = not knowable from a resume. "
             "Match % = weighted share of requirements met (Partial = half credit; Confirm items excluded).*")
    L.append("")
    if data.get("summary"):
        L += ["## Summary", data["summary"], ""]

    if hiring and not cands:
        L.append("## Requirements")
        L.append("No candidates scored yet. Score applicants in the workbook's Matrix tab (one column each); "
                 "the full definitions are in the appendix.")
        L.append("")
        L.append("| ID | Requirement | Type | Weight |")
        L.append("|---|---|---|---|")
        for r in reqs:
            L.append(f"| {r['id']} | {cell(r['text'])} | {req_tag(r)} | {r['weight']} |")
        L.append("")
    elif hiring:
        L.append("## Ranking")
        L.append("| Rank | Candidate | Tier | Match | Must-haves | Total yrs | Relevant yrs | Key gaps | Next step |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for c in cands:
            g = [r["label"] for r, a in gaps(data, c) if a["status"] != "Unclear"][:3]
            L.append(f"| {c['_rank']} | {cell(c['name'])} | {c['_tier']} | {pct(c['_match'])} | "
                     f"{must_str(c)} | {c['_total_years']} | {c['_relevant_years']} | "
                     f"{cell(', '.join(g) or '—')} | {cell(c.get('next_step', ''))} |")
        L.append("")
        L.append("## Requirements matrix")
        L.append("| ID | Requirement | Type | " + " | ".join(cell(c["name"]) for c in cands) + " |")
        L.append("|---|---|---|" + "---|" * len(cands))
        for r in reqs:
            L.append(f"| {r['id']} | {cell(r['label'])} | {req_tag(r)} | "
                     + " | ".join(ICON[c["assessments"][r["id"]]["status"]] for c in cands) + " |")
        L.append("")
        L.append("## Candidate detail")
        for c in cands:
            L.append(f"### {c['_rank']}. {c['name']} — {c['_tier']}, {pct(c['_match'])}")
            L.append(f"Must-haves {must_str(c)} · {c['_total_years']} yrs total · "
                     f"{c['_relevant_years']} yrs relevant")
            if c.get("headline"):
                L.append(f"\n{c['headline']}")
            meets = [r for r in reqs if c["assessments"][r["id"]]["status"] in ("Met", "Exceeds")]
            if meets:
                L.append("\n**Meets:** " + "; ".join(
                    (f"{r['label']} (exceeds)" if c["assessments"][r["id"]]["status"] == "Exceeds" else r["label"])
                    + f" — {cell(c['assessments'][r['id']].get('evidence'))}" for r in meets))
            gl = gaps(data, c)
            if gl:
                L.append("\n| Gap | Status | Evidence | What's missing |")
                L.append("|---|---|---|---|")
                for r, a in gl:
                    L.append(f"| {r['id']} {cell(r['label'])} ({req_tag(r)}) | {ICON[a['status']]} | "
                             f"{cell(a.get('evidence'))} | {cell(a.get('gap'))} |")
            if c.get("interview_questions"):
                L.append("\n**Interview questions:**")
                L += [f"- {q}" for q in c["interview_questions"]]
            L.append("")
    else:
        for c in cands:
            L.append("## Bottom line")
            L.append(f"**{c['_tier']} — {pct(c['_match'])} match.** Must-haves met: {must_str(c)}. "
                     f"Experience: {c['_total_years']} yrs total, {c['_relevant_years']} yrs relevant.")
            yr = [r for r in reqs if r.get("min_years") or r.get("paths")]
            for r in yr:
                L.append(f"- {r['label']}: {cell(c['assessments'][r['id']].get('evidence'))} → "
                         f"{ICON[c['assessments'][r['id']]['status']]}")
            if c.get("headline"):
                L.append(f"\n{c['headline']}")
            L.append("")
            gl = gaps(data, c)
            L.append(f"## What you're missing ({len([g for g in gl if g[1]['status'] != 'Unclear'])} gaps, most important first)")
            L.append("*Show it* = you likely have this but the resume doesn't prove it. "
                     "*Close it* = a real gap to address honestly. *Confirm it* = be ready to answer.")
            L.append("")
            L.append("| # | Requirement | Status | What the resume shows | What's missing | Do this |")
            L.append("|---|---|---|---|---|---|")
            for i, (r, a) in enumerate(gl, 1):
                act = f"**{a.get('action_type', '')}:** {a.get('action', '')}" if a.get("action_type") else cell(a.get("action"))
                L.append(f"| {i} | {cell(r['text'])} ({req_tag(r)}) | {ICON[a['status']]} | {cell(a.get('evidence'))} | "
                         f"{cell(a.get('gap'))} | {cell(act)} |")
            L.append("")
            if c.get("rewrites"):
                L.append("## Suggested rewrites")
                L.append("Only use these where they're true; fill in [brackets] with your real numbers.")
                L.append("")
                for w in c["rewrites"]:
                    L.append(f"**{w.get('requirement', '')}**")
                    L.append(f"- Before: {w['before']}")
                    L.append(f"- After: {w['after']}")
                    L.append("")
            meets = [r for r in reqs if c["assessments"][r["id"]]["status"] in ("Met", "Exceeds")]
            L.append(f"## What you already meet ({len(meets)})")
            L.append("| Requirement | Status | Evidence |")
            L.append("|---|---|---|")
            for r in meets:
                a = c["assessments"][r["id"]]
                L.append(f"| {cell(r['text'])} ({req_tag(r)}) | {ICON[a['status']]} | {cell(a.get('evidence'))} |")
            L.append("")
            if c.get("interview_questions"):
                L.append("## Questions to prepare for")
                L += [f"- {q}" for q in c["interview_questions"]]
                L.append("")

    L.append("## Appendix: the rubric")
    L.append("Must-haves decide eligibility (a Missing must-have = Not qualified). "
             f"Tiers: **Strong** = no must-have gaps and ≥ {pct(STRONG_AT)} · **Good** = ≥ {pct(GOOD_AT)} · "
             "**Stretch** = below that · **Not qualified** = a must-have is missing. "
             "Years requirements are computed from role dates (overlaps counted once; Met at the required "
             "years, Exceeds at 1.5×, Partial at half). Default weights: Required 3, Implied 2, Preferred 1.")
    L.append("")
    L.append("| ID | Requirement | Type | Weight | Counts as Met | Counts as Partial | From the posting |")
    L.append("|---|---|---|---|---|---|---|")
    for r in reqs:
        src = r.get("source", "") + (f" Equivalent: {r['equivalency']}" if r.get("equivalency") else "")
        L.append(f"| {r['id']} | {cell(r['text'])} | {req_tag(r)}{' (' + r['category'] + ')' if r.get('category') else ''} | "
                 f"{r['weight']} | {cell(r.get('met_looks_like'))} | {cell(r.get('partial_looks_like'))} | {cell(src)} |")
    if hiring:
        L.append("")
        L.append("*Fair use: score only job-related evidence. Name, age or graduation year, gender, ethnicity, "
                 "photos, family status, gaps or non-traditional paths in themselves, and school or employer "
                 "prestige are not criteria.*")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- excel
def render_xlsx(data, path):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter as CL
    from openpyxl.worksheet.datavalidation import DataValidation

    reqs, cands = data["requirements"], data["candidates"]
    HF, HFont = PatternFill("solid", fgColor="1F3864"), Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="BFBFBF")
    B = Border(left=thin, right=thin, top=thin, bottom=thin)
    WR = Alignment(wrap_text=True, vertical="top")
    fills = {"Exceeds": "9BC2E6", "Met": "C6EFCE", "Partial": "FFEB9C", "Missing": "FFC7CE", "Unclear": "E7E6E6",
             "Strong": "C6EFCE", "Good": "DDEBF7", "Stretch": "FFEB9C", "Not qualified": "FFC7CE"}

    def head(ws, row, values):
        for i, v in enumerate(values, 1):
            x = ws.cell(row=row, column=i, value=v)
            x.fill, x.font, x.border = HF, HFont, B
            x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")

    def colorize(ws, rng):
        for k, col in fills.items():
            ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{k}"'],
                                                          fill=PatternFill("solid", fgColor=col)))

    wb = Workbook()
    rk = wb.active
    rk.title = "Ranking"
    mx = wb.create_sheet("Matrix")
    ev = wb.create_sheet("Evidence")
    ru = wb.create_sheet("Rubric")

    # Matrix: requirement rows x candidate status columns, then per-candidate summary rows.
    # Extra blank "Applicant N" columns let reviewers keep scoring new applicants by hand.
    slots = data.get("_slots", 0)
    names = [c["name"] for c in cands] + [f"Applicant {len(cands) + k + 1}" for k in range(slots)]
    ncol = len(names)
    fixed = ["ID", "Requirement", "Category", "Priority", "Must-have", "Weight", "Min yrs"]
    head(mx, 1, fixed + names)
    mx.row_dimensions[1].height = 45
    first_c = len(fixed) + 1
    for k in range(len(cands), ncol):
        mx.cell(row=1, column=first_c + k).font = Font(bold=True, color="FFFF00")
    r0, n = 2, len(reqs)
    rl = r0 + n - 1
    for i, r in enumerate(reqs):
        row = r0 + i
        yrs = r.get("min_years") or " / ".join(f"{p['min_years']} ({p.get('label', p['id'])})" for p in r.get("paths", []))
        vals = [r["id"], r["text"], r.get("category", ""), r["priority"], "Yes" if r["must_have"] else "No",
                r["weight"], yrs or None]
        vals += [c["assessments"][r["id"]]["status"] for c in cands] + [None] * slots
        for j, v in enumerate(vals, 1):
            x = mx.cell(row=row, column=j, value=v)
            x.border, x.alignment = B, WR
        mx.cell(row=row, column=6).font = Font(color="0000FF")
    if ncol:
        last_c = first_c + ncol - 1
        dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
        mx.add_data_validation(dv)
        dv.add(f"{CL(first_c)}{r0}:{CL(last_c)}{rl}")
        colorize(mx, f"{CL(first_c)}{r0}:{CL(last_c)}{rl}")
    W, MH = f"$F${r0}:$F${rl}", f"$E${r0}:$E${rl}"
    labels = ["Points earned", "Points possible", "Match %", "Must-haves missing", "Must-haves partial",
              "Must-haves met", "Exceeds count", "Tier", "Rank key"]
    s0 = rl + 2
    for k, lab in enumerate(labels):
        mx.cell(row=s0 + k, column=2, value=lab).font = Font(bold=True)
    mx.cell(row=s0 + len(labels) + 1, column=2,
            value=f"Results appear once all {n} statuses in a column are filled in.").font = Font(italic=True)
    R = summary_rows = {lab: s0 + k for k, lab in enumerate(labels)}
    for j in range(ncol):
        col = CL(first_c + j)
        S = f"{col}{r0}:{col}{rl}"
        done = f"COUNTA({S})={n}"
        f = {
            "Points earned": f'=SUMPRODUCT({W},({S}="Met")+({S}="Exceeds")+0.5*({S}="Partial"))',
            "Points possible": f'=SUMPRODUCT({W},--({S}<>"Unclear"))',
            "Match %": (f'=IF(NOT({done}),"",IF({col}{R["Points possible"]}=0,0,'
                        f'{col}{R["Points earned"]}/{col}{R["Points possible"]}))'),
            "Must-haves missing": f'=COUNTIFS({MH},"Yes",{S},"Missing")',
            "Must-haves partial": f'=COUNTIFS({MH},"Yes",{S},"Partial")',
            "Must-haves met": f'=COUNTIFS({MH},"Yes",{S},"Met")+COUNTIFS({MH},"Yes",{S},"Exceeds")',
            "Exceeds count": f'=COUNTIF({S},"Exceeds")',
            "Tier": (f'=IF({col}{R["Match %"]}="","",IF({col}{R["Must-haves missing"]}>0,"Not qualified",'
                     f'IF(AND({col}{R["Must-haves partial"]}=0,{col}{R["Match %"]}>={STRONG_AT}),"Strong",'
                     f'IF({col}{R["Match %"]}>={GOOD_AT},"Good","Stretch"))))'),
            "Rank key": (f'=IF({col}{R["Tier"]}="","",IF({col}{R["Tier"]}="Strong",4,IF({col}{R["Tier"]}="Good",3,'
                         f'IF({col}{R["Tier"]}="Stretch",2,1)))*1000+ROUND({col}{R["Match %"]}*100,1)'
                         f'+{col}{R["Exceeds count"]}*0.01)'),
        }
        for lab, formula in f.items():
            x = mx.cell(row=R[lab], column=first_c + j, value=formula)
            x.border = B
            if lab == "Match %":
                x.number_format = "0%"
    if ncol:
        colorize(mx, f"{CL(first_c)}{R['Tier']}:{CL(first_c + ncol - 1)}{R['Tier']}")
    for col, w in zip("ABCDEFG", [6, 44, 14, 11, 10, 8, 10]):
        mx.column_dimensions[col].width = w
    for j in range(ncol):
        mx.column_dimensions[CL(first_c + j)].width = 15
    mx.freeze_panes = mx.cell(row=2, column=first_c)
    keyrow = (f"Matrix!${CL(first_c)}${R['Rank key']}:${CL(first_c + ncol - 1)}${R['Rank key']}"
              if ncol else None)

    # Ranking: one row per column of the Matrix, formulas pointing at its summary rows
    head(rk, 1, ["Rank", "Candidate", "Tier", "Match %", "Must-haves met", "Must-haves missing",
                 "Total yrs", "Relevant yrs", "Key gaps", "Next step"])
    must_total = sum(r["must_have"] for r in reqs)
    for j in range(ncol):
        row, col = 2 + j, CL(first_c + j)
        c = cands[j] if j < len(cands) else None
        key = f"Matrix!{col}{R['Rank key']}"
        if c:
            g = [f"{r['id']} {r['label']}" for r, a in gaps(data, c) if a["status"] != "Unclear"][:4]
            extra = [c["_total_years"], c["_relevant_years"], "; ".join(g), c.get("next_step", "")]
        else:
            extra = [None, None, None, None]
        vals = [f'=IF({key}="","",COUNTIF({keyrow},">"&{key})+1)', f"=Matrix!{col}1",
                f"=Matrix!{col}{R['Tier']}", f"=Matrix!{col}{R['Match %']}",
                f'=IF(Matrix!{col}{R["Tier"]}="","",Matrix!{col}{R["Must-haves met"]}&"/{must_total}")',
                f'=IF(Matrix!{col}{R["Tier"]}="","",Matrix!{col}{R["Must-haves missing"]})'] + extra
        for k, v in enumerate(vals, 1):
            x = rk.cell(row=row, column=k, value=v)
            x.border, x.alignment = B, WR
            if not c and k >= 7:
                x.font = Font(color="0000FF")
        rk.cell(row=row, column=4).number_format = "0%"
    if ncol:
        colorize(rk, f"C2:C{1 + ncol}")
    rk.cell(row=3 + ncol, column=2,
            value="Statuses live on the Matrix tab: change one (or fill in a blank Applicant column, renaming it in "
                  "row 1) and Tier, Match % and Rank update here. Sort by Rank to reorder.").font = Font(italic=True)
    for col, w in zip("ABCDEFGHIJ", [6, 24, 13, 9, 10, 10, 9, 10, 50, 40]):
        rk.column_dimensions[col].width = w
    rk.freeze_panes = "C2"

    # Evidence: long format, one row per candidate x requirement
    head(ev, 1, ["Candidate", "ID", "Requirement", "Type", "Status", "Evidence", "What's missing", "Action"])
    row = 2
    for c in cands:
        for r in reqs:
            a = c["assessments"][r["id"]]
            act = (f"{a.get('action_type')}: " if a.get("action_type") else "") + (a.get("action") or "")
            vals = [c["name"], r["id"], r["text"], "Must-have" if r["must_have"] else r["priority"],
                    a["status"], a.get("evidence", ""), a.get("gap", ""), act]
            for k, v in enumerate(vals, 1):
                x = ev.cell(row=row, column=k, value=v)
                x.border, x.alignment = B, WR
            row += 1
    colorize(ev, f"E2:E{max(row - 1, 2)}")
    for col, w in zip("ABCDEFGH", [20, 6, 40, 12, 10, 55, 35, 45]):
        ev.column_dimensions[col].width = w
    ev.freeze_panes = "C2"
    ev.auto_filter.ref = f"A1:H{max(row - 1, 1)}"

    # Rubric definitions
    head(ru, 1, ["ID", "Requirement", "Category", "Priority", "Must-have", "Weight", "Counts as Met",
                 "Counts as Partial", "From the posting", "Equivalency"])
    for i, r in enumerate(reqs):
        vals = [r["id"], r["text"], r.get("category", ""), r["priority"], "Yes" if r["must_have"] else "No",
                r["weight"], r.get("met_looks_like", ""), r.get("partial_looks_like", ""), r.get("source", ""),
                r.get("equivalency", "")]
        for k, v in enumerate(vals, 1):
            x = ru.cell(row=2 + i, column=k, value=v)
            x.border, x.alignment = B, WR
    nr = len(reqs) + 3
    for k, line in enumerate([
        "Status rules: Met = shown in work history at the level asked · Exceeds = clearly beyond it · "
        "Partial = shown below the level asked, adjacent, or only in a skills list/course/cert · "
        "Missing = no evidence · Unclear = not knowable from a resume (excluded from Match %).",
        f"Match % = SUM(weight × points) / SUM(weight of non-Unclear items); Exceeds/Met = 1, Partial = 0.5, Missing = 0.",
        f"Tier: Not qualified if any must-have Missing; Strong if no must-have Partial and Match ≥ {pct(STRONG_AT)}; "
        f"Good if Match ≥ {pct(GOOD_AT)}; otherwise Stretch."]):
        ru.cell(row=nr + k, column=2, value=line).alignment = WR
    for col, w in zip("ABCDEFGHIJ", [6, 40, 14, 11, 10, 8, 40, 40, 40, 30]):
        ru.column_dimensions[col].width = w
    wb.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fit_json")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--name", default="job_fit")
    ap.add_argument("--slots", type=int, default=None,
                    help="blank applicant columns to add to the workbook (default: 10 for hiring, 20 if no candidates, 0 for candidate view)")
    ap.add_argument("--as-of", help="date for 'present' (YYYY-MM-DD); default today")
    args = ap.parse_args()
    data = json.load(open(args.fit_json))
    today = dt.date.fromisoformat(args.as_of) if args.as_of else dt.date.today()
    data["_as_of"] = today.isoformat()
    data.setdefault("candidates", [])
    if args.slots is not None:
        data["_slots"] = args.slots
    elif data.get("audience", "hiring") != "hiring":
        data["_slots"] = 0
    else:
        data["_slots"] = 10 if data["candidates"] else 20
    ids = [r["id"] for r in data["requirements"]]
    if len(ids) != len(set(ids)):
        sys.exit("duplicate requirement ids")
    for w in assess(data, today):
        print("warning:", w, file=sys.stderr)
    os.makedirs(args.out_dir, exist_ok=True)
    md_path = os.path.join(args.out_dir, f"{args.name}_report.md")
    xl_path = os.path.join(args.out_dir, f"{args.name}_matrix.xlsx")
    open(md_path, "w").write(render_md(data))
    render_xlsx(data, xl_path)
    print(f"wrote {md_path}\nwrote {xl_path}")
    for c in data["candidates"]:
        print(f"{c['_rank']}. {c['name']}: {c['_tier']}, {pct(c['_match'])}, must-haves "
              f"{c['_must_met']}/{c['_must_total']}, {c['_total_years']} yrs total, {c['_relevant_years']} relevant")


if __name__ == "__main__":
    main()
