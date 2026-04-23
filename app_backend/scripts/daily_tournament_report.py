#!/usr/bin/env python
"""Generate a daily tournament report and optionally write it to a Google Doc.

Queries the app_backend database for the previous day's tournament activity:
health stats (jobs, cost, latency, errors), policy submissions, freeplay
leaderboard with rank changes, and match counts.

When --doc-id and --credentials are not provided, fetches TOURNAMENT_REPORT_DOC_ID
and GOOGLE_CREDENTIALS_JSON from AWS Secrets Manager (us-east-1). Without those
secrets the report is printed to stdout only.

Usage:
    uv run python app_backend/scripts/daily_tournament_report.py --dry-run
    uv run python app_backend/scripts/daily_tournament_report.py --date 2026-04-13
    uv run python app_backend/scripts/daily_tournament_report.py --doc-id <ID> --credentials <path>
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import Session, create_engine

from metta.app_backend.database import get_sync_db_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SECRETS_REGION = "us-east-1"
SECRET_IDS = {
    "TOURNAMENT_REPORT_DOC_ID": "google/tournament-report-doc-id",
    "GOOGLE_CREDENTIALS_JSON": "google/tournament-report-service-account-json",
}

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


class HealthStats(BaseModel):
    completed: int = 0
    failed: int = 0
    total: int = 0
    error_rate_pct: float = 0.0
    total_cost_usd: float = 0.0
    median_duration_s: float | None = None
    p95_duration_s: float | None = None
    errors_by_type: dict[str, int] = {}


class SubmissionStats(BaseModel):
    new_policies: list[str] = []  # "user/policy:vN"
    new_tournament_entries: int = 0
    active_players_by_pool: dict[str, int] = {}


class LeaderboardEntry(BaseModel):
    rank: int
    policy_name: str
    score: float
    match_count: int
    rank_delta: int | None = None  # positive = moved up


class PoolLeaderboard(BaseModel):
    pool_name: str
    season_name: str
    entries: list[LeaderboardEntry] = []


class MatchStats(BaseModel):
    total_completed: int = 0
    by_pool: dict[str, int] = {}


class DailyReport(BaseModel):
    date: str
    health: HealthStats
    submissions: SubmissionStats
    leaderboards: list[PoolLeaderboard]
    matches: MatchStats


# ---------------------------------------------------------------------------
# Data gathering
# ---------------------------------------------------------------------------


def _gather_health_stats(session: Session, start: datetime, end: datetime) -> HealthStats:
    row = session.execute(
        text(
            "SELECT "
            "  count(*) FILTER (WHERE status = 'completed') AS completed, "
            "  count(*) FILTER (WHERE status = 'failed') AS failed, "
            "  count(*) AS total, "
            "  coalesce(sum((result->>'cost_usd')::float) FILTER (WHERE status = 'completed'), 0) AS total_cost, "
            "  percentile_cont(0.5) WITHIN GROUP "
            "    (ORDER BY extract(epoch FROM completed_at - dispatched_at)) "
            "    FILTER (WHERE status = 'completed' AND dispatched_at IS NOT NULL AND completed_at IS NOT NULL) "
            "    AS median_duration, "
            "  percentile_cont(0.95) WITHIN GROUP "
            "    (ORDER BY extract(epoch FROM completed_at - dispatched_at)) "
            "    FILTER (WHERE status = 'completed' AND dispatched_at IS NOT NULL AND completed_at IS NOT NULL) "
            "    AS p95_duration "
            "FROM job_requests "
            "WHERE status IN ('completed', 'failed') "
            "AND completed_at >= :start AND completed_at < :end"
        ),
        {"start": start, "end": end},
    ).one()

    error_rows = session.execute(
        text(
            "SELECT coalesce(error_type, 'unknown') AS etype, count(*) AS cnt "
            "FROM job_requests "
            "WHERE status = 'failed' "
            "AND completed_at >= :start AND completed_at < :end "
            "GROUP BY error_type"
        ),
        {"start": start, "end": end},
    ).all()

    total = row.total or 0
    failed = row.failed or 0
    return HealthStats(
        completed=row.completed or 0,
        failed=failed,
        total=total,
        error_rate_pct=round(failed / total * 100, 1) if total else 0.0,
        total_cost_usd=round(float(row.total_cost or 0), 2),
        median_duration_s=round(float(row.median_duration), 1) if row.median_duration else None,
        p95_duration_s=round(float(row.p95_duration), 1) if row.p95_duration else None,
        errors_by_type={r.etype: r.cnt for r in error_rows},
    )


def _gather_submissions(session: Session, start: datetime, end: datetime) -> SubmissionStats:
    # New policy versions uploaded
    pv_rows = session.execute(
        text(
            "SELECT p.name AS policy_name, p.user_id, pv.version "
            "FROM policy_versions pv "
            "JOIN policies p ON p.id = pv.policy_id "
            "WHERE pv.created_at >= :start AND pv.created_at < :end "
            "ORDER BY pv.created_at"
        ),
        {"start": start, "end": end},
    ).all()
    new_policies = [f"{r.policy_name}:v{r.version}" for r in pv_rows]

    # New tournament entries (pool player joins)
    entry_count = session.execute(
        text("SELECT count(*) FROM pool_players WHERE created_at >= :start AND created_at < :end"),
        {"start": start, "end": end},
    ).scalar()

    # Active players per pool (current snapshot)
    active_rows = session.execute(
        text(
            "SELECT s.name || '/' || coalesce(pl.name, 'default') AS pool_label, "
            "  count(*) FILTER (WHERE NOT pp.retired) AS active "
            "FROM pool_players pp "
            "JOIN pools pl ON pl.id = pp.pool_id "
            "JOIN seasons s ON s.id = pl.season_id "
            "WHERE s.canonical = true AND s.disabled_at IS NULL "
            "GROUP BY pool_label"
        ),
    ).all()

    return SubmissionStats(
        new_policies=new_policies,
        new_tournament_entries=entry_count or 0,
        active_players_by_pool={r.pool_label: r.active for r in active_rows},
    )


def _leaderboard_snapshot(
    session: Session, pool_ids: list[UUID], before: datetime | None = None, top_n: int | None = 10
) -> dict[UUID, list[tuple[UUID, float, int, int]]]:
    """Build freeplay leaderboard rankings for given pools.

    Returns {pool_id: [(policy_version_id, score, match_count, rank), ...]}.
    Mirrors referees/base.py::get_freeplay_leaderboard_ranks_for_policy_ids
    (weighted scoring via num_agents/total_agents shares) but uses raw SQL for
    sync execution and adds an optional completed_at cutoff. Keep in sync if
    the canonical scoring formula changes.
    """
    if not pool_ids:
        return {}

    cutoff_clause = "AND m.completed_at < :before" if before else ""
    params: dict[str, Any] = {"pool_ids": [str(pid) for pid in pool_ids]}
    if before:
        params["before"] = before

    query = text(f"""
        WITH eligible_matches AS (
            SELECT m.id AS match_id
            FROM matches m
            JOIN job_requests jr ON jr.id = m.job_id
            JOIN match_players mp ON mp.match_id = m.id
            WHERE m.pool_id = ANY(CAST(:pool_ids AS uuid[]))
              AND m.status = 'completed'
              AND jr.result->>'episode_id' IS NOT NULL
              {cutoff_clause}
            GROUP BY m.id
            HAVING count(*) FILTER (WHERE mp.score IS NULL) = 0
        ),
        match_rows AS (
            SELECT
                m.pool_id,
                m.id AS match_id,
                pp.policy_version_id,
                mp.score,
                CAST(ep.num_agents AS float) AS num_agents,
                sum(CAST(ep.num_agents AS float)) OVER (PARTITION BY m.id) AS total_agents
            FROM matches m
            JOIN eligible_matches em ON em.match_id = m.id
            JOIN job_requests jr ON jr.id = m.job_id
            JOIN match_players mp ON mp.match_id = m.id
            JOIN pool_players pp ON pp.id = mp.pool_player_id
            JOIN episode_policies ep
              ON ep.episode_id = CAST(jr.result->>'episode_id' AS uuid)
             AND ep.policy_version_id = pp.policy_version_id
            WHERE mp.score IS NOT NULL
              AND ep.num_agents IS NOT NULL
        ),
        aggregated AS (
            SELECT
                pool_id,
                policy_version_id,
                sum(score * num_agents / total_agents)
                  / nullif(sum(num_agents / total_agents), 0) AS score,
                count(DISTINCT match_id) AS match_count
            FROM match_rows
            GROUP BY pool_id, policy_version_id
        ),
        ranked AS (
            SELECT
                pool_id,
                policy_version_id,
                score,
                match_count,
                row_number() OVER (PARTITION BY pool_id ORDER BY score DESC) AS rank
            FROM aggregated
        )
        SELECT pool_id, policy_version_id, score, match_count, rank
        FROM ranked
        {"WHERE rank <= :top_n" if top_n is not None else ""}
        ORDER BY pool_id, rank
    """)
    if top_n is not None:
        params["top_n"] = top_n

    rows = session.execute(query, params).all()
    result: dict[UUID, list[tuple[UUID, float, int, int]]] = {}
    for pool_id, pv_id, score, match_count, rank in rows:
        result.setdefault(UUID(str(pool_id)), []).append((UUID(str(pv_id)), float(score), int(match_count), int(rank)))
    return result


def _gather_leaderboards(session: Session, start: datetime, end: datetime, top_n: int = 10) -> list[PoolLeaderboard]:
    """Build leaderboard snapshots at two cutoffs and compute rank deltas."""
    # Find active freeplay pools
    pool_rows = session.execute(
        text(
            "SELECT pl.id, s.name AS season_name, coalesce(pl.name, 'default') AS pool_name "
            "FROM pools pl "
            "JOIN seasons s ON s.id = pl.season_id "
            "WHERE s.canonical = true AND s.disabled_at IS NULL "
            "AND s.team_tournament_config IS NULL"
        ),
    ).all()

    if not pool_rows:
        return []

    pool_ids = [r.id for r in pool_rows]
    pool_meta = {r.id: (r.season_name, r.pool_name) for r in pool_rows}

    # Snapshot at end of yesterday (today boundary) and end of day-before-yesterday.
    # The previous snapshot uses a generous bound (top_n * 10) so we can compute
    # accurate rank deltas for policies that moved into the top N from below.
    current = _leaderboard_snapshot(session, pool_ids, before=end, top_n=top_n)
    previous = _leaderboard_snapshot(session, pool_ids, before=start, top_n=top_n * 10)

    # Load policy names
    all_pv_ids: set[UUID] = set()
    for entries in [*current.values(), *previous.values()]:
        for pv_id, _, _, _ in entries:
            all_pv_ids.add(pv_id)

    pv_names = _load_policy_names(session, all_pv_ids)

    leaderboards = []
    for pool_id in pool_ids:
        season_name, pool_name = pool_meta[pool_id]
        cur_entries = current.get(pool_id, [])
        prev_ranks: dict[UUID, int] = {}
        for pv_id, _, _, rank in previous.get(pool_id, []):
            prev_ranks[pv_id] = rank

        entries = []
        for pv_id, score, match_count, rank in cur_entries:
            prev_rank = prev_ranks.get(pv_id)
            rank_delta = (prev_rank - rank) if prev_rank is not None else None
            entries.append(
                LeaderboardEntry(
                    rank=rank,
                    policy_name=pv_names.get(pv_id, str(pv_id)[:8]),
                    score=round(score, 1),
                    match_count=match_count,
                    rank_delta=rank_delta,
                )
            )
        leaderboards.append(PoolLeaderboard(pool_name=pool_name, season_name=season_name, entries=entries))

    return leaderboards


def _load_policy_names(session: Session, pv_ids: set[UUID]) -> dict[UUID, str]:
    if not pv_ids:
        return {}
    rows = session.execute(
        text(
            "SELECT pv.id, p.name || '\\:v' || pv.version AS label "
            "FROM policy_versions pv JOIN policies p ON p.id = pv.policy_id "
            "WHERE pv.id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": [str(pid) for pid in pv_ids]},
    ).all()
    return {UUID(str(r.id)): r.label for r in rows}


def _gather_matches(session: Session, start: datetime, end: datetime) -> MatchStats:
    rows = session.execute(
        text(
            "SELECT s.name || '/' || coalesce(pl.name, 'default') AS pool_label, count(*) AS cnt "
            "FROM matches m "
            "JOIN pools pl ON pl.id = m.pool_id "
            "JOIN seasons s ON s.id = pl.season_id "
            "WHERE m.status = 'completed' "
            "AND m.completed_at >= :start AND m.completed_at < :end "
            "GROUP BY pool_label"
        ),
        {"start": start, "end": end},
    ).all()

    by_pool = {r.pool_label: r.cnt for r in rows}
    return MatchStats(
        total_completed=sum(by_pool.values()),
        by_pool=by_pool,
    )


# ---------------------------------------------------------------------------
# Report formatting
# ---------------------------------------------------------------------------


def _pluralize(word: str, count: int) -> str:
    if count == 1:
        return word
    if word.endswith("s") or word.endswith("sh") or word.endswith("ch") or word.endswith("x"):
        return word + "es"
    return word + "s"


def _fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return "N/A"
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s"


def format_report(report: DailyReport) -> str:
    h = report.health
    s = report.submissions
    m = report.matches

    day = datetime.fromisoformat(report.date)
    day_name = day.strftime("%A")

    lines = [
        f"## {report.date} ({day_name})",
        "",
        "### Health",
        f"- Jobs: {h.completed} completed, {h.failed} failed ({h.error_rate_pct}% error rate)",
        f"- Cost: ${h.total_cost_usd:.2f}",
        f"- Median duration: {_fmt_duration(h.median_duration_s)} | P95: {_fmt_duration(h.p95_duration_s)}",
    ]
    if h.errors_by_type:
        sorted_errors = sorted(h.errors_by_type.items(), key=lambda x: -x[1])
        error_parts = [f"{cnt} {_pluralize(etype, cnt)}" for etype, cnt in sorted_errors]
        lines.append(f"- Errors: {', '.join(error_parts)}")
    else:
        lines.append("- Errors: none")

    lines.append("")
    lines.append("### Submissions")
    if s.new_policies:
        lines.append(f"- {len(s.new_policies)} new policies uploaded ({', '.join(s.new_policies[:10])})")
        if len(s.new_policies) > 10:
            lines.append(f"  ... and {len(s.new_policies) - 10} more")
    else:
        lines.append("- No new policies uploaded")
    lines.append(f"- {s.new_tournament_entries} new tournament entries")
    if s.active_players_by_pool:
        for pool, count in sorted(s.active_players_by_pool.items()):
            lines.append(f"- {pool}: {count} active players")

    for lb in report.leaderboards:
        lines.append("")
        lines.append(f"### Leaderboard ({lb.season_name}/{lb.pool_name})")
        if lb.entries:
            lines.append("| Rank | Policy | Score | Matches | Change |")
            lines.append("|------|--------|-------|---------|--------|")
            for e in lb.entries:
                if e.rank_delta is None:
                    delta = "NEW"
                elif e.rank_delta > 0:
                    delta = f"+{e.rank_delta}"
                elif e.rank_delta < 0:
                    delta = str(e.rank_delta)
                else:
                    delta = "—"
                lines.append(f"| {e.rank} | {e.policy_name} | {e.score} | {e.match_count} | {delta} |")
        else:
            lines.append("No matches completed yet.")

    lines.append("")
    lines.append("### Matches")
    if m.total_completed:
        pool_parts = [f"{cnt} in {pool}" for pool, cnt in sorted(m.by_pool.items(), key=lambda x: -x[1])]
        lines.append(f"- {m.total_completed} completed ({', '.join(pool_parts)})")
    else:
        lines.append("- No matches completed")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Google Docs integration
# ---------------------------------------------------------------------------


def _build_doc_requests(report: DailyReport, tab_id: str) -> list[dict[str, Any]]:
    """Build Google Docs API requests with proper formatting for the report.

    All text must be inserted first (at index 1, in reverse order since each
    insert shifts subsequent content), then formatting is applied by character
    ranges. We build the content bottom-up and track indices for styling.
    """
    # Simpler approach: insert all text first, then apply formatting.
    # Build the full text and collect ranges to format.
    sections: list[str] = []
    headings: list[tuple[int, int, str]] = []  # (start, end, style)
    bold_ranges: list[tuple[int, int]] = []

    def _add_heading(text: str, style: str = "HEADING_2") -> None:
        start = sum(len(s) for s in sections) + 1  # +1 for doc start index
        sections.append(text + "\n")
        headings.append((start, start + len(text), style))
        bold_ranges.append((start, start + len(text)))

    def _add_line(text: str) -> None:
        sections.append(text + "\n")

    def _add_bold_line(label: str, value: str) -> None:
        start = sum(len(s) for s in sections) + 1
        sections.append(label + value + "\n")
        bold_ranges.append((start, start + len(label)))

    def _add_blank() -> None:
        sections.append("\n")

    h = report.health
    s = report.submissions
    m = report.matches

    day = datetime.fromisoformat(report.date)
    _add_heading(f"Tournament Report: {report.date} ({day.strftime('%A')})", "HEADING_1")
    _add_blank()

    # --- Executive Summary ---
    if h.error_rate_pct < 3.0:
        status_text = "Healthy"
    elif h.errors_by_type:
        top_error = max(h.errors_by_type.items(), key=lambda x: x[1])
        err_name = _pluralize(top_error[0], top_error[1])
        status_text = f"Watch — elevated failures driven by {top_error[1]} {err_name}"
    else:
        status_text = f"Watch — {h.error_rate_pct}% failure rate"
    _add_bold_line("Status: ", status_text)
    _add_line(f"Throughput: {m.total_completed:,} matches completed, ${h.total_cost_usd:.2f} spend")
    _add_line(f"Participation: {len(s.new_policies)} new policies, {s.new_tournament_entries} new entries")
    if h.error_rate_pct >= 3.0:
        top_error = max(h.errors_by_type.items(), key=lambda x: x[1]) if h.errors_by_type else ("unknown", 0)
        err_name = _pluralize(top_error[0], top_error[1])
        _add_line(f"Reliability: {h.error_rate_pct}% failure rate, {top_error[1]} {err_name}")
    else:
        _add_line(f"Reliability: {h.error_rate_pct}% failure rate")
    _add_blank()

    # --- Leaderboard highlights ---
    for lb in report.leaderboards:
        if lb.entries and lb.entries[0].match_count < 10:
            continue
        _add_heading(f"Leaderboard: {lb.season_name}/{lb.pool_name}", "HEADING_2")
        if lb.entries:
            # Show top 5
            for e in lb.entries[:5]:
                if e.rank_delta is None:
                    delta = " NEW"
                elif e.rank_delta > 0:
                    delta = f" \u2191{e.rank_delta}"
                elif e.rank_delta < 0:
                    delta = f" \u2193{abs(e.rank_delta)}"
                else:
                    delta = ""
                _add_bold_line(f"#{e.rank} ", f"{e.policy_name}: {e.score} ({e.match_count} games){delta}")
            # Callouts: new entrants, big movers
            new_entrants = [e for e in lb.entries[:10] if e.rank_delta is None]
            big_movers = [e for e in lb.entries[:10] if e.rank_delta is not None and abs(e.rank_delta) >= 3]
            if new_entrants:
                names = ", ".join(e.policy_name for e in new_entrants[:3])
                _add_line(f"New in top 10: {names}")
            if big_movers:
                for e in big_movers[:2]:
                    delta = e.rank_delta  # narrowed to int by list comprehension filter
                    assert delta is not None
                    direction = "up" if delta > 0 else "down"
                    _add_line(f"Big mover: {e.policy_name}, {direction} {abs(delta)} spots to #{e.rank}")
        else:
            _add_line("No matches completed yet.")
        _add_blank()

    # --- Platform Health ---
    _add_heading("Platform Health", "HEADING_2")
    _add_bold_line("Jobs: ", f"{h.completed:,} completed, {h.failed:,} failed ({h.error_rate_pct}%)")
    _add_bold_line("Cost: ", f"${h.total_cost_usd:.2f}")
    _add_bold_line("Latency: ", f"Median {_fmt_duration(h.median_duration_s)} | P95 {_fmt_duration(h.p95_duration_s)}")
    if h.errors_by_type:
        sorted_errors = sorted(h.errors_by_type.items(), key=lambda x: -x[1])
        error_parts = [f"{cnt} {_pluralize(etype, cnt)}" for etype, cnt in sorted_errors]
        _add_bold_line("Errors: ", ", ".join(error_parts))
    _add_blank()

    # --- Participation ---
    _add_heading("Participation", "HEADING_2")
    _add_bold_line("New policies: ", str(len(s.new_policies)))
    _add_bold_line("New tournament entries: ", str(s.new_tournament_entries))
    if s.active_players_by_pool:
        active_pools = sorted(
            [(pool, count) for pool, count in s.active_players_by_pool.items() if count > 0],
            key=lambda x: -x[1],
        )
        total_players = sum(c for _, c in active_pools)
        top3 = ", ".join(f"{pool} ({count})" for pool, count in active_pools[:3])
        _add_bold_line("Active players: ", f"{total_players} across {len(active_pools)} pools ({top3})")
    _add_blank()

    # --- Matches (grouped by season, descending) ---
    # Test seasons count toward total throughput but aren't shown in breakdown
    _add_heading("Match Volume", "HEADING_2")
    if m.total_completed:
        _add_bold_line(f"{m.total_completed:,} matches completed", "")
        _add_blank()
        # Group by season
        season_pools: dict[str, list[tuple[str, int]]] = {}
        test_total = 0
        for pool_label, cnt in m.by_pool.items():
            parts = pool_label.split("/", 1)
            season = parts[0] if len(parts) > 1 else "other"
            pool = parts[1] if len(parts) > 1 else pool_label
            if season.startswith("test"):
                test_total += cnt
                continue
            season_pools.setdefault(season, []).append((pool, cnt))
        # Sort seasons by total matches descending
        sorted_seasons = sorted(
            season_pools.items(),
            key=lambda x: sum(c for _, c in x[1]),
            reverse=True,
        )
        for season, pools in sorted_seasons:
            season_total = sum(c for _, c in pools)
            _add_bold_line(f"{season}: ", f"{season_total:,}")
            for pool, cnt in sorted(pools, key=lambda x: -x[1]):
                _add_line(f"  {pool}: {cnt:,}")
        if test_total:
            _add_bold_line("Test seasons: ", f"{test_total:,}")
    else:
        _add_line("No matches completed")

    # --- Build requests ---
    full_text = "".join(sections)
    requests: list[dict[str, Any]] = []

    # 1. Insert all text
    requests.append(
        {
            "insertText": {
                "location": {"index": 1, "tabId": tab_id},
                "text": full_text,
            }
        }
    )

    # 2. Apply heading styles
    for start, end, style in headings:
        requests.append(
            {
                "updateParagraphStyle": {
                    "range": {"startIndex": start, "endIndex": end + 1, "tabId": tab_id},
                    "paragraphStyle": {"namedStyleType": style},
                    "fields": "namedStyleType",
                }
            }
        )

    # 3. Apply bold ranges
    for start, end in bold_ranges:
        requests.append(
            {
                "updateTextStyle": {
                    "range": {"startIndex": start, "endIndex": end, "tabId": tab_id},
                    "textStyle": {"bold": True},
                    "fields": "bold",
                }
            }
        )

    return requests


def _write_to_google_doc(doc_id: str, report: DailyReport, credentials_json: str) -> None:
    from google.oauth2.service_account import Credentials  # noqa: PLC0415
    from googleapiclient.discovery import build  # noqa: PLC0415

    creds_info = json.loads(credentials_json)
    creds = Credentials.from_service_account_info(
        creds_info,
        scopes=["https://www.googleapis.com/auth/documents"],
    )
    service = build("docs", "v1", credentials=creds)

    day = datetime.fromisoformat(report.date)
    tab_title = f"{report.date} ({day.strftime('%A')})"

    # Check if tab already exists (re-run for same date)
    doc = service.documents().get(documentId=doc_id, includeTabsContent=True).execute()
    existing_tab_id: str | None = None
    for tab in doc.get("tabs", []):
        if tab.get("tabProperties", {}).get("title") == tab_title:
            existing_tab_id = tab["tabProperties"]["tabId"]
            break

    if existing_tab_id:
        # Delete old tab and recreate
        service.documents().batchUpdate(
            documentId=doc_id,
            body={"requests": [{"deleteTab": {"tabId": existing_tab_id}}]},
        ).execute()
        logger.info("Deleted existing tab '%s' for re-run", tab_title)

    # Create new tab
    response = (
        service.documents()
        .batchUpdate(
            documentId=doc_id,
            body={"requests": [{"addDocumentTab": {"tabProperties": {"title": tab_title}}}]},
        )
        .execute()
    )
    new_tab_id = response["replies"][0]["addDocumentTab"]["tabProperties"]["tabId"]

    # Write formatted content
    requests = _build_doc_requests(report, new_tab_id)
    service.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()
    logger.info("Created tab '%s' in Google Doc %s", tab_title, doc_id)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def generate_report(date_str: str, top_n: int = 10) -> DailyReport:
    day = datetime.fromisoformat(date_str).replace(tzinfo=UTC)
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    engine = create_engine(get_sync_db_url(read_only=True), pool_size=2)
    with Session(engine) as session:
        health = _gather_health_stats(session, start, end)
        submissions = _gather_submissions(session, start, end)
        leaderboards = _gather_leaderboards(session, start, end, top_n=top_n)
        matches = _gather_matches(session, start, end)
    engine.dispose()

    return DailyReport(
        date=date_str,
        health=health,
        submissions=submissions,
        leaderboards=leaderboards,
        matches=matches,
    )


def _fetch_secret(secret_id: str) -> str:
    result = subprocess.run(
        [
            "aws",
            "secretsmanager",
            "get-secret-value",
            "--secret-id",
            secret_id,
            "--query",
            "SecretString",
            "--output",
            "text",
            "--region",
            SECRETS_REGION,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"warning: failed to fetch secret {secret_id}: {result.stderr.strip()}", file=sys.stderr)
        return ""
    return result.stdout.strip()


def _ensure_secrets() -> None:
    for env_key, secret_id in SECRET_IDS.items():
        if os.environ.get(env_key):
            continue
        value = _fetch_secret(secret_id)
        if value:
            os.environ[env_key] = value


def _resolve_credentials(args: argparse.Namespace) -> str:
    if args.credentials:
        with open(args.credentials) as f:
            return f.read()
    value = os.environ.get("GOOGLE_CREDENTIALS_JSON", "")
    if not value:
        raise RuntimeError("No credentials: pass --credentials <path> or set GOOGLE_CREDENTIALS_JSON")
    # env var may be a file path (local usage) or JSON content (from Secrets Manager)
    if not value.startswith("{"):
        with open(value) as f:
            return f.read()
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate daily tournament report")
    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    parser.add_argument("--date", default=yesterday, help="Report date (YYYY-MM-DD, default: yesterday)")
    parser.add_argument("--top-n", type=int, default=10, help="Top N leaderboard entries (default: 10)")
    parser.add_argument("--doc-id", default=None, help="Google Doc ID")
    parser.add_argument("--credentials", default=None, help="Google service account JSON file path")
    parser.add_argument("--dry-run", action="store_true", help="Print report to stdout without writing to Google")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Output raw JSON instead of formatted text")
    args = parser.parse_args()

    report = generate_report(args.date, top_n=args.top_n)

    if args.as_json:
        print(json.dumps(report.model_dump(), indent=2, default=str))
        return

    formatted = format_report(report)
    print(formatted)

    if args.dry_run:
        return

    if not args.doc_id:
        _ensure_secrets()

    doc_id = args.doc_id or os.environ.get("TOURNAMENT_REPORT_DOC_ID", "")
    if not doc_id:
        logger.info("No --doc-id and TOURNAMENT_REPORT_DOC_ID not set, printing to stdout only")
        return

    credentials_json = _resolve_credentials(args)
    _write_to_google_doc(doc_id, report, credentials_json)


if __name__ == "__main__":
    main()
