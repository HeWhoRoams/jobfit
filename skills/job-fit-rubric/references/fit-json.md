# fit.json format

One file describes the whole assessment: the frozen requirements list and every candidate's assessment against it. `scripts/build_fit_report.py` turns it into the report and the workbook. A single job seeker is simply a `candidates` list of length one.

```json
{
  "audience": "hiring",                       // "hiring" (rank many) or "candidate" (one person's gap report)
  "role": "Senior Data Engineer",
  "organization": "Great Lakes State University",
  "posting_source": "posting.md",             // optional: file name or URL
  "summary": "2–4 sentences: the headline for the reader.",

  "requirements": [
    {
      "id": "R1",
      "label": "5+ yrs data engineering",      // ≤ 5 words; used in matrix columns and gap lists
      "text": "5+ years of professional experience in data engineering, ETL development, or data warehousing",
      "category": "Experience",               // Experience | Skill | Domain | Credential | Logistics | Soft skill
      "priority": "Required",                 // Required | Preferred | Implied
      "must_have": true,                      // hard constraint: missing it = Not qualified
      "min_years": 5,                         // only for years requirements; status is then computed from roles
      "weight": 3,                            // optional; defaults Required 3, Implied 2, Preferred 1
      "met_looks_like": "5+ yrs in roles whose main work is pipelines/ETL/warehousing",
      "partial_looks_like": "2.5–5 yrs, or adjacent work (BI/reporting with heavy SQL)",
      "source": "Required qualifications, bullet 2",
      "equivalency": ""                       // e.g. "or equivalent combination of education and experience"
    }
  ],

  "candidates": [
    {
      "name": "Priya Raman",                  // or "You" for a job seeker
      "headline": "One or two sentences: the read on this person.",
      "next_step": "Phone screen",            // hiring only: Phone screen | Phone screen – probe gaps | Hold – confirm X | Decline
      "roles": [
        {"title": "Senior Data Engineer", "org": "Lakeshore Health", "start": "2021", "end": "present",
         "relevant": true, "relevant_to": ["R1"]},
        {"title": "Data Engineer", "org": "Meijer", "start": "2018", "end": "2021",
         "relevant": true, "relevant_to": ["R1"]}
      ],
      "assessments": {
        "R2": {
          "status": "Met",                      // Exceeds | Met | Partial | Missing | Unclear
          "evidence": "Designed star schemas with Type 2 SCDs for finance and HR (Lakeshore)",
          "gap": "",                            // Partial/Missing/Unclear: what specifically is missing
          "action_type": "",                    // candidate audience: Show it | Close it | Confirm it
          "action": ""                          // the concrete next step for that gap
        }
      },
      "interview_questions": ["..."],
      "rewrites": [                             // candidate audience: before/after resume bullets
        {"requirement": "R4 A/B testing", "before": "...", "after": "..."}
      ]
    }
  ]
}
```

Notes

- **Dates**: `YYYY`, `YYYY-MM`, or `present`. Year-only dates count from January (so 2018–2021 = 3.0 years). Overlapping roles are counted once.
- **Total yrs** = all roles listed. **Relevant yrs** = roles with `relevant: true` or any `relevant_to`. Leave out education, internships and part-time roles unless the posting counts them, and say so in the evidence.
- **Years requirements**: list the roles that count in `relevant_to`; the script sets the status (Met at the required years, Exceeds at 1.5×, Partial at half, Missing below) and writes the evidence.
- **Alternate paths and qualifiers**: for "3+ years of PM, or 5+ years in a related role with significant product responsibilities", use `paths` instead of `min_years`:
  ```json
  "paths": [
    {"id": "pm", "label": "product manager", "min_years": 3},
    {"id": "related", "label": "related role", "min_years": 5, "qualifier": "significant product responsibilities"}
  ]
  ```
  Tag roles with `"relevant_to": ["R1:related"]` (or plain `"R1"` to count toward every path). In the candidate's assessment, set `"qualifier_status"` (Met/Partial/Missing) for how well the resume shows the qualifier. The script uses the best path, capped by the qualifier status for paths that have one. A `qualifier` on the requirement itself applies to every path.
- **Overrides** are for things the script can't model (e.g. a degree-for-years equivalency on a years requirement): add `"override": "reason"` and your own `status`. Use them rarely; each one is a place two runs can disagree.
- Every requirement needs an assessment for every candidate except computed years requirements. A missing assessment is treated as Missing and reported as a warning.
- JSON doesn't allow comments; the ones above are for explanation only.
