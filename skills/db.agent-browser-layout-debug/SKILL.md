---
name: db.agent-browser-layout-debug
description:
  Use when debugging webpage layout, overflow, clipping, or above-the-fold issues and you need `agent-browser`
  screenshots, real viewport checks, and DOM measurements instead of guessing from code.
---

# Agent-Browser Layout Debug

## Overview

Debug the live page first, then change code. Always validate layout issues at realistic viewports and use DOM geometry
to confirm what is actually overflowing.

**Announce at start:**
`Using agent-browser to inspect the live page at real viewports, measure the overflowing elements, then tighten the layout and re-check.`

## Process

1. Open the exact page and stabilize auth first. If the page is gated, use `do.local-softmax-com-website-auth` or set
   the needed cookie before measuring.
2. Check three viewports, not one tall browser:
   - desktop: `1440 900`
   - laptop: `1366 768`
   - mobile: `430 1400`
3. Capture a baseline screenshot at each relevant viewport:

```bash
agent-browser --session-name debug set viewport 1366 768
agent-browser --session-name debug open http://localhost:3002/page
agent-browser --session-name debug wait 1500
agent-browser --session-name debug screenshot /tmp/layout-before.png
python3 - <<'PY' /tmp/layout-before.png
import struct, sys
with open(sys.argv[1], "rb") as f:
    header = f.read(24)
assert header.startswith(b"\x89PNG\r\n\x1a\n"), "expected PNG screenshot"
width, height = struct.unpack(">II", header[16:24])
print({"width": width, "height": height})
PY
```

4. Measure the real boxes before editing. Prefer `eval` for overflow questions:

```bash
agent-browser --session-name debug eval '(() => {
  const card = document.querySelector("[data-test=chart-card]");
  const inner = card?.querySelector(".bg-surface-alt");
  const r = (el) => el ? el.getBoundingClientRect() : null;
  return {
    viewport: { width: window.innerWidth, height: window.innerHeight },
    card: r(card),
    inner: r(inner),
    overflowsViewport: !!inner && inner.getBoundingClientRect().bottom > window.innerHeight,
    overflowsCard: !!card && !!inner && inner.getBoundingClientRect().bottom > card.getBoundingClientRect().bottom,
  };
})()' --json
```

5. Fix the smallest layout cause:
   - use shorter copy before shrinking charts
   - reduce card padding/gaps before reducing font sizes
   - avoid `h-full` on children when a title block sits above them
   - clip wrappers with `overflow-hidden` only when the inner content should stay inside a rounded container

6. Re-run the same viewport screenshots and measurements. Do not declare success from code inspection alone.

## Quick Reference

| Goal                   | Command                                                      |
| ---------------------- | ------------------------------------------------------------ |
| Inspect interactives   | `agent-browser snapshot -i -c`                               |
| Verify current page    | `agent-browser get url`                                      |
| Set realistic viewport | `agent-browser set viewport 1366 768`                        |
| Capture proof          | `agent-browser screenshot /tmp/page.png`                     |
| Verify screenshot size | `python3 <PNG header snippet> /tmp/page.png`                 |
| Measure overflow       | `agent-browser eval '<getBoundingClientRect script>' --json` |

## Integration

**Uses:** `agent-browser`  
**Pairs with:** `do.local-softmax-com-website-auth`, `cf.bop-it`, `t.run-tests`  
**Similar to:** `cm.web`, but this skill is specifically for layout debugging with viewport discipline and geometry
checks.
