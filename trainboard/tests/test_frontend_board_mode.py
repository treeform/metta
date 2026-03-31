from pathlib import Path

from metta.trainingboard.local.backend.server import FRONTEND_ROOT


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_template_defaults_to_board_mode_ui() -> None:
    template = _read(FRONTEND_ROOT / "templates" / "index.html")

    assert "Operator Notes &amp; Run Links" in template
    assert 'id="analysisFeedList"' in template
    assert "Top Bets: Now / Next / Later" in template
    assert 'class="hero-top-grid"' in template
    assert ">Snapshot<" in template
    assert 'class="hero-metric-legend"' in template
    assert "1-6 impact | S/T/F/D/M/R execution" in template
    assert 'id="topBetsBuckets"' in template
    assert 'id="scoringMode"' in template
    assert "45s refresh" in template
    assert 'id="refreshButton"' not in template
    assert 'id="pipelineHealthCards"' in template
    assert 'id="searchCoverageList"' in template
    assert 'id="meaningfulResultsSummary"' in template
    assert 'id="pipelineAssessmentCards"' in template
    assert 'id="pipelineBaselineSummary"' in template
    assert 'id="researchFunnelStages"' in template
    assert 'id="researchProgramsMeta"' in template
    assert 'id="researchProgramsList"' in template
    assert 'id="trainingRunsControls"' in template
    assert 'id="trainingRunsChart"' in template
    assert 'id="trainingRunsList"' not in template
    assert 'id="statusRange"' in template
    assert 'id="statusNormalization"' in template
    assert 'id="statusTrainingRuns"' in template
    assert 'id="statusPrograms"' in template
    assert 'class="hero-status-grid"' in template
    assert "https://cdn.jsdelivr.net/npm/chart.js" in template
    assert "Weights &amp; Biases training runs by day." in template
    assert "writeups into decision-ready experiment cards." in template
    assert "Raw note threads and attached runs stay here in timeline order." in template


def test_app_enables_auto_refresh_and_buckets() -> None:
    app_js = _read(FRONTEND_ROOT / "static" / "app.js")

    assert "const AUTO_REFRESH_MS = 45_000" in app_js
    assert "HOT_RELOAD_MS" not in app_js
    assert "window.setInterval" in app_js
    assert "withBasePath(" in app_js
    assert "/api/v1/board" in app_js
    assert "const scoringNode = document.getElementById('scoringMode')" in app_js
    assert "generatedNode.textContent = `updated" in app_js
    assert "scoringNode.textContent = scoringSummary" in app_js
    assert "bucketHtml('Now', 'now', nowTasks, impactMetrics, executionMetrics)" in app_js
    assert "bucketHtml('Next', 'next', nextTasks, impactMetrics, executionMetrics)" in app_js
    assert "bucketHtml('Later', 'later', laterTasks, impactMetrics, executionMetrics)" in app_js
    assert "const pipeline = board.pipeline || {}" in app_js
    assert "renderPipelineSnapshot(pipeline)" in app_js
    assert "const funnel = board.research_funnel || {}" in app_js
    assert "renderResearchFunnel(funnel)" in app_js
    assert "const researchPrograms = board.research_programs || {}" in app_js
    assert "renderResearchPrograms(researchPrograms)" in app_js
    assert "const pipelineAudit = board.pipeline_audit || {}" in app_js
    assert "renderPipelineAudit(pipelineAudit)" in app_js
    assert "renderPipelineAssessments(pipeline)" in app_js
    assert "const trainingDashboard = board.training_dashboard || {}" in app_js
    assert "renderTrainingDashboard(trainingDashboard)" in app_js
    assert "renderTrainingRunsChart(filteredJobs)" in app_js
    assert "function renderHeroSummary(context)" in app_js
    assert "renderHeroSummary(latestBoardContext)" in app_js
    assert "function renderSummaryFeed(feed)" in app_js
    assert "renderSummaryFeed(latestBoardContext.summaryFeed)" in app_js
    assert "TRAINING_RANGE_OPTIONS" in app_js
    assert "const DEFAULT_TRAINING_RANGE = 'week'" in app_js
    assert "TRAINING_NORMALIZATION_OPTIONS" in app_js
    assert "selectedTrainingNormalization" in app_js
    assert 'data-expand-label="${escapeHtml(label)}"' in app_js
    assert "groupSummaryFeedPosts(orderedPosts)" in app_js
    assert "const entries = groupedPosts.map(summaryFeedRowHtml).filter(Boolean)" in app_js
    assert "buildHatchPattern" in app_js
    assert 'aria-label="W&B training runs over time"' in app_js
    assert "No W&B training runs in this time range." in app_js
    assert "No chartable W&B run data in this time range." in app_js
    assert "W&B training snapshot is unavailable." in app_js


def test_app_uses_uniform_three_column_summary_rows() -> None:
    app_js = _read(FRONTEND_ROOT / "static" / "app.js")
    template = _read(FRONTEND_ROOT / "templates" / "index.html")

    assert "function summaryFeedRowHtml(group)" in app_js
    assert "groupSummaryFeedPosts(orderedPosts)" in app_js
    assert "Training Run N/A" in app_js
    assert "No linked training run yet." in app_js
    assert "No linked operator note yet." in app_js
    assert "const command = escapeHtml(primaryRun?.command || 'N/A')" in app_js
    assert "const metricLabel = escapeHtml(primaryRun?.metric_label || 'Junction held')" in app_js
    assert "const metricValue = escapeHtml(primaryRun?.metric_value || 'N/A')" in app_js
    assert "const runHeader = primaryRun" in app_js
    assert "const isSyntheticTrainingGroup = threadSource.startsWith('training-group:')" in app_js
    assert "related training runs" in app_js
    assert (
        "const summaryHeader = escapeHtml("
        "primaryNarrative?.header || primaryRun?.summary_header || 'Summary N/A'"
        ")" in app_js
    )
    assert (
        "const summaryBody = escapeHtml("
        "primaryNarrative?.body || primaryRun?.summary_body || 'No linked operator note yet.'"
        ")" in app_js
    )
    assert ".feed-item-run" in template
    assert ".feed-thread-row" in template
    assert ".feed-thread-rail" in template
    assert ".feed-thread-metric-value" in template
    assert ".feed-status-chip" in template
    assert ".feed-run-command" in template


def test_app_renders_all_twelve_task_metrics_for_top_bets() -> None:
    app_js = _read(FRONTEND_ROOT / "static" / "app.js")
    template = _read(FRONTEND_ROOT / "templates" / "index.html")

    assert "IMPACT_METRIC_META" in app_js
    assert "EXECUTION_METRIC_META" in app_js
    assert "task.axis_scores || {}" in app_js
    assert "task.execution_scores || {}" in app_js
    assert 'class="bet-metrics"' in app_js
    assert ".bet-metrics" in template
    assert ".metric-pill" in template
    assert "notes_excerpt" in app_js
    assert "expand-toggle" in app_js


def test_feed_links_only_allow_http_schemes() -> None:
    app_js = _read(FRONTEND_ROOT / "static" / "app.js")
    template = _read(FRONTEND_ROOT / "templates" / "index.html")

    assert 'class="feed-list"' in template
    assert "No feed updates yet." in template
    assert "function safeHttpUrl(value)" in app_js
    assert "if (!/^https?:\\/\\//i.test(raw)) {" in app_js
    assert "function feedLinkHtml(post, fallbackLabel = 'View details')" in app_js
    assert "const linkUrl = safeHttpUrl(post?.link_url)" in app_js


def test_training_focus_dashboard_uses_single_experiment_card_surface() -> None:
    app_js = _read(FRONTEND_ROOT / "static" / "app.js")
    template = _read(FRONTEND_ROOT / "templates" / "index.html")

    assert "function focusExperimentCardHtml(experiment)" in app_js
    assert "function focusGoalGroupHtml(group)" not in app_js
    assert "const experiments = goalGroups.flatMap((group) => group?.experiments || [])" in app_js
    assert "groupsRoot.innerHTML = experiments.map(focusExperimentCardHtml).join('')" in app_js
    assert "badge: 'note', label: 'Note'" in app_js
    assert 'class="focus-experiment-grid" id="trainingFocusGoals"' in template
    assert ".feed-kind-badge.note" in template
