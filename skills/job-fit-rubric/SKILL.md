---
name: job-fit-rubric
description: Turn a job posting into a requirements checklist and score resumes against it — Met / Partial / Missing for every requirement, years of total and relevant experience, a match %, a fit tier and a ranked order. Use it for hiring managers screening many applicants ("score these resumes against our req", "rank the candidates", "build a screening rubric/scorecard") AND for job seekers checking one resume against a posting ("how well do I match this job", "what am I missing", "what should I change before I apply"). Trigger whenever a job posting, JD or req appears alongside one or more resumes/CVs, or someone asks for a rubric, scorecard, screening matrix or resume-to-job match — even if they don't say "rubric".
---

# Job Fit Rubric

One engine, two views. A job posting becomes a frozen list of atomic requirements; every resume is checked against that list with the same status rules; a script computes years, match %, tier and rank. The only thing that changes between a job seeker with one resume and a hiring manager with fifty is the shape of the report:

- **Candidate view** (one resume, job seeker): a diff — every requirement they miss or only partly meet, most important first, each with what's missing and what to do.
- **Hiring view** (one or many resumes, hiring side): a ranked table, a requirements × candidates matrix, and per-candidate meets/misses with years of experience.

Consistency is the point. Two people running this skill on the same posting and resumes should get the same statuses and the same ranking, and a job seeker should see exactly the verdict a hiring manager using this skill would reach.

## Step 1: Inputs and audience

- Get the posting (pasted, file, or URL — fetch it) and the resume(s).
- Audience: "my resume", "should I apply", "am I a fit" → `candidate`. "applicants", "our req", "rank", "screen" → `hiring`. One resume from a hiring manager is still `hiring`.
- No resumes yet? Build the requirements list and produce the workbook with an empty `candidates` list, so the panel can fill it in (see Step 5).

## Step 2: Build the requirements list (then freeze it)

Read the posting and write each requirement as one **atomic, checkable** line. Split compound bullets: "Advanced SQL and dimensional modeling" is two requirements; "Python or Scala" stays one (either satisfies it).

For each requirement set:

- **priority** — `Required` (listed as required/minimum), `Preferred` (nice to have), or `Implied` (not in the qualifications, but a responsibility clearly demands it, e.g. "manage SLAs in ServiceNow" implies ITSM/SLA management experience). Derive them mechanically so every run gets the same list: walk the responsibilities in order and create **one Implied requirement per responsibility bullet** (or per sentence, for a paragraph-style posting) that no stated requirement already covers. Don't merge two responsibilities into one or split one into two, and skip pure logistics ("attend team meetings").
- **must_have** — true only for hard constraints the posting states: minimum years, a required degree/license/certification, location/on-site, eligibility (work authorization, clearance, driver's license). Required *skills* are not must-haves: missing one lowers the score but doesn't disqualify, because postings over-list skills and good candidates rarely have all of them.
- **min_years** for every years requirement, so the script can compute it. When the posting offers alternatives ("3+ years as a PM, or 5+ years in a related role with significant product responsibilities"), use `paths` with a `qualifier` instead (see `references/fit-json.md`) — that keeps the years math in the script rather than in a judgment call.
- **equivalency** text whenever the posting allows a substitute ("or equivalent experience"). Always evaluate the substitute before marking it Missing.
- **met_looks_like / partial_looks_like** — one line each, concrete and observable. These are what make statuses repeatable.
- **Weight**: use the defaults (Required 3, Implied 2, Preferred 1) and don't adjust them yourself. Tweaking weights by feel is the biggest source of two runs disagreeing. If a hiring manager wants a different emphasis, they can change it — the weights are editable in the workbook — or ask you to.

Aim for roughly 10–18 requirements. Then **freeze the list**: every candidate is checked against exactly this list. Don't add a requirement because one resume made you think of it — if you must, re-check every candidate against it.

Fairness: every requirement must trace to the posting. Never use name, age or graduation year, gender, ethnicity, national origin, religion, disability, family status, photos, or address beyond a stated location requirement. Don't penalize gaps, career changes or non-traditional paths in themselves, and don't reward school or employer prestige unless the posting requires a credential.

## Step 3: Assess each resume — the status rules

These rules are the heart of consistency. Apply them literally, to the resume **as written**:

| Status | Use when |
|---|---|
| **Exceeds** | Clearly beyond what's asked: more scope, scale, depth or years (years: computed at 1.5×) |
| **Met** | Demonstrated in work history (or education/credentials for credential requirements) at the level asked |
| **Partial** | Present but below the level asked: fewer years, smaller scope, an adjacent tool, a pilot, or only a skills-list / course / certification mention with no applied use |
| **Missing** | No evidence on the resume |
| **Unclear** | Only for things resumes normally don't state: work authorization, willingness to relocate/commute, license, clearance status. Never use Unclear to soften a skills gap — no evidence is Missing |

Further rules:

- **Match the verb in the requirement.** "Experience with / working on / shipping X" is Met by being a real contributor on the team that did X (a BA who wrote the requirements for a consumer app that launched has experience shipping it). "Own / lead / manage X" needs the person to have been the owner or lead; contributing is Partial.
- **When torn between two statuses, pick the lower one** and say in `gap` what would raise it. A consistent tie-break matters more than getting every borderline call "right".
- **Evidence, not keywords.** A skills-list entry alone is at most Partial. Synonyms and equivalent tools count ("built DAGs in Airflow" meets "workflow orchestration"; "Looker" can meet "product analytics tools").
- **Conflicts beat silence.** If the resume states something that contradicts a requirement ("seeking fully remote only" vs. on-site 3 days), that's Missing, not Unclear.
- **Every non-Met status gets a `gap`**: one specific line on what's missing ("Cloud experience is a 2024 pilot only; no production platform").
- **Evidence cites the resume**: a short quote or paraphrase with the employer.
- **Years**: record each role with dates in `roles`, mark `relevant: true` if the role is relevant to the job overall, and list in `relevant_to` the years requirements it counts toward. The script computes total years, relevant years, and the status of every `min_years` requirement, so don't eyeball them. Count a role as relevant if its main work matches the requirement, not if it merely touched it.

**Many resumes:** go requirement by requirement across all candidates rather than candidate by candidate where you can. Comparing everyone's "advanced SQL" evidence side by side is what keeps Met meaning the same thing for candidate 3 and candidate 30. For large batches it's fine to extract resumes in chunks, as long as every chunk uses the same frozen list and status rules.

**Candidate view extras** — for each Partial/Missing/Unclear also set:

- `action_type`:
  - **Show it** — the resume probably undersells something they have (related bullets suggest it, or it's phrased in different language from the posting). The status stays as written; the action is a specific edit.
  - **Close it** — a real gap. The action is an honest way to address it: transferable experience to highlight, a cover-letter line, or what to learn.
  - **Confirm it** — for Unclear items: state it on the resume or be ready to answer.
- `rewrites`: 3–6 before/after bullets using the posting's language, only where truthful, with `[brackets]` for numbers the person must supply. Never invent or inflate experience.

**Hiring view extras** — `next_step` per candidate and 2–4 `interview_questions` aimed at their Partial and Unclear items.

## Step 4: Write fit.json and run the script

Write everything to `fit.json` in the format in `references/fit-json.md` (read it first), then:

```bash
python scripts/build_fit_report.py fit.json --out-dir <output dir> --name <short_slug>
```

The script prints the ranking and any warnings (missing assessments, a years status you set that disagrees with the computed one, a path missing its `qualifier_status`). Fix warnings and rerun. Don't hand-edit the computed numbers or post-process the files; if something looks wrong, fix the input. The hiring workbook comes with blank "Applicant N" columns (10 by default, 20 when there are no candidates yet; change with `--slots N`) that score and rank themselves as soon as a reviewer fills in every status.

What the script computes, so you can explain it:

- **Match %** = Σ(weight × points) ÷ Σ(weight of non-Unclear requirements); Exceeds/Met = 1, Partial = 0.5, Missing = 0.
- **Tier**: *Not qualified* if any must-have is Missing → *Strong* if no must-have is Partial and match ≥ 75% → *Good* if match ≥ 60% → otherwise *Stretch*.
- **Rank**: tier first, then match %, then number of Exceeds, then relevant years.

## Step 5: Deliver

The script writes two files:

- `<slug>_report.md` — the report for reading. Hiring view: summary, ranking (rank, tier, match, must-haves, total/relevant years, key gaps, next step), requirements matrix, per-candidate meets and gaps, interview questions, rubric appendix. Candidate view: bottom line, "What you're missing" table (requirement → what the resume shows → what's missing → do this), suggested rewrites, what they already meet, questions to prepare for, rubric appendix.
- `<slug>_matrix.xlsx` — the working file: Ranking, Matrix (status dropdowns; match %, tier and rank are live formulas, so a reviewer can change a status and the ranking updates), Evidence, Rubric. With no candidates, it's a blank matrix the panel can fill in. For a panel of several reviewers, suggest they calibrate by all scoring the same 2–3 applications first, then each work in a copy and agree statuses (not averages) wherever they differ — disagreements are almost always about what counts as Met vs Partial, which is exactly what the Rubric tab's definitions settle.

Deliver both. If the session offers document or spreadsheet artifact types and the user prefers those, carry the same content over; the script's output stays the source of truth for the numbers.

Close with a short chat summary in the reader's perspective:

- **Hiring**: the ranked shortlist with one line each, and anything needing a human decision (Unclear must-haves, must-have failures that might be worth overriding, implied requirements that changed the order).
- **Candidate**: tier and match %, the top 3 gaps and the single most valuable fix for each, and a candid bottom line (apply now / apply after edits / stretch — and why).
