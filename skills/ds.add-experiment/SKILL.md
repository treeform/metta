---
name: ds.add-experiment
description:
  Add a new experiment page to the docs/site research site. Use when asked to write up an experiment, add results to the
  site, or document a benchmark/experiment result.
disable-model-invocation: false
---

# Add Experiment

Add an experiment writeup to `docs/site/` and wire it into navigation.

## Files

| Purpose                 | Path                                                                    |
| ----------------------- | ----------------------------------------------------------------------- |
| Sidebar source of truth | `docs/site/nav.js`                                                      |
| Home/library page       | `docs/site/index.html`                                                  |
| Mission page            | `docs/site/mission-<slug>.html`                                         |
| Experiment page         | `docs/site/exp-<mission>-<NNN>-<slug>.html`                             |
| Templates               | `docs/site/experiment-template.html`, `docs/site/mission-template.html` |

## Workflow

1. Pick the mission slug and next zero-padded experiment number.
2. Copy `experiment-template.html` to `exp-<mission>-<NNN>-<slug>.html`.
3. Fill title, header, verdict bar, setup/results/analysis sections, footer, and keep `<script src="nav.js"></script>`.
4. Add the experiment child under the mission in `nav.js`.
5. Add a row and log entry to the mission page.
6. Add an `exp-row` to the mission block in `index.html`; add the mission block first if the mission is new.
7. Verify links and page rendering locally.

## Conventions

- Experiment file: `exp-<mission-prefix>-<NNN>-<short-slug>.html`.
- Mission file: `mission-<slug>.html`.
- Verdict values in `nav.js`: `confirmed`, `refuted`, `partial`, or omitted for pending.
- Page chip classes: `passed`, `failed`, `info`, `partial`.
- Mission verdict classes: `confirmed`, `partial`, `open`.
- Index verdict classes: `confirmed`, `failed`, `pending`; delta classes: `up`, `down`, `neutral`.

## Checklist

- Experiment page created from template.
- `nav.js` child entry added.
- Mission page table row and log entry added.
- `index.html` row added.
- New page includes `nav.js` before `</body>`.
- Links resolve.
