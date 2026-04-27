---
name: hr.screen-resumes
description:
  Use when there are new candidates in the Asana hiring pipeline to screen, or when asked to review resumes for
  engineering candidates.
---

# Screen Resumes

Screen engineering candidates from Asana by reading both the application and resume, applying the current rubric, then
posting a recommendation.

**Announce at start:** "I'm screening new engineering candidates from the Asana hiring pipeline."

## Prerequisites

`ASANA_TOKEN` must be set. If missing, stop and tell the user to create a Personal Access Token from the Asana developer
console and export it as `ASANA_TOKEN`.

## Stable IDs

| Resource                                          | GID                |
| ------------------------------------------------- | ------------------ |
| Project: Hiring Pipeline - Engineers (MVP)        | `1213177191803651` |
| Section: Resume Scan                              | `1213177191803657` |
| Custom field: Claude resume screen recommendation | `1213544906392353` |
| Advance                                           | `1213544906392354` |
| Lean Advance                                      | `1213544906392355` |
| Lean Reject                                       | `1213544906392356` |
| Reject                                            | `1213544906392357` |

## Workflow

1. Read `docs/resume-screen-rubric.md` and `docs/hiring-dimensions.md`.
2. Fetch tasks in the Resume Scan section and filter candidates whose recommendation field is unset.
3. For each candidate, fetch full task details, read application notes, download and read the resume PDF, then evaluate.
4. Post a structured Asana comment and set the recommendation custom field.
5. Report a summary table with candidate, Tech, Ownership, Mission, recommendation, and key signal.

## Commands

Fetch unscreened tasks:

```bash
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/sections/1213177191803657/tasks?opt_fields=name,custom_fields,notes,permalink_url"
```

Fetch one candidate:

```bash
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID?opt_fields=name,notes,custom_fields,attachments,permalink_url"
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID/attachments?opt_fields=name,download_url"
curl -s -L -o /tmp/resume_TASK_GID.pdf "DOWNLOAD_URL"
```

Post the recommendation and field update:

```bash
curl -s -X POST -H "Authorization: Bearer $ASANA_TOKEN" \
  -H "Content-Type: application/json" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID/stories" \
  -d '{"data":{"text":"Claude suggestion: RECOMMENDATION\n\nDimension Scores:\nTechnical Caliber: X/5 - ...\nOwnership: X/5 - ...\nMission Alignment: X/5 - ...\n\nKey Signals:\n- ...\n\nConcerns for Interviewer:\n- ...\n\nRationale:\n..."}}'

curl -s -X PUT -H "Authorization: Bearer $ASANA_TOKEN" \
  -H "Content-Type: application/json" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID" \
  -d '{"data":{"custom_fields":{"1213544906392353":"ENUM_OPTION_GID"}}}'
```

## Screening Rules

- Always read both the application notes and resume before judging.
- Use the rubric as source of truth; do not rely on stale embedded scoring formulas.
- Advance only on concrete, verifiable signal. "Worked on AI" is not enough.
- Treat `LEAN ADVANCE` as a real positive signal with interview-resolvable concerns, not uncertainty.
- Flag templated, mass-applied, or jargon-heavy applications for interviewers.

## Integration

**References:** `docs/resume-screen-rubric.md`, `docs/hiring-dimensions.md`
