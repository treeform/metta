#!/usr/bin/env -S uv run

"""Render a torch profiler Chrome trace JSON into a self-contained HTML report.

The torch profiler emits a Chrome tracing format JSON (potentially multiple
files in a directory). This script aggregates the data in Python and emits a
single HTML file styled to match docs/perf/. No external JS dependencies.

Usage:
    # Single trace file
    uv run python scripts/render_trace.py trace.json

    # Directory of trace files (e.g. from --torch-profiler-dir)
    uv run python scripts/render_trace.py results/traces/baseline/

    # Compare two traces (baseline vs teacher)
    uv run python scripts/render_trace.py \\
        --trace baseline:results/traces/baseline/ \\
        --trace cuda:results/traces/cuda/ \\
        --output report.html

    # Integrated with training_perf_benchmark.py:
    uv run python scripts/training_perf_benchmark.py --preset standard \\
        --torch-profiler --render-trace
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Chrome trace parsing
# ---------------------------------------------------------------------------

_PHASE_ANNOTATIONS = {
    "_rollout": "rollout",
    "_rollout.env_wait": "rollout/env_wait",
    "_rollout.td_prep": "rollout/td_prep",
    "_rollout.td_prep.teacher": "rollout/teacher",
    "_rollout.inference": "rollout/inference",
    "_rollout.send": "rollout/send",
    "_train": "training",
    "_stats": "stats",
}

_PHASE_COLORS = {
    "rollout": "rgba(138,98,24,0.55)",
    "rollout/env_wait": "rgba(138,98,24,0.80)",
    "rollout/td_prep": "rgba(180,120,30,0.70)",
    "rollout/teacher": "rgba(185,28,28,0.75)",
    "rollout/inference": "rgba(160,110,20,0.65)",
    "rollout/send": "rgba(120,80,10,0.50)",
    "training": "rgba(30,77,140,0.65)",
    "stats": "rgba(10,10,10,0.22)",
    "kernel": "rgba(22,101,52,0.55)",
    "other": "rgba(10,10,10,0.12)",
}


def _load_trace_events(path: Path) -> list[dict]:
    """Load Chrome trace events from a file or directory of files."""
    if path.is_dir():
        files = sorted(path.glob("*.json")) + sorted(path.glob("*.json.gz"))
        events: list[dict] = []
        for f in files:
            events.extend(_load_trace_events(f))
        return events

    if path.suffix == ".gz":
        import gzip  # noqa: PLC0415

        data = json.loads(gzip.open(path).read())
    else:
        data = json.loads(path.read_text(encoding="utf-8"))

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("traceEvents", [])
    return []


def _us_to_ms(us: float) -> float:
    return us / 1000.0


def _classify_event(event: dict) -> str:
    name = event.get("name", "")
    cat = event.get("cat", "")
    # User annotations map to our phase labels.
    for key, label in _PHASE_ANNOTATIONS.items():
        if name == key or name.startswith(key + "/"):
            return label
    if cat in ("kernel", "gpu_memcpy", "gpu_memset"):
        return "kernel"
    return "other"


class TraceStats:
    """Aggregated statistics from a Chrome trace."""

    def __init__(self, label: str) -> None:
        self.label = label
        # Total duration of complete events (ph=X or matched B/E) by classification.
        self.time_by_class: dict[str, float] = defaultdict(float)  # ms
        # Top kernel names by total time.
        self.kernel_times: dict[str, float] = defaultdict(float)  # ms
        # Phase regions: list of (start_ms, dur_ms, label) for timeline SVG.
        self.phase_regions: list[tuple[float, float, str]] = []
        self.total_trace_ms: float = 0.0
        self.n_events: int = 0

    def ingest(self, events: list[dict]) -> None:
        # Sort by timestamp.
        complete = [e for e in events if e.get("ph") in ("X", "B", "E", "i")]
        complete.sort(key=lambda e: e.get("ts", 0))

        # Track B/E pairs.
        open_events: dict[tuple, dict] = {}

        for event in events:
            ph = event.get("ph", "")
            ts = event.get("ts", 0)
            dur = event.get("dur", 0)
            name = event.get("name", "")
            tid = event.get("tid", 0)
            pid = event.get("pid", 0)

            if ph == "X":
                dur_ms = _us_to_ms(dur)
                cls = _classify_event(event)
                self.time_by_class[cls] += dur_ms
                if cls == "kernel":
                    self.kernel_times[name] += dur_ms
                elif cls != "other":
                    self.phase_regions.append((_us_to_ms(ts), dur_ms, cls))
                self.n_events += 1

            elif ph == "B":
                open_events[(pid, tid, name)] = event

            elif ph == "E":
                key = (pid, tid, name)
                begin = open_events.pop(key, None)
                if begin is not None:
                    dur_ms = _us_to_ms(ts - begin.get("ts", ts))
                    cls = _classify_event(begin)
                    self.time_by_class[cls] += dur_ms
                    if cls == "kernel":
                        self.kernel_times[name] += dur_ms
                    elif cls != "other":
                        self.phase_regions.append((_us_to_ms(begin.get("ts", ts)), dur_ms, cls))
                    self.n_events += 1

        if complete:
            all_ts = [e.get("ts", 0) for e in events if e.get("ph") in ("X", "B")]
            all_end = [e.get("ts", 0) + e.get("dur", 0) for e in events if e.get("ph") == "X"]
            if all_ts and all_end:
                self.total_trace_ms = _us_to_ms(max(all_end) - min(all_ts))


def parse_trace(path: Path, label: str) -> TraceStats:
    events = _load_trace_events(path)
    stats = TraceStats(label)
    stats.ingest(events)
    return stats


# ---------------------------------------------------------------------------
# HTML generation
# ---------------------------------------------------------------------------

_CSS = """
  @import url('https://fonts.googleapis.com/css2?family=IM+Fell+English:ital@0;1&family=Space+Mono:ital,wght@0,400;0,700;1,400&display=swap');
  :root {
    --bg: #fafafa; --text: #0a0a0a; --accent: #8a6218;
    --muted: rgba(10,10,10,0.42); --border: rgba(10,10,10,0.09);
    --panel-bg: #ffffff; --green: #166534; --blue: #1e4d8c; --red: #b91c1c;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { background: var(--bg); color: var(--text); font-family: 'Space Mono', monospace; }
  header { padding: 56px 64px 40px; border-bottom: 1px solid var(--border); }
  .header-rule { display: flex; align-items: center; gap: 20px; margin-bottom: 14px; }
  .header-rule::before { content: '···——'; color: var(--accent); letter-spacing: 4px; font-size: 10px; }
  .header-rule::after  { content: '——···'; color: var(--accent); letter-spacing: 4px; font-size: 10px; }
  h1 { font-family: 'IM Fell English', serif; font-size: clamp(38px, 5vw, 68px);
       letter-spacing: -2px; line-height: 0.92; }
  .subtitle { font-size: 10px; color: var(--accent); letter-spacing: 4px;
              text-transform: uppercase; margin-top: 16px; }
  .section { border-bottom: 1px solid var(--border); }
  .section-header { padding: 26px 64px 22px; border-bottom: 1px solid var(--border);
                    display: flex; align-items: baseline; gap: 24px; }
  .section-num { font-size: 9px; letter-spacing: 5px; color: var(--accent);
                 text-transform: uppercase; opacity: 0.65; }
  .section-title { font-family: 'IM Fell English', serif; font-size: 28px; font-style: italic; }
  .panel-grid { display: grid; gap: 1px; background: var(--border); }
  .cols-1 { grid-template-columns: 1fr; }
  .cols-2 { grid-template-columns: 1fr 1fr; }
  .cols-3 { grid-template-columns: 1fr 1fr 1fr; }
  .panel { background: var(--panel-bg); padding: 40px 48px;
           animation: fadeUp 0.4s ease forwards; opacity: 0; }
  .panel:nth-child(1) { animation-delay: 0.06s; }
  .panel:nth-child(2) { animation-delay: 0.12s; }
  .panel:nth-child(3) { animation-delay: 0.18s; }
  .panel-num { font-size: 9px; letter-spacing: 4px; color: var(--accent);
               opacity: 0.55; margin-bottom: 16px; text-transform: uppercase; }
  .panel-title { font-family: 'IM Fell English', serif; font-size: 22px;
                 font-style: italic; margin-bottom: 10px; }
  .annotation { font-size: 9px; font-style: italic; color: rgba(10,10,10,0.38);
                margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--border);
                line-height: 1.85; }
  .lbl { font-size: 9px; letter-spacing: 4px; text-transform: uppercase;
         color: var(--accent); margin: 20px 0 8px; display: block; }
  table { width: 100%; border-collapse: collapse; font-size: 10px; margin-top: 8px; }
  th { text-align: left; font-size: 8px; letter-spacing: 3px; text-transform: uppercase;
       color: var(--muted); padding: 6px 10px; border-bottom: 1px solid var(--border); }
  td { padding: 7px 10px; border-bottom: 1px solid rgba(10,10,10,0.04);
       color: rgba(10,10,10,0.72); }
  tr:last-child td { border-bottom: none; }
  .bar-wrap { display: flex; align-items: center; gap: 8px; }
  .bar { height: 10px; border-radius: 1px; min-width: 2px; }
  footer { padding: 36px 64px; border-top: 1px solid var(--border);
           display: flex; justify-content: space-between; }
  .footer-note { font-size: 9px; letter-spacing: 3px; color: var(--muted);
                 text-transform: uppercase; opacity: 0.55; }
  @keyframes fadeUp { from { opacity:0; transform:translateY(8px); }
                      to   { opacity:1; transform:translateY(0); } }
  @media (max-width: 880px) { .cols-2, .cols-3 { grid-template-columns: 1fr; }
    header, .section-header { padding: 30px 20px; } .panel { padding: 28px 20px; } }
"""


def _bar_svg(value: float, max_val: float, color: str, width: int = 200) -> str:
    fill_w = max(2, int(width * value / max_val)) if max_val > 0 else 2
    return (
        f'<div class="bar-wrap">'
        f'<div class="bar" style="width:{fill_w}px;background:{color}"></div>'
        f"<span>{value:.1f} ms</span>"
        f"</div>"
    )


def _timeline_svg(stats: TraceStats, width: int = 560, height: int = 48) -> str:
    if not stats.phase_regions or stats.total_trace_ms <= 0:
        return ""
    total = stats.total_trace_ms
    svg_open = f'<svg viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg"'
    svg_parts = [svg_open + ' style="width:100%;margin:12px 0">']
    for start_ms, dur_ms, cls in stats.phase_regions:
        x = int(start_ms / total * width)
        w = max(1, int(dur_ms / total * width))
        color = _PHASE_COLORS.get(cls, _PHASE_COLORS["other"])
        svg_parts.append(f'<rect x="{x}" y="4" width="{w}" height="32" fill="{color}" rx="1"/>')
    # Axis
    svg_parts.append(f'<line x1="0" y1="44" x2="{width}" y2="44" stroke="rgba(10,10,10,0.1)" stroke-width="1"/>')
    _font = 'fill="rgba(10,10,10,0.25)" font-family="Space Mono" font-size="7"'
    svg_parts.append(f'<text x="0" y="{height}" {_font}>0</text>')
    svg_parts.append(f'<text x="{width // 2}" y="{height}" text-anchor="middle" {_font}>{total / 2:.0f} ms</text>')
    svg_parts.append(f'<text x="{width}" y="{height}" text-anchor="end" {_font}>{total:.0f} ms</text>')
    svg_parts.append("</svg>")
    return "".join(svg_parts)


def _top_kernels_section(traces: list[TraceStats], section_num: str, total_sections: int) -> str:
    # Merge kernel times across traces, keep top 20 by max time across any trace.
    all_kernels: set[str] = set()
    for t in traces:
        all_kernels.update(t.kernel_times.keys())

    if not all_kernels:
        return ""

    # Sort by max time across traces.
    ranked = sorted(all_kernels, key=lambda k: max(t.kernel_times.get(k, 0) for t in traces), reverse=True)[:20]
    max_val = max(t.kernel_times.get(k, 0) for t in traces for k in ranked) if ranked else 1.0

    rows = []
    for k in ranked:
        times = [t.kernel_times.get(k, 0.0) for t in traces]
        cells = "".join(f"<td>{_bar_svg(v, max_val, _PHASE_COLORS['kernel'])}</td>" for v in times)
        td_style = "font-size:9px;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
        rows.append(f"<tr><td style='{td_style}'>{k}</td>{cells}</tr>")

    label_headers = "".join(f"<th>{t.label}</th>" for t in traces)
    table = f"""
    <table>
      <thead><tr><th>Kernel</th>{label_headers}</tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>"""

    return f"""
<div class="section">
  <div class="section-header">
    <span class="section-num">{section_num} / {total_sections:02d}</span>
    <span class="section-title">Top GPU Kernels</span>
  </div>
  <div class="panel-grid cols-1">
    <div class="panel">
      <div class="panel-num">BY TOTAL ACCUMULATED TIME ACROSS TRACE</div>
      <div class="panel-title">Kernel Breakdown</div>
      {table}
      <p class="annotation">Times are total accumulated ms across all captured steps.
      Higher = more GPU time consumed by this kernel. Names truncated for display.</p>
    </div>
  </div>
</div>"""


def _phase_section(traces: list[TraceStats], section_num: str, total_sections: int) -> str:
    all_classes = sorted(
        {cls for t in traces for cls in t.time_by_class},
        key=lambda c: -max(t.time_by_class.get(c, 0) for t in traces),
    )
    max_val = max(t.time_by_class.get(c, 0) for t in traces for c in all_classes) or 1.0

    rows = []
    for cls in all_classes:
        color = _PHASE_COLORS.get(cls, _PHASE_COLORS["other"])
        cells = "".join(f"<td>{_bar_svg(t.time_by_class.get(cls, 0), max_val, color)}</td>" for t in traces)
        rows.append(f"<tr><td>{cls}</td>{cells}</tr>")

    label_headers = "".join(f"<th>{t.label}</th>" for t in traces)

    # Timeline SVGs
    timelines = ""
    for t in traces:
        tl = _timeline_svg(t)
        if tl:
            timelines += f'<span class="lbl">{t.label} — Timeline</span>{tl}'

    table = f"""
    <table>
      <thead><tr><th>Phase / Category</th>{label_headers}</tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>"""

    return f"""
<div class="section">
  <div class="section-header">
    <span class="section-num">{section_num} / {total_sections:02d}</span>
    <span class="section-title">Phase Breakdown</span>
  </div>
  <div class="panel-grid cols-1">
    <div class="panel">
      <div class="panel-num">TIME SPENT PER TRAINING PHASE</div>
      <div class="panel-title">Where Time Goes</div>
      {timelines}
      {table}
      <p class="annotation">Phase labels come from user annotations emitted by the training loop stopwatch.
      rollout/teacher appears only when a CUDA teacher is active.</p>
    </div>
  </div>
</div>"""


def _summary_section(traces: list[TraceStats], total_sections: int) -> str:
    panels = []
    for t in traces:
        total_kernel = sum(t.kernel_times.values())
        total_annotated = sum(v for k, v in t.time_by_class.items() if k != "other" and k != "kernel")
        top5 = sorted(t.kernel_times.items(), key=lambda x: -x[1])[:5]
        top5_html = "".join(
            f"<tr><td style='font-size:9px'>{k[:52]}</td><td style='text-align:right'>{v:.1f} ms</td></tr>"
            for k, v in top5
        )
        panels.append(f"""
    <div class="panel">
      <div class="panel-num">TRACE · {t.label.upper()}</div>
      <div class="panel-title">{t.label}</div>
      <div style="font-size:10px;line-height:2;color:rgba(10,10,10,0.65)">
        Total trace span &nbsp;&nbsp;{t.total_trace_ms:.0f} ms<br>
        Events captured &nbsp;&nbsp;&nbsp;{t.n_events:,}<br>
        Total kernel time &nbsp;{total_kernel:.0f} ms<br>
        Annotated phases &nbsp;&nbsp;{total_annotated:.0f} ms<br>
      </div>
      <span class="lbl">Top 5 kernels</span>
      <table><tbody>{top5_html}</tbody></table>
    </div>""")

    ncols = min(len(traces), 3)
    return f"""
<div class="section">
  <div class="section-header">
    <span class="section-num">01 / {total_sections:02d}</span>
    <span class="section-title">Summary</span>
  </div>
  <div class="panel-grid cols-{ncols}">
    {"".join(panels)}
  </div>
</div>"""


def render(traces: list[TraceStats], output: Path, source_paths: list[str]) -> None:
    total_sections = 3  # summary, phase, kernels

    body = _summary_section(traces, total_sections)
    body += _phase_section(traces, "02", total_sections)
    body += _top_kernels_section(traces, "03", total_sections)

    label_str = " vs ".join(t.label for t in traces)
    source_str = " · ".join(source_paths)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Trace Report — {label_str}</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <div class="header-rule"></div>
  <h1>Trace<br>Report</h1>
  <p class="subtitle">Metta RL · {label_str} · 2026</p>
</header>
{body}
<footer>
  <div class="footer-note">Metta RL · Trace Report · 2026</div>
  <div class="footer-note">{source_str}</div>
</footer>
</body>
</html>
"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(f"Trace report written to: {output}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render torch profiler trace(s) to HTML",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "path",
        nargs="?",
        help="Single trace file or directory (positional shorthand for one trace)",
    )
    parser.add_argument(
        "--trace",
        action="append",
        default=[],
        metavar="LABEL:PATH",
        help="Named trace as 'label:path'. Repeatable for side-by-side comparison.",
    )
    parser.add_argument("--output", "-o", default=None, help="Output HTML path (default: <input>.html)")
    args = parser.parse_args()

    traces_spec: list[tuple[str, Path]] = []

    if args.path:
        traces_spec.append(("trace", Path(args.path)))

    for spec in args.trace:
        label, _, path_str = spec.partition(":")
        if not path_str:
            print(f"Error: --trace must be LABEL:PATH, got {spec!r}")
            return 1
        traces_spec.append((label, Path(path_str)))

    if not traces_spec:
        parser.print_help()
        return 1

    traces = []
    source_paths = []
    for label, path in traces_spec:
        print(f"Loading: {label} ({path})")
        stats = parse_trace(path, label)
        print(
            f"  {stats.n_events:,} events · {stats.total_trace_ms:.0f} ms span"
            f" · {len(stats.kernel_times)} unique kernels"
        )
        traces.append(stats)
        source_paths.append(str(path))

    if args.output:
        output = Path(args.output)
    elif len(traces_spec) == 1:
        p = traces_spec[0][1]
        output = p.with_suffix(".html") if p.is_file() else p / "trace_report.html"
    else:
        output = Path("trace_report.html")

    render(traces, output, source_paths)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
