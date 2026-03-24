---
name: ds.add-experiment
description:
  Add a new experiment page to the docs/site research site. Use when asked to write up an experiment,
  add results to the site, or document a benchmark/experiment result.
disable-model-invocation: false
---

# Add Experiment to docs/site

The research site lives in `docs/site/`. It has a sidebar, mission pages, and experiment pages.
This skill teaches you how to add a new experiment end-to-end.

## Site Structure

```
docs/site/
  nav.js                        ← THE sidebar — single source of truth for navigation
  index.html                    ← Library/home page with mission cards + exp-list rows
  mission-<slug>.html           ← Mission page (e.g. mission-cuda-teacher-speed.html)
  exp-<mission>-<NNN>-<slug>.html  ← Experiment page (e.g. exp-dinky-003-runtime-map.html)
  experiment-template.html      ← Copy this for new experiment pages
  mission-template.html         ← Copy this for new mission pages
```

## Naming Conventions

- Experiment files: `exp-<mission-prefix>-<NNN>-<short-slug>.html`
  - e.g. `exp-dinky-003-runtime-map.html`
  - NNN is zero-padded sequential within the mission
- Mission files: `mission-<slug>.html`

## Verdict values (used in nav.js and index.html)

| Value | Meaning |
|-------|---------|
| `confirmed` | Hypothesis confirmed / experiment passed |
| `refuted` | Hypothesis refuted / experiment failed threshold |
| `partial` | Mixed result |
| *(omit)* | Pending / no result yet |

## Step-by-step: Add a new experiment

### 1. Create the experiment HTML page

Copy `experiment-template.html` to the new filename. Key sections to fill in:

**`<title>`**: `DINKY-003 · Runtime Map Size — CUDA Teacher Speed`

**`<header>`**:
```html
<p class="header-parent"><a href="mission-cuda-teacher-speed.html">CUDA Teacher Speed</a> &nbsp;/&nbsp; DINKY-003</p>
<h1>Dinky<br>Runtime Map Size</h1>
<p class="subtitle">Experiment · 2026-03-19</p>
```

**`.verdict-bar`** (the strip under the header):
```html
<span class="verdict-chip passed">Passed · 83%</span>
<span class="vstat"><strong>35,983</strong> SPS at 88×88 ...</span>
```
Verdict chip classes: `passed` (green), `failed` (red), `info` (blue), `partial` (amber).

**Sections**: 01 Setup, 02 Results, 03 Analysis. Use `panel-grid cols-2` for side-by-side or `cols-1` for full-width.

**`<footer>`**:
```html
<span class="footer-note">DINKY-003 · Runtime Map Size</span>
<span class="footer-note">sam/my-branch · 2026-03-19</span>
```

Always end with `<script src="nav.js"></script>` before `</body>`.

### 2. Add to nav.js (THE sidebar)

`nav.js` contains the `SITE` array. Find the parent mission entry and add a child:

```js
{
  type: "mission",
  label: "CUDA Teacher Speed",
  href:  "mission-cuda-teacher-speed.html",
  status: "active",
  children: [
    { label: "DINKY-001 · Baseline",     href: "exp-dinky-001-baseline.html",    verdict: "refuted" },
    { label: "DINKY-002 · Map 64×64",    href: "exp-dinky-002-map-64.html",      verdict: "confirmed" },
    { label: "DINKY-003 · Runtime Map",  href: "exp-dinky-003-runtime-map.html", verdict: "confirmed" },  // ← add here
  ],
},
```

If adding a new mission entirely, add a new `{ type: "mission", ... }` block under the `{ type: "divider", label: "Missions" }` entry.

### 3. Add to the mission page

In `mission-<slug>.html`, find the experiment log table and append a row:

```html
<tr>
  <td><a class="exp-link" href="exp-dinky-003-runtime-map.html">DINKY-003</a></td>
  <td>Dinky</td>
  <td>Runtime map dims; sweep 48–128; recommend 88×88</td>
  <td>35,983 (88×88)</td>
  <td>83%</td>
  <td><span class="verdict confirmed">passed</span></td>
</tr>
```

Verdict classes: `confirmed` (green), `partial` (amber), `open` (grey).

Also add a log entry in the Log section:
```html
<div class="log-entry">
  <span class="log-date">2026-03-19</span>
  <span class="log-text"><strong>DINKY-003: runtime map dimensions</strong> — one-paragraph summary of what happened and what the numbers were.</span>
</div>
```

### 4. Add to index.html

Find the mission's `<div class="mission-block">` and add an `exp-row` inside the `exp-list`:

```html
<a class="exp-row" href="exp-dinky-003-runtime-map.html">
  <span class="exp-row-id">DINKY-003</span>
  <span class="exp-row-title">Dinky Runtime Map Size (sweep 48–128)</span>
  <span class="exp-verdict confirmed">Passed · 83%</span>
  <span class="exp-delta neutral">88×88 recommended</span>
</a>
```

`exp-verdict` classes: `confirmed`, `failed`, `pending`.
`exp-delta` classes: `up` (green), `down` (red), `neutral` (grey).

If this is a brand new mission not yet on the index, add a full `mission-block` div. See existing ones as reference.

## Key CSS components (for experiment pages)

```
.metric-val.good        green number (e.g. SPS that passed)
.metric-val.warn        amber number
.data-row               two-column key/value row
.compare-row            multi-column comparison table row
.compare-row.header     header row (grey, uppercase)
.bar-chart / .bar-row   horizontal bar chart
.code-block             monospace code/diff block
.panel-grid.cols-2      two panels side by side
.panel-grid.cols-1      full-width panel
```

## Checklist

- [ ] Created `exp-<mission>-<NNN>-<slug>.html`
- [ ] Added child entry to correct mission in `nav.js`
- [ ] Added row to experiment log table in mission page
- [ ] Added log entry in mission page Log section
- [ ] Added `exp-row` to correct mission block in `index.html`
- [ ] Verified `<script src="nav.js"></script>` at bottom of new page
