# job-fit-rubric

A Claude skill that turns a job posting into a requirements checklist and scores resumes against it. It uses the same logic for both audiences:

- **Job seekers** (one resume): a "What you're missing" table that lists every requirement you miss or only partly meet, most important first. Each row shows what the resume shows, what's missing, and what to do (*Show it* / *Close it* / *Confirm it*). Before and after resume rewrites follow.
- **Hiring managers** (one or many resumes): a ranked table with tier, match %, must-haves met, total years and relevant years for each candidate, plus a requirements-by-candidates matrix and a breakdown of what each person meets and misses.

## How it stays consistent

1. The posting is split into single, checkable requirements, each labeled Required, Preferred or Implied. Implied requirements come one per responsibility bullet that no stated requirement covers. Only hard constraints count as must-haves. The list is frozen before any resume is scored.
2. Every resume gets a status on every requirement (Exceeds / Met / Partial / Missing / Unclear), following written rules. For example: a skills-list mention alone is at most Partial; "experience with X" is not the same as "own X"; when torn between two statuses, pick the lower.
3. `scripts/build_fit_report.py` does all the math. It calculates years from role dates (overlaps counted once, including either/or experience paths), plus match %, tier and rank. It then writes the Markdown report and an Excel workbook with live formulas and blank applicant columns.

Scoring: Match % = Σ(weight × points) ÷ Σ(weight of scorable items). Exceeds and Met earn 1 point, Partial 0.5 and Missing 0. Weights are Required 3, Implied 2 and Preferred 1. Tiers: **Not qualified** if any must-have is Missing. **Strong** if no must-have is Partial and the match is at least 75%. **Good** if the match is at least 60%. Otherwise **Stretch**.

## Showcase

These excerpts are from the final round of testing, run on made-up postings and resumes. Everything below was produced by the skill and its script, with nothing edited by hand.

### Hiring manager: four resumes against a Senior Data Engineer posting

The posting asks for a bachelor's degree *or an equivalent combination of education and experience*, 5+ years of data engineering, and 3 days a week on campus. The four applicants were picked to be tricky:
- **Priya**: a strong fit.
- **Luis**: an associate degree, but about ten years of college ETL work.
- **Dana**: technically excellent, but her resume says "remote only".
- **Marcus**: a skills section full of keywords with little work history behind it.

| Rank | Candidate | Tier | Match | Total yrs | Relevant yrs | Key gaps | Next step |
|---|---|---|---|---|---|---|---|
| 1 | Priya Raman | Strong | 96% | 8.9 | 8.9 | Higher-ed experience | Phone screen |
| 2 | Luis Ortega | Good | 70% | 12.9 | 9.9 | Mentoring, dimensional modeling, Python | Phone screen – probe gaps |
| 3 | Dana Okafor | Not qualified | 81% | 11.9 | 11.9 | On campus 3 days/week | Hold – confirm on-campus |
| 4 | Marcus Bell | Not qualified | 40% | 7.9 | 0.0 | 5+ yrs data engineering | Decline |

Part of the requirements matrix:

| Requirement | Type | Priya | Luis | Dana | Marcus |
|---|---|---|---|---|---|
| Bachelor's or equivalent | **Must-have** | ✅ Met | ✅ Met | ✅ Met | 🟡 Partial |
| 5+ yrs data engineering | **Must-have** | ⭐ Exceeds | ⭐ Exceeds | ⭐ Exceeds | ❌ Missing |
| On campus 3 days/week | **Must-have** | ❔ Confirm | ❔ Confirm | ❌ Missing | ✅ Met |
| Dimensional modeling | Required | ✅ Met | 🟡 Partial | ✅ Met | 🟡 Partial |
| Cloud data platform | Required | ✅ Met | 🟡 Partial | ✅ Met | 🟡 Partial |
| Higher education experience | Preferred | ❌ Missing | ⭐ Exceeds | ❌ Missing | ❌ Missing |

What this shows:
- **Luis** passes the degree requirement through the equivalency.
- **Dana** scores 81%, but she's ranked below Luis because her resume conflicts with a must-have.
- **Marcus** has zero relevant years: the tools listed only in his skills section count as Partial at most.

The workbook version has live formulas and blank "Applicant N" columns, so a hiring panel can keep scoring new applicants.

### Job seeker: one resume against a Product Manager posting

A business analyst asks whether they're qualified for a PM role and what to change before applying.

> **Good — 75% match.** Must-haves met: 1/2. Experience: 9.9 yrs total, 9.9 yrs relevant.
> 3+ yrs PM / 5+ related: 9.9 yrs in a related role vs 5 required, but "significant product responsibilities" is only Partial → 🟡 Partial

**What you're missing** (most important first; this excerpt shortens the report's wording):

| # | Requirement | Status | What's missing | Do this |
|---|---|---|---|---|
| 1 | 3+ yrs PM or 5+ yrs related role with significant product responsibilities (**Must-have**) | 🟡 Partial | Product ownership shown only in an 8-month interim stint | **Show it:** lead with the interim-PM stint as its own bullet (what you prioritized, what shipped); add a summary line that frames the move into PM |
| 2 | Experimentation / A/B testing (Preferred) | ❌ Missing | No experiments designed or analyzed | **Close it:** add any before/after or pilot comparison you really did; otherwise learn the basics and be ready to explain how you'd test a scheduling-flow change |
| 3 | Owns roadmap and prioritization (Implied) | 🟡 Partial | Backlog facilitation only, no prioritization decisions | **Show it:** rewrite the interim bullet around trade-offs and what got cut or shipped |
| 5 | Defines success metrics, reports outcomes (Implied) | 🟡 Partial | Built tracking, no defined metrics or reported outcomes | **Show it:** add the adoption numbers and who the dashboard reported to |

A suggested rewrite (the brackets are for real numbers only the candidate can supply):

- **Before:** Facilitated sprint planning and backlog grooming for a 5-person dev team when the PM role was vacant (8 months)
- **After:** Covered the vacant PM role for 8 months for a 5-person dev team: ran backlog grooming and two-week sprint planning, [prioritized / sequenced] work with [stakeholders], and shipped [N] features including [feature], [outcome]

### Same resume, both perspectives

When a hiring manager ran the same PM resume, the skill gave **Good, 79%**, against **Good, 75%** for the job seeker. Both identified the same must-have gap and recommended a phone screen or applying after edits. Over three rounds of testing, the two perspectives went from 7 points apart to 4, as the status rules and the years logic were tightened.

### Test results

With the skill, runs passed all 30 checks across four test cases; plain Claude without the skill passed 78%. Plain Claude made similar judgment calls but didn't produce consistent years, match percentages, tiers or a requirement-by-requirement gap table. The test cases are in `skills/job-fit-rubric/evals/`.

## Install

**Claude Code** (this repo is a plugin marketplace):

```
/plugin install job-fit-rubric --marketplace <owner>/jobfit
```

or, in a terminal:

```
claude plugin marketplace add <owner>/jobfit
claude plugin install job-fit-rubric@jobfit
```

Replace `<owner>` with the GitHub account that hosts this repo.

**Claude apps (claude.ai / desktop):** download `job-fit-rubric.skill` and upload it through the skills section of Claude's settings.

**Manual:** copy `skills/job-fit-rubric/` into your skills directory (for Claude Code, `~/.claude/skills/`).

## Repository layout

```
.claude-plugin/
  plugin.json              plugin manifest
  marketplace.json         lets Claude Code install straight from this repo
skills/job-fit-rubric/     the skill
  SKILL.md                 instructions Claude follows
  scripts/build_fit_report.py
  references/fit-json.md   input format for the script
  evals/                   test cases (claude plugin eval format)
job-fit-rubric.skill       packaged skill for upload to the Claude apps
```

The scoring script needs Python 3 with `openpyxl` (`pip install openpyxl`).

To run the tests with Claude Code, go to `skills/job-fit-rubric/` and run `claude plugin eval . --allow-tools Write,Edit,Bash --scaffold`.
