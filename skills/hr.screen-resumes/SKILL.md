---
name: hr.screen-resumes
description:
  Use when there are new candidates in the Asana hiring pipeline to screen, or when asked to review resumes for
  engineering candidates.
---

# Screen Resumes

## Overview

Screen new engineering candidates in the Asana "Hiring Pipeline - Engineers (MVP)" project. Fetches unscreened
candidates from the Resume Scan section, evaluates each against the rubric, posts a recommendation comment, and sets the
custom field.

**Core principle:** Fetch unscreened → Read application + resume → Evaluate against rubric → Post recommendation

**Announce at start:** "I'm screening new engineering candidates from the Asana hiring pipeline."

## Prerequisites

The `ASANA_TOKEN` environment variable must be set. If it is not set, stop and tell the user:

> `ASANA_TOKEN` is not set. Create a Personal Access Token at https://app.asana.com/0/developer-console and export it:
>
> ```bash
> export ASANA_TOKEN="your-token-here"
> ```

## Asana IDs

These are stable project-level identifiers:

| Resource                                          | GID                |
| ------------------------------------------------- | ------------------ |
| Project: Hiring Pipeline - Engineers (MVP)        | `1213177191803651` |
| Section: Resume Scan                              | `1213177191803657` |
| Custom field: Claude resume screen recommendation | `1213544906392353` |
| Field option: Advance                             | `1213544906392354` |
| Field option: Lean Advance                        | `1213544906392355` |
| Field option: Lean Reject                         | `1213544906392356` |
| Field option: Reject                              | `1213544906392357` |

## The Process

```dot
digraph screen {
  rankdir=TB;
  node [shape=box];

  fetch [label="Step 1: Fetch Unscreened Candidates"];
  loop [label="Step 2: For Each Candidate"];
  read_app [label="Step 2a: Read Application"];
  read_resume [label="Step 2b: Download & Read Resume"];
  evaluate [label="Step 2c: Evaluate Against Rubric"];
  post [label="Step 2d: Post Comment & Set Field"];
  summary [label="Step 3: Output Summary"];

  fetch -> loop -> read_app -> read_resume -> evaluate -> post;
  post -> loop [label="next candidate"];
  post -> summary [label="all done"];
}
```

### Step 1: Fetch Unscreened Candidates

Get all tasks in the Resume Scan section, then filter to those without a Claude recommendation set.

```bash
# Get tasks in the Resume Scan section
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/sections/1213177191803657/tasks?opt_fields=name,custom_fields,notes,permalink_url" \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
for task in data.get('data', []):
    # Check if Claude recommendation field is unset
    for cf in task.get('custom_fields', []):
        if cf['gid'] == '1213544906392353':
            if cf.get('enum_value') is None:
                print(f\"{task['gid']}\t{task['name']}\")
            break
"
```

If there is pagination (`next_page` in the response), follow `next_page.uri` to get all tasks.

If no unscreened candidates are found, report that and stop.

### Step 2: For Each Candidate

#### Step 2a: Read Application

Fetch the full task details. The application text (answers to "What work are you most proud of?", "Analytical rigor",
"Why Softmax?") is in the task notes.

```bash
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID?opt_fields=name,notes,custom_fields,attachments,permalink_url"
```

#### Step 2b: Download & Read Resume

List attachments on the task, find the PDF resume, download it, and read it.

```bash
# List attachments
curl -s -H "Authorization: Bearer $ASANA_TOKEN" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID/attachments?opt_fields=name,download_url"

# Download the PDF
curl -s -L -o /tmp/resume_TASK_GID.pdf "DOWNLOAD_URL"
```

Then use the **Read tool** to read the PDF (Claude can read PDFs natively):

```
Read tool: /tmp/resume_TASK_GID.pdf
```

**Important:** Always read both the application notes AND the resume before evaluating. Do not skip either.

#### Step 2c: Evaluate Against Rubric

Read the rubric and hiring dimensions:

```
Read tool: docs/resume-screen-rubric.md
Read tool: docs/hiring-dimensions.md
```

**Dimension Ratings (1-5):**

Rate each candidate on the three dimensions assessable at resume screen (see `docs/hiring-dimensions.md`):

1. **Technical Caliber** (1-5): Can they build hard things? Look for systems-level depth (C++, Rust, low-level work),
   novel system building vs. integration/glue, publications, top-tier org experience. A 5 means elite systems depth
   (e.g. built a compiler competitive with GCC, kernel from scratch, published at top ML venues). A 1 means only
   classroom projects or shallow integration work.

2. **Ownership** (1-5): Do they drive outcomes? Look at the "proud of" answer — does it reveal curiosity, depth, and
   going beyond what was asked? Look for 0-to-1 building, founding/shipping products, independent projects with real
   users. A 5 means solo-founded and shipped a product or drove major outcomes end-to-end. A 1 means no evidence of
   initiative beyond assigned work.

3. **Mission Alignment** (1-5): Do they care about Softmax specifically? Look at "Why Softmax?" for understanding of
   multi-agent RL, alignment through cooperation, game environments. Look for genuine philosophical engagement with
   alignment, not just buzzwords. **WARNING:** Many candidates parrot the job posting back verbatim — phrases like
   "theory of mind, adaptive goal setting, and teamwork" appear in 13+ applications and are near-zero signal. To score
   above a 2, the candidate must go beyond restating what Softmax does — they need their own perspective, a connection
   to their specific work, or insight that couldn't come from skimming the posting. A 5 means deep, original engagement
   with Softmax's approach to alignment. A 3 means job-posting language plus genuine connection to their own work. A 1
   means no Softmax-specific content, generic "AI is the future", or pure job-posting parroting.

**Also evaluate (not scored, but factored into decision):**
- AI/ML Relevance: direct ML work, RL, alignment/safety, games/simulation
- Visa Status: standard bar for citizens/OPT, higher bar for employer sponsorship
- Referral / Source Signal: referral (positive), HN (neutral), job boards (slightly negative)
- Application Quality: watch for templated/mass-applied answers, jargon without substance. Flag suspected
  LLM-written applications for the interviewer rather than treating them as positive signal.

**Decision formula — Tech and Ownership determine the decision; Mission can upgrade but not downgrade:**

Compute `S = 2 * Ownership + Technical Caliber`. Then:

- **ADVANCE**: Tech >= 4 AND Own >= 3. Also: Tech >= 3 AND Own >= 3 AND Mission >= 4 (genuinely original mission
  engagement can upgrade from LEAN ADVANCE). Historical CC1 pass rate: 100%. CC2 pass rate: 100%.
- **LEAN ADVANCE**: S >= 8 but doesn't qualify for ADVANCE. These candidates clear the threshold but are missing
  one strong dimension — either high Ownership with lower Tech (e.g. T:2 O:3), or high Tech with lower Ownership
  (e.g. T:4 O:2). Historical CC1 pass rate: 71%. For low-Tech candidates, note **elevated CC2 risk** and flag for
  the CC1 interviewer to probe technical depth.
- **LEAN REJECT**: S is 6-7. Historical CC1 pass rate: 14%. Almost never worth a call unless there is a specific
  exceptional signal (e.g. main-conference publication, strong referral) that the scores don't capture.
- **REJECT**: S < 6. Should not be advanced.

Mission alignment has asymmetric signal at resume screen: genuinely original thinking is a real positive, but
job-posting parroting and LLM-generated answers are noise. Many candidates with Mission=1 (blank or one-liner)
passed CC1 on Tech+Ownership alone. Do not downgrade a strong Tech+Own candidate for low mission.

#### Step 2d: Post Comment & Set Field

Post a structured comment on the Asana task with dimension scores and evaluation:

```bash
curl -s -X POST -H "Authorization: Bearer $ASANA_TOKEN" \
  -H "Content-Type: application/json" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID/stories" \
  -d '{
    "data": {
      "text": "Claude'\''s suggestion: RECOMMENDATION\n\nDimension Scores (1-5):\nTechnical Caliber: X/5 — [brief justification]\nOwnership: X/5 — [brief justification]\nMission Alignment: X/5 — [brief justification]\n\nKey Signals:\n- [Most important positive or negative signal]\n- [Second signal]\n\nConcerns for Interviewer (if advancing):\n- [What to probe in the call]\n\nRationale:\n[1-3 sentences on the decisive factor(s)]"
    }
  }'
```

Set the custom field value:

```bash
# Map recommendation to enum option GID:
# ADVANCE       -> 1213544906392354
# LEAN ADVANCE  -> 1213544906392355
# LEAN REJECT   -> 1213544906392356
# REJECT        -> 1213544906392357

curl -s -X PUT -H "Authorization: Bearer $ASANA_TOKEN" \
  -H "Content-Type: application/json" \
  "https://app.asana.com/api/1.0/tasks/TASK_GID" \
  -d '{
    "data": {
      "custom_fields": {
        "1213544906392353": "ENUM_OPTION_GID"
      }
    }
  }'
```

### Step 3: Output Summary

After processing all candidates, output a summary table sorted by total score (descending):

```
| Candidate | Tech | Own | Mission | Total | Recommendation | Key Signal |
|---|---|---|---|---|---|---|
| Name | 4 | 5 | 4 | 13 | ADVANCE | Custom agentic framework, solo-shipped SaaS |
| Name | 5 | 3 | 1 | 11 | ADVANCE | Elite systems depth, mission=1 does not downgrade |
```

Include the total count: "Screened X candidates: Y advanced, Z rejected."

## Important Notes

- **Protect against missing great candidates, but reject merely good ones.** Given application volume, the bar is "this
  person might be great," not "this person might be fine." If your reaction is "maybe they're okay," that's a reject.
- **One strong signal is enough to advance -- but it must be concrete.** Jargon and self-promotion are not signals.
  "Worked on AI" means nothing; "built a neuroevolution pipeline" or "published at NeurIPS" is a signal.
- **Always read both application AND resume.** Do not evaluate based on only one.
- **The "proud of" question is often the most revealing.** A great story about building something novel can outweigh a
  thin resume.
- **Watch for templated applications.** If answers are generic or match patterns seen in other applications, flag it.
- **Watch for jargon without substance.** Resumes that are heavy on AI buzzwords but light on concrete technical
  accomplishments should be rejected. Look for what they actually built and invented, not what terminology they used.
- **Do NOT penalize unconventional backgrounds** if the candidate demonstrates exceptional ability through other means.
- **LEAN ADVANCE is not a parking spot for uncertainty.** There must be a specific positive signal worth exploring in a
  call. If you can't name what the interviewer should probe, it's a LEAN REJECT.

## Integration

**References:**

- `docs/resume-screen-rubric.md` -- evaluation criteria and calibration examples
- `docs/hiring-dimensions.md` -- dimension definitions and what each stage can assess
