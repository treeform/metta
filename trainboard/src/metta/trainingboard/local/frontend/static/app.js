const AUTO_REFRESH_MS = 45_000
const BETS_PER_BUCKET = 5
let isRefreshing = false
const BASE_PATH = readBasePath()
const TRAINING_RANGE_OPTIONS = [
  { id: 'week', label: 'Week', days: 7 },
  { id: 'month', label: 'Month', days: 30 },
  { id: 'three_months', label: '3 Months', days: 90 },
  { id: 'all', label: 'All Time', days: null },
]
const TRAINING_NORMALIZATION_OPTIONS = [
  { id: 'compute', label: 'Compute', unit: 'compute-hours' },
  { id: 'wall_clock', label: 'Wall Clock', unit: 'hours' },
]
const TRAINING_STATUS_SERIES = [
  { key: 'SUCCEEDED', label: 'Succeeded', colorVar: '--focus' },
  { key: 'FAILED', label: 'Failed', colorVar: '--danger' },
  { key: 'RUNNING', label: 'Running', colorVar: '--focus-2' },
  { key: 'CANCELLED', label: 'Cancelled', colorVar: '--muted' },
  { key: 'OTHER', label: 'Other', colorVar: '--line' },
]
const DEFAULT_TRAINING_FOCUS_TIMING_NOTE =
  'Human time, LLM loop time, and frustration are not instrumented in the current snapshot.'
const FOCUS_PLACEHOLDER_TEXTS = new Set([
  'goal not captured in the linked note yet.',
  'run metadata only.',
  'linked note does not summarize the findings yet.',
  'linked note does not translate the result into plain english yet.',
  'no linked operator writeup yet; this card is derived from run metadata.',
  'not captured yet.',
  'untracked',
])
const DEFAULT_TRAINING_RANGE = 'week'
const DEFAULT_TRAINING_NORMALIZATION = 'compute'
const TRAINING_RUN_ROW_LIMIT = 8
const RELATIVE_ACCELERATOR_SCALE = {
  H100: 4.0,
  H200: 4.5,
  A100: 2.4,
  V100: 1.25,
  L40S: 1.7,
  L4: 1.0,
  A10G: 0.8,
  T4: 0.35,
}
let selectedTrainingRange = DEFAULT_TRAINING_RANGE
let selectedTrainingNormalization = DEFAULT_TRAINING_NORMALIZATION
let trainingRunsChart = null
const hatchPatternCache = new Map()
let latestBoardContext = null

function readBasePath() {
  const meta = document.querySelector('meta[name="trainboard-base-path"]')
  if (!meta) return ''
  const raw = (meta.getAttribute('content') || '').trim()
  if (!raw || raw === '/') return ''
  return raw.endsWith('/') ? raw.slice(0, -1) : raw
}

function withBasePath(path) {
  if (path.startsWith('http://') || path.startsWith('https://')) return path
  if (!BASE_PATH) return path
  return path === '/' ? BASE_PATH : `${BASE_PATH}${path}`
}

function escapeHtml(value) {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function safeHttpUrl(value) {
  const raw = String(value || '').trim()
  if (!raw) {
    return ''
  }
  if (!/^https?:\/\//i.test(raw)) {
    return ''
  }
  return raw
}

function setStatus(text, isError = false) {
  const node = document.getElementById('status')
  if (!node) {
    return
  }
  node.textContent = text
  if (isError) {
    node.classList.add('error')
  } else {
    node.classList.remove('error')
  }
}

function formatDate(value) {
  if (!value) {
    return '-'
  }
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) {
    return String(value)
  }
  return parsed.toLocaleString()
}

function formatNumber(value, digits = 2) {
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric.toFixed(digits) : '-'
}

function formatPercent(value, digits = 1) {
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    return '-'
  }
  return `${(numeric * 100).toFixed(digits)}%`
}

function compactPrinciple(principle) {
  const parenthetical = /\(([^)]+)\)\s*$/.exec(principle || '')
  if (parenthetical) {
    return parenthetical[1]
  }
  return String(principle || '')
}

const IMPACT_METRIC_META = {
  experience_parallelism: { short: '1', long: '1. Experience-Level Parallelism' },
  experience_quality: { short: '2', long: '2. Experience Quality' },
  loss_parallelism: { short: '3', long: '3. Loss-Level Parallelism' },
  loss_signal_quality: { short: '4', long: '4. Loss Signal Quality' },
  parameter_parallelism: { short: '5', long: '5. Parameter-Level Parallelism' },
  hyperparameter_quality: { short: '6', long: '6. Hyperparameter Quality' },
}

const EXECUTION_METRIC_META = {
  simplicity: { short: 'S', long: 'Simplicity' },
  time_to_implement: { short: 'T', long: 'Time to Implement' },
  failure_likelihood: { short: 'F', long: 'Failure Likelihood' },
  dependency_load: { short: 'D', long: 'Dependency Load' },
  measurement_speed: { short: 'M', long: 'Measurement Speed' },
  reversibility: { short: 'R', long: 'Reversibility' },
}

function axisPanelHtml(panel) {
  const hasEvidence = Number(panel.evidence_count) > 0
  const wins = panel.best_wins
    .map((win) => {
      return `
        <li>
          <span class="label">${escapeHtml(win.name)}</span>
          <span class="mult">×${formatNumber(win.expected_multiplier)}</span>
          <span class="meta">${escapeHtml(win.summary)}</span>
        </li>
      `
    })
    .join('')
  const evidenceItems = (panel.evidence_titles || [])
    .slice(0, 3)
    .map((title) => `<span class="evidence-chip">${escapeHtml(title)}</span>`)
    .join('')
  const evidenceHtml =
    hasEvidence && evidenceItems
      ? `<div class="evidence-inline"><span class="evidence-label">Evidence</span>${evidenceItems}</div>`
      : ''
  const winsHtml = hasEvidence ? `<ul class="wins">${wins}</ul>` : ''

  return `
    <article class="panel">
      <div class="panel-title-line">
        <h2>${panel.index}. ${escapeHtml(panel.title)}</h2>
        <span class="panel-ev">Ev ${Number(panel.evidence_count)}</span>
        <span class="panel-tagline">${escapeHtml(compactPrinciple(panel.principle))}</span>
      </div>
      ${evidenceHtml}
      ${winsHtml}
    </article>
  `
}

function metricPillHtml(label, value, title) {
  return `
    <span class="metric-pill" title="${escapeHtml(title)}">
      <span class="metric-label">${escapeHtml(label)}</span>
      <span class="metric-value">${formatNumber(value, 2)}</span>
    </span>
  `
}

function betItemHtml(task, impactMetrics, executionMetrics) {
  const axisNames = {
    experience_parallelism: 'Experience Parallelism',
    experience_quality: 'Experience Quality',
    loss_parallelism: 'Loss Parallelism',
    loss_signal_quality: 'Loss Signal Quality',
    parameter_parallelism: 'Parameter Parallelism',
    hyperparameter_quality: 'Hyperparameter Quality',
  }
  const primaryAxis = (task.top_axes || [])[0] || ''
  const axisLabel = axisNames[primaryAxis] || primaryAxis || 'Unmapped'
  const taskUrl = escapeHtml(task.permalink_url || '#')
  const taskTitle = escapeHtml(task.title || task.gid || 'Untitled task')
  const axisScores = task.axis_scores || {}
  const executionScores = task.execution_scores || {}
  const orderedImpactMetrics = impactMetrics && impactMetrics.length ? impactMetrics : Object.keys(IMPACT_METRIC_META)
  const orderedExecutionMetrics =
    executionMetrics && executionMetrics.length ? executionMetrics : Object.keys(EXECUTION_METRIC_META)
  const detailCopy = String(task.notes_excerpt || '').trim()
  const isExpandable = detailCopy.length > 0
  const metricPills = [
    ...orderedImpactMetrics.map((metricId) => {
      const meta = IMPACT_METRIC_META[metricId] || { short: metricId, long: metricId }
      return metricPillHtml(meta.short, axisScores[metricId], meta.long)
    }),
    ...orderedExecutionMetrics.map((metricId) => {
      const meta = EXECUTION_METRIC_META[metricId] || { short: metricId, long: metricId }
      return metricPillHtml(meta.short, executionScores[metricId], meta.long)
    }),
  ].join('')
  const detailHtml = isExpandable
    ? `
    <div class="expandable-content" data-expand-target>
      <div class="bet-detail-copy clamped">${escapeHtml(detailCopy || 'No operator notes captured for this task yet.')}</div>
      <div class="bet-score-grid">
        <div class="bet-score-card">
          <div class="bet-score-label">Priority</div>
          <div class="bet-score-value">${formatNumber(task.priority_score, 2)}</div>
        </div>
        <div class="bet-score-card">
          <div class="bet-score-label">Impact</div>
          <div class="bet-score-value">${formatNumber(task.impact_score, 2)}</div>
        </div>
        <div class="bet-score-card">
          <div class="bet-score-label">Feasibility</div>
          <div class="bet-score-value">${formatNumber(task.feasibility_score, 2)}</div>
        </div>
        <div class="bet-score-card">
          <div class="bet-score-label">Evidence</div>
          <div class="bet-score-value">${formatPercent(task.evidence_confidence, 0)}</div>
        </div>
      </div>
    </div>
  `
    : ''
  return `
    <li class="${isExpandable ? 'is-collapsible' : ''}">
      <div class="bet-axis">${escapeHtml(axisLabel)}</div>
      <div class="bet-title"><a href="${taskUrl}" target="_blank" rel="noopener noreferrer">${taskTitle}</a></div>
      <div class="bet-metrics">${metricPills}</div>
      ${detailHtml}
      ${isExpandable ? expandToggleHtml() : ''}
    </li>
  `
}

function bucketHtml(label, toneClass, tasks, impactMetrics, executionMetrics) {
  const items = tasks
    .map((task) => betItemHtml(task, impactMetrics, executionMetrics))
    .filter(Boolean)
    .join('')
  const content = items || '<li><div class="bet-meta">No bets available.</div></li>'
  return `
    <article class="bet-column ${toneClass}">
      <h3>${escapeHtml(label)}</h3>
      <ul class="bet-list">${content}</ul>
    </article>
  `
}

function healthCardHtml(label, value, meta = '') {
  return `
    <article class="health-card">
      <div class="health-label">${escapeHtml(label)}</div>
      <div class="health-value">${escapeHtml(String(value))}</div>
      <div class="health-meta">${escapeHtml(meta || '-')}</div>
    </article>
  `
}

function assessmentCardHtml(label, assessment) {
  const status = String(assessment?.status || 'not_measurable')
  const headline = assessment?.headline || 'Not measurable'
  const detail = assessment?.detail || '-'
  const statusLabel = status.replaceAll('_', ' ')
  return `
    <article class="assessment-card">
      <div class="assessment-title">${escapeHtml(label)}</div>
      <div class="assessment-status ${escapeHtml(status)}">${escapeHtml(statusLabel)}</div>
      <div class="assessment-headline">${escapeHtml(headline)}</div>
      <div class="assessment-detail">${escapeHtml(detail)}</div>
    </article>
  `
}

function kvRowHtml(label, value) {
  return `<li><span>${escapeHtml(label)}</span><strong>${escapeHtml(String(value))}</strong></li>`
}

function funnelStageHtml(label, value, ratio) {
  const numericRatio = Number.isFinite(Number(ratio)) ? Math.max(0, Math.min(1, Number(ratio))) : 0
  return `
    <article class="funnel-stage">
      <div class="funnel-stage-head">
        <span class="funnel-stage-title">${escapeHtml(label)}</span>
        <span class="funnel-stage-value">${escapeHtml(String(value))}</span>
      </div>
      <div class="funnel-progress"><span style="width: ${(numericRatio * 100).toFixed(1)}%"></span></div>
    </article>
  `
}

function formatDateOnly(value) {
  if (!value) return '-'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return String(value)
  return parsed.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

const KIND_STYLES = {
  analysis: { badge: 'analysis', label: 'Analysis' },
  experiment: { badge: 'experiment', label: 'Experiment' },
  training_run: { badge: 'training-run', label: 'Training Run' },
}

function kindStyle(kind) {
  const key = String(kind || '')
    .split('_')[0]
    .toLowerCase()
  return KIND_STYLES[key] || { badge: 'default', label: kind || 'Update' }
}

function expandToggleHtml(label = 'Expand', collapseLabel = 'Collapse') {
  return `<button type="button" class="expand-toggle" data-expand-toggle data-expand-label="${escapeHtml(label)}" data-collapse-label="${escapeHtml(collapseLabel)}">${escapeHtml(label)}</button>`
}

function feedTimestampMs(timestamp) {
  const parsed = new Date(timestamp)
  return Number.isFinite(parsed.getTime()) ? parsed.getTime() : 0
}

function trainingRunTimestampMs(job) {
  const seconds = Number(job?.submitted_at)
  return Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : 0
}

function trainingRunStatusTone(status) {
  const normalized = normalizeTrainingStatus(status)
  if (normalized === 'RUNNING') return 'running'
  if (normalized === 'SUCCEEDED') return 'succeeded'
  if (normalized === 'FAILED') return 'failed'
  if (normalized === 'CANCELLED') return 'cancelled'
  return 'default'
}

function prettyFeedKey(value) {
  return String(value || '')
    .replace(/^thread:/i, '')
    .replace(/^feed:/i, '')
    .replace(/[-_]+/g, ' ')
    .trim()
}

function trainingFeedPostInRange(post) {
  if (post.kind !== 'training_run') {
    return true
  }
  const range =
    TRAINING_RANGE_OPTIONS.find((option) => option.id === selectedTrainingRange) || TRAINING_RANGE_OPTIONS[1]
  if (range.days === null) {
    return true
  }
  const cutoffMs = Date.now() - range.days * 24 * 60 * 60 * 1000
  return feedTimestampMs(post.timestamp) >= cutoffMs
}

function feedLinkHtml(post, fallbackLabel = 'View details') {
  const linkUrl = safeHttpUrl(post?.link_url)
  if (!linkUrl) {
    return ''
  }
  const linkLabel = escapeHtml(post?.link_label || fallbackLabel)
  return `<div class="feed-item-link"><a href="${escapeHtml(linkUrl)}" target="_blank" rel="noopener noreferrer">${linkLabel} &rarr;</a></div>`
}

function groupSummaryFeedPosts(posts) {
  const groups = []
  const threadGroups = new Map()
  for (const post of posts) {
    if (!trainingFeedPostInRange(post)) {
      continue
    }
    const threadId = String(post.thread_id || '').trim()
    if (!threadId) {
      groups.push({ threadId: '', posts: [post] })
      continue
    }
    if (!threadGroups.has(threadId)) {
      const group = { threadId, posts: [] }
      threadGroups.set(threadId, group)
      groups.push(group)
    }
    threadGroups.get(threadId).posts.push(post)
  }
  return groups
}

function summaryFeedRowHtml(group) {
  const posts = group.posts || []
  const narrativePosts = posts.filter((post) => post.kind !== 'training_run')
  const runPosts = posts.filter((post) => post.kind === 'training_run')
  const primaryNarrative = narrativePosts[0] || null
  const primaryRun = runPosts[0] || null
  const firstPost = posts[0] || null
  if (!firstPost) {
    return ''
  }

  const threadSource = String(group.threadId || primaryNarrative?.thread_id || primaryRun?.thread_id || '').trim()
  const isSyntheticTrainingGroup = threadSource.startsWith('training-group:')
  const threadLabel = escapeHtml(prettyFeedKey(threadSource) || threadSource || 'standalone')
  const relatedCount = Math.max(0, posts.length - 1)
  const groupMeta = isSyntheticTrainingGroup
    ? `${runPosts.length} related training runs`
    : threadSource
      ? `Thread ${threadLabel} · ${relatedCount} linked`
      : 'Standalone entry'
  const railStatusMeta = isSyntheticTrainingGroup
    ? `${runPosts.length} grouped runs`
    : threadSource
      ? `Thread ${threadLabel}`
      : 'Standalone entry'

  const summaryTime = formatDateOnly(primaryNarrative?.timestamp || firstPost.timestamp)
  const summaryStyle = primaryNarrative ? kindStyle(primaryNarrative.kind) : { badge: 'default', label: 'Summary' }
  const summaryHeader = escapeHtml(primaryNarrative?.header || primaryRun?.summary_header || 'Summary N/A')
  const summaryBody = escapeHtml(primaryNarrative?.body || primaryRun?.summary_body || 'No linked operator note yet.')
  const isSummaryExpandable = String(primaryNarrative?.body || primaryRun?.summary_body || '').trim().length > 220
  const additionalNarratives = narrativePosts.slice(1)
  const secondaryTitles = additionalNarratives
    .slice(0, 2)
    .map((post) => escapeHtml(post.header || 'Untitled'))
    .join(' · ')
  const secondaryNarrativesHtml =
    additionalNarratives.length > 0
      ? `<div class="feed-thread-related-list">Also linked: ${secondaryTitles}${additionalNarratives.length > 2 ? ` +${additionalNarratives.length - 2} more` : ''}</div>`
      : ''
  const summaryLinkHtml = primaryNarrative ? feedLinkHtml(primaryNarrative, 'View note') : ''

  const statusKey = normalizeTrainingStatus(primaryRun?.status)
  const statusLabel = primaryRun ? statusKey.replaceAll('_', ' ') : 'N/A'
  const statusTone = primaryRun ? trainingRunStatusTone(primaryRun.status) : 'default'
  const runTime = primaryRun ? formatDate(primaryRun.timestamp) : 'N/A'
  const actor = escapeHtml(primaryRun?.actor || primaryRun?.meta?.[0] || 'N/A')
  const command = escapeHtml(primaryRun?.command || 'N/A')
  const metricLabel = escapeHtml(primaryRun?.metric_label || 'Junction held')
  const metricValue = escapeHtml(primaryRun?.metric_value || 'N/A')
  const extraRunsLabel =
    runPosts.length > 1 ? `<div class="feed-thread-related-list">${runPosts.length - 1} more runs linked</div>` : ''
  const runHeader = primaryRun
    ? trainingRunNameHtml({ job_name: primaryRun.header, wandb_url: primaryRun.link_url })
    : 'Training Run N/A'
  const runMeta = primaryRun ? actor : 'No linked training run yet.'
  const runLinkHtml = primaryRun ? feedLinkHtml(primaryRun, 'Open run') : ''

  return `
    <li class="feed-thread-row">
      <article class="feed-thread-card feed-thread-summary${isSummaryExpandable ? ' is-collapsible' : ''}">
        <div class="feed-item-top">
          <span class="feed-kind-badge ${summaryStyle.badge}">${escapeHtml(summaryStyle.label)}</span>
          <span class="feed-time">${summaryTime}</span>
        </div>
        <div class="feed-item-header">${summaryHeader}</div>
        <div class="feed-thread-group-meta">${groupMeta}</div>
        ${secondaryNarrativesHtml}
        <div class="feed-item-body${isSummaryExpandable ? ' clamped' : ''}" data-expand-target>${summaryBody}</div>
        ${isSummaryExpandable ? expandToggleHtml('Expand note', 'Collapse note') : ''}
        ${summaryLinkHtml}
      </article>
      <article class="feed-thread-card feed-thread-run${primaryRun ? ' feed-item-run' : ' feed-thread-placeholder'}">
        <div class="feed-item-top">
          <span class="feed-kind-badge training-run">Training Run</span>
          <span class="feed-status-chip ${statusTone}">${escapeHtml(statusLabel)}</span>
          <span class="feed-time">${escapeHtml(runTime)}</span>
        </div>
        <div class="feed-item-header">${runHeader}</div>
        <div class="feed-thread-group-meta">${runMeta}</div>
        ${extraRunsLabel}
        <div class="feed-run-detail-grid">
          <div class="feed-run-detail-card wide">
            <div class="feed-run-detail-label">Command</div>
            <code class="feed-run-command">${command}</code>
          </div>
        </div>
        ${runLinkHtml}
      </article>
      <aside class="feed-thread-rail">
        <div class="feed-thread-stat">
          <div class="feed-run-detail-label">Operator</div>
          <div class="feed-run-detail-value">${actor}</div>
          <div class="feed-run-detail-meta">${escapeHtml(runTime)}</div>
        </div>
        <div class="feed-thread-stat">
          <div class="feed-run-detail-label">Status</div>
          <div class="feed-run-detail-value">${escapeHtml(statusLabel)}</div>
          <div class="feed-run-detail-meta">${railStatusMeta}</div>
        </div>
        <div class="feed-thread-stat metric">
          <div class="feed-run-detail-label">Junction Held</div>
          <div class="feed-thread-metric-value">${metricValue}</div>
          <div class="feed-run-detail-meta">${metricLabel}</div>
        </div>
      </aside>
    </li>
  `
}

function wireExpandables(root) {
  if (!root) {
    return
  }
  root.querySelectorAll('[data-expand-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const container = button.closest('.is-collapsible')
      if (!container) {
        return
      }
      const target = container.querySelector('[data-expand-target]')
      const nextExpanded = !container.classList.contains('is-expanded')
      container.classList.toggle('is-expanded', nextExpanded)
      if (target) {
        target.classList.toggle('clamped', !nextExpanded)
      }
      const expandLabel = button.getAttribute('data-expand-label') || 'Expand'
      const collapseLabel = button.getAttribute('data-collapse-label') || 'Collapse'
      button.textContent = nextExpanded ? collapseLabel : expandLabel
    })
  })
}

function renderSummaryFeed(feed) {
  const listRoot = document.getElementById('analysisFeedList')
  if (!listRoot) return

  const orderedPosts = [...(feed?.posts || [])].sort(
    (left, right) => feedTimestampMs(right.timestamp) - feedTimestampMs(left.timestamp)
  )
  const groupedPosts = groupSummaryFeedPosts(orderedPosts)
  const entries = groupedPosts.map(summaryFeedRowHtml).filter(Boolean)

  if (entries.length === 0) {
    listRoot.innerHTML = '<li class="feed-empty">No feed updates yet.</li>'
    return
  }
  listRoot.innerHTML = entries.join('')
  wireExpandables(listRoot)
}

function renderPipelineSnapshot(pipeline) {
  const cardsRoot = document.getElementById('pipelineHealthCards')
  const coverageRoot = document.getElementById('searchCoverageList')
  const meaningfulRoot = document.getElementById('meaningfulResultsSummary')
  if (!cardsRoot || !coverageRoot || !meaningfulRoot) {
    return
  }

  if (!pipeline.available) {
    cardsRoot.innerHTML = healthCardHtml('Pipeline Metrics', 'Unavailable', (pipeline.notes || [])[0] || '-')
    coverageRoot.innerHTML = kvRowHtml('Status', 'Snapshot unavailable')
    meaningfulRoot.innerHTML = kvRowHtml('Status', 'Not measurable')
    return
  }

  const experiments = pipeline.experiments || {}
  const searchCoverage = pipeline.search_coverage || {}
  const meaningful = pipeline.meaningful_results || {}

  cardsRoot.innerHTML = [
    healthCardHtml('Running Now', Number(experiments.running_now || 0), 'active experiments'),
    healthCardHtml(
      '7d Starts (LB)',
      Number(experiments.starts_recent_7d_lower_bound || 0),
      'running + finished + crashed'
    ),
    healthCardHtml(
      '7d Crash Rate',
      formatPercent(experiments.crash_rate_recent_7d, 1),
      `${Number(experiments.crashed_recent_7d || 0)} crashed / ${Number(experiments.finished_recent_7d || 0)} finished`
    ),
    healthCardHtml('Stale Running', Number(experiments.running_stale_gt_14d || 0), 'older than 14 days'),
  ].join('')

  const familyRows = (searchCoverage.dominant_families_30d || [])
    .slice(0, 5)
    .map((item) => kvRowHtml(item.family, `${item.count} (${formatPercent(item.share, 1)})`))
  coverageRoot.innerHTML = [
    kvRowHtml('Unique families', Number(searchCoverage.unique_families_30d || 0)),
    kvRowHtml('Top-family share', formatPercent(searchCoverage.top_family_share_30d, 1)),
    kvRowHtml('Coverage entropy', formatNumber(searchCoverage.family_entropy_30d, 2)),
    ...familyRows,
  ].join('')

  meaningfulRoot.innerHTML = [
    kvRowHtml('Measurable', meaningful.measurable ? 'Yes' : 'No'),
    kvRowHtml('Primary metric', meaningful.primary_metric || '-'),
    kvRowHtml('Metric coverage', formatPercent(meaningful.primary_metric_coverage_ratio, 1)),
    kvRowHtml('Meaningful events (7d)', Number(meaningful.meaningful_events_7d || 0)),
    kvRowHtml('Meaningful events (30d)', Number(meaningful.meaningful_events_30d || 0)),
    kvRowHtml('Weekly meaningful rate', formatNumber(meaningful.weekly_meaningful_rate, 2)),
  ].join('')
}

function renderPipelineAssessments(pipeline) {
  const assessmentsRoot = document.getElementById('pipelineAssessmentCards')
  if (!assessmentsRoot) {
    return
  }

  if (!pipeline.available) {
    assessmentsRoot.innerHTML = assessmentCardHtml('Pipeline assessments', {
      status: 'not_measurable',
      headline: 'Live metrics are unavailable.',
      detail: (pipeline.notes || [])[0] || 'Pipeline snapshot unavailable.',
    })
    return
  }

  const assessments = pipeline.assessments || {}
  assessmentsRoot.innerHTML = [
    assessmentCardHtml('Concurrent experiments', assessments.concurrent_experiments),
    assessmentCardHtml('Search space coverage', assessments.search_space_coverage),
    assessmentCardHtml('Meaningful result cadence', assessments.meaningful_result_cadence),
  ].join('')
}

function renderResearchFunnel(funnel) {
  const stagesRoot = document.getElementById('researchFunnelStages')
  const summaryRoot = document.getElementById('researchFunnelSummary')
  if (!stagesRoot || !summaryRoot) {
    return
  }
  const stages = funnel.stages || {}
  const paperSelected = Number(stages.paper_selected || 0)
  const repoFound = Number(stages.author_repo_found || 0)
  const implemented = Number(stages.implemented_in_metta || 0)

  const repoRatio = paperSelected > 0 ? repoFound / paperSelected : 0
  const implRatio = paperSelected > 0 ? implemented / paperSelected : 0
  stagesRoot.innerHTML = [
    funnelStageHtml('Paper selected', paperSelected, 1),
    funnelStageHtml('Author repo found', repoFound, repoRatio),
    funnelStageHtml('Implemented in metta', implemented, implRatio),
  ].join('')

  summaryRoot.innerHTML = [
    kvRowHtml('Tasks total', Number(funnel.tasks_total || 0)),
    kvRowHtml(
      'LLM coverage',
      `${Number(funnel.llm_scored_tasks || 0)}/${Number(funnel.tasks_total || 0)} (${formatPercent(funnel.llm_coverage, 1)})`
    ),
    kvRowHtml('Paper signals', Number(funnel.paper_signal_tasks || 0)),
    kvRowHtml('Repo signals', Number(funnel.repo_signal_tasks || 0)),
    kvRowHtml('Implemented tasks', Number(funnel.implemented_tasks || 0)),
    kvRowHtml('Paper→Repo conv', formatPercent(stages.paper_to_repo_conversion, 1)),
    kvRowHtml('Repo→Impl conv', formatPercent(stages.repo_to_impl_conversion, 1)),
  ].join('')
}

function programMetricHtml(label, value) {
  return `
    <div class="program-metric">
      <div class="program-metric-label">${escapeHtml(label)}</div>
      <div class="program-metric-value">${escapeHtml(String(value))}</div>
    </div>
  `
}

function researchProgramHtml(program) {
  const sourceProjects = (program.source_project_gids || []).join(', ')
  const isExpandable = Boolean(sourceProjects || program.pi_source)
  return `
    <article class="program-card${isExpandable ? ' is-collapsible' : ''}">
      <div class="program-card-top">
        <div>
          <h3 class="program-title">${escapeHtml(program.program_name || program.program_id || 'Program')}</h3>
          <p class="program-meta">Human PI: ${escapeHtml(program.human_pi || 'Unassigned')}</p>
        </div>
        <span class="pill">${escapeHtml(String(program.task_count || 0))} tasks</span>
      </div>
      <div class="program-metrics">
        ${programMetricHtml('Experiments', Number(program.experiment_count || 0))}
        ${programMetricHtml('Interventions', Number(program.intervention_count || 0))}
        ${programMetricHtml('Implemented', Number(program.implemented_count || 0))}
        ${programMetricHtml('Papers', Number(program.papers_ingested_count || 0))}
        ${programMetricHtml('Tracked FLOPs', program.tracked_flops_label || 'Untracked')}
      </div>
      ${
        isExpandable
          ? `
        <div class="expandable-content" data-expand-target>
          <ul class="kv-list">
            <li><span>PI source</span><strong>${escapeHtml(program.pi_source || 'Unknown')}</strong></li>
            <li><span>Project IDs</span><strong>${escapeHtml(sourceProjects || '-')}</strong></li>
          </ul>
        </div>
        ${expandToggleHtml('Details')}`
          : ''
      }
    </article>
  `
}

function renderResearchPrograms(snapshot) {
  const listRoot = document.getElementById('researchProgramsList')
  const metaRoot = document.getElementById('researchProgramsMeta')
  if (!listRoot || !metaRoot) {
    return
  }

  const programs = snapshot?.programs || []
  metaRoot.textContent = `${Number(snapshot?.program_count || 0)} programs | ${Number(snapshot?.experiment_count || 0)} experiments | ${Number(snapshot?.papers_ingested_count || 0)} papers`

  if (programs.length === 0) {
    listRoot.innerHTML =
      '<article class="program-card"><div class="feed-empty">No research programs derived yet.</div></article>'
    return
  }

  listRoot.innerHTML = programs.map(researchProgramHtml).join('')
  wireExpandables(listRoot)
}

function renderPipelineAudit(audit) {
  const summaryRoot = document.getElementById('pipelineBaselineSummary')
  if (!summaryRoot) {
    return
  }
  if (!audit || !audit.generated_at) {
    summaryRoot.innerHTML = kvRowHtml('Status', 'Unavailable')
    return
  }

  const defaults = audit.cogsguard_train_defaults || {}
  const multiPolicy = audit.multi_policy || {}
  const launch = audit.launch_reliability || {}
  const inventory = audit.loss_inventory || {}
  summaryRoot.innerHTML = [
    kvRowHtml('Snapshot generated', formatDate(audit.generated_at)),
    kvRowHtml('Train command', defaults.command || '-'),
    kvRowHtml(
      'Cogsguard defaults',
      `${defaults.default_layout || '-'} / ${Number(defaults.default_num_agents || 0)} agents`
    ),
    kvRowHtml('Default losses', (defaults.default_losses || []).join(', ') || '-'),
    kvRowHtml('Multi-policy support', audit.supports_multi_policy_training ? 'Yes' : 'No'),
    kvRowHtml('Multi-policy example', multiPolicy.example_recipe || '-'),
    kvRowHtml('Example policies', (multiPolicy.example_policies || []).join(', ') || '-'),
    kvRowHtml('Launch auto-retry', launch.has_automatic_retry ? 'Enabled' : 'Not built-in'),
    kvRowHtml('Recipe loss keys', Number((inventory.recipe_loss_keys || []).length)),
  ].join('')
}

function cssVar(name, fallback) {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value || fallback
}

function buildHatchPattern(ctx, color, runCount) {
  const density = Math.max(1, Number(runCount) || 0)
  const spacing = density <= 1 ? 14 : density <= 3 ? 10 : density <= 6 ? 7 : 5
  const cacheKey = `${color}:${spacing}`
  if (hatchPatternCache.has(cacheKey)) {
    return hatchPatternCache.get(cacheKey)
  }
  const canvas = document.createElement('canvas')
  canvas.width = 22
  canvas.height = 22
  const patternCtx = canvas.getContext('2d')
  if (!patternCtx) {
    return color
  }
  patternCtx.fillStyle = color
  patternCtx.globalAlpha = 0.22
  patternCtx.fillRect(0, 0, canvas.width, canvas.height)
  patternCtx.globalAlpha = 0.95
  patternCtx.strokeStyle = color
  patternCtx.lineWidth = 1.5
  for (let offset = -canvas.height; offset < canvas.width + canvas.height; offset += spacing) {
    patternCtx.beginPath()
    patternCtx.moveTo(offset, canvas.height)
    patternCtx.lineTo(offset + canvas.height, 0)
    patternCtx.stroke()
  }
  const pattern = ctx.createPattern(canvas, 'repeat') || color
  hatchPatternCache.set(cacheKey, pattern)
  return pattern
}

function normalizeTrainingStatus(status) {
  const parts = String(status || '').split('.')
  const normalized = String(parts[parts.length - 1] || '').toUpperCase()
  if (normalized.includes('SUCCEEDED')) return 'SUCCEEDED'
  if (normalized.includes('FAILED') || normalized.includes('ERROR') || normalized.includes('CRASH')) return 'FAILED'
  if (normalized.includes('RUNNING')) return 'RUNNING'
  if (normalized.includes('CANCELLED')) return 'CANCELLED'
  return 'OTHER'
}

function parseTrainingResources(rawResources) {
  const raw = String(rawResources || '')
    .trim()
    .toUpperCase()
  if (!raw) {
    return { nodeCount: 1, acceleratorCount: 1, accelerator: '', scale: 1 }
  }
  const nodeCountMatch = raw.match(/^(\d+)X\[/)
  const acceleratorMatch = raw.match(/\[([A-Z0-9]+):(\d+)\]/)
  const nodeCount = nodeCountMatch ? Math.max(1, Number(nodeCountMatch[1])) : 1
  const accelerator = acceleratorMatch ? acceleratorMatch[1] : ''
  const acceleratorCount = acceleratorMatch ? Math.max(1, Number(acceleratorMatch[2])) : 1
  return {
    nodeCount,
    acceleratorCount,
    accelerator,
    scale: RELATIVE_ACCELERATOR_SCALE[accelerator] || 1,
  }
}

function trainingDurationHours(job) {
  const durationSeconds = Number(job?.duration_seconds)
  if (Number.isFinite(durationSeconds) && durationSeconds > 0) {
    return durationSeconds / 3600
  }
  const submittedAt = Number(job?.submitted_at)
  if (!Number.isFinite(submittedAt) || submittedAt <= 0) {
    return 0
  }
  const endAt = Number(job?.end_at)
  const stopAt = Number.isFinite(endAt) && endAt > 0 ? endAt : Date.now() / 1000
  return Math.max(0, (stopAt - submittedAt) / 3600)
}

function trainingMagnitude(job, normalizationId) {
  const wallClockHours = trainingDurationHours(job)
  if (normalizationId === 'wall_clock') {
    return wallClockHours
  }
  const resources = parseTrainingResources(job?.resources)
  return wallClockHours * resources.nodeCount * resources.acceleratorCount * resources.scale
}

function submittedDayKey(job) {
  const submittedAt = Number(job?.submitted_at)
  if (!Number.isFinite(submittedAt) || submittedAt <= 0) return ''
  return new Date(submittedAt * 1000).toISOString().slice(0, 10)
}

function filterTrainingJobsByRange(jobs, rangeId) {
  const range = TRAINING_RANGE_OPTIONS.find((option) => option.id === rangeId) || TRAINING_RANGE_OPTIONS[1]
  if (range.days === null) return jobs
  const cutoff = Math.floor(Date.now() / 1000) - range.days * 24 * 60 * 60
  return jobs.filter((job) => Number(job?.submitted_at) >= cutoff)
}

function buildTrainingSeries(jobs, normalizationId) {
  const countsByDay = new Map()
  for (const job of jobs) {
    const day = submittedDayKey(job)
    if (!day) continue
    if (!countsByDay.has(day)) {
      countsByDay.set(day, {
        SUCCEEDED: { magnitude: 0, runs: 0 },
        FAILED: { magnitude: 0, runs: 0 },
        RUNNING: { magnitude: 0, runs: 0 },
        CANCELLED: { magnitude: 0, runs: 0 },
        OTHER: { magnitude: 0, runs: 0 },
      })
    }
    const status = normalizeTrainingStatus(job?.status)
    const bucket = countsByDay.get(day)[status]
    bucket.runs += 1
    bucket.magnitude += trainingMagnitude(job, normalizationId)
  }

  const labels = [...countsByDay.keys()].sort()
  const datasets = TRAINING_STATUS_SERIES.map((series) => ({
    label: series.label,
    data: labels.map((label) => {
      const bucket = countsByDay.get(label)[series.key]
      return {
        x: label,
        y: Number(bucket.magnitude.toFixed(2)),
        runCount: bucket.runs,
      }
    }),
    stack: 'runs',
    colorVar: series.colorVar,
    backgroundColor(context) {
      const color = cssVar(series.colorVar, '#6b7f99')
      return buildHatchPattern(context.chart.ctx, color, Number(context.raw?.runCount || 0))
    },
    borderColor: cssVar(series.colorVar, '#6b7f99'),
    borderWidth: 1,
  })).filter((dataset) => dataset.data.some((value) => Number(value.y) > 0))
  return { labels, datasets }
}

function destroyTrainingRunsChart() {
  if (!trainingRunsChart) {
    return
  }
  trainingRunsChart.destroy()
  trainingRunsChart = null
}

function selectedTrainingUnit() {
  const option =
    TRAINING_NORMALIZATION_OPTIONS.find((entry) => entry.id === selectedTrainingNormalization) ||
    TRAINING_NORMALIZATION_OPTIONS[0]
  return option.unit
}

function selectedTrainingRangeLabel() {
  const option = TRAINING_RANGE_OPTIONS.find((entry) => entry.id === selectedTrainingRange) || TRAINING_RANGE_OPTIONS[1]
  return option.label
}

function selectedTrainingNormalizationLabel() {
  const option =
    TRAINING_NORMALIZATION_OPTIONS.find((entry) => entry.id === selectedTrainingNormalization) ||
    TRAINING_NORMALIZATION_OPTIONS[0]
  return option.label
}

function focusVerdictTone(verdict) {
  const normalized = String(verdict || '')
    .trim()
    .toLowerCase()
  if (!normalized) {
    return 'default'
  }
  if (
    normalized.includes('win') ||
    normalized.includes('positive') ||
    normalized.includes('ship') ||
    normalized.includes('better') ||
    normalized.includes('promising')
  ) {
    return 'good'
  }
  if (normalized.includes('mixed') || normalized.includes('rerun') || normalized.includes('parity')) {
    return 'mixed'
  }
  if (
    normalized.includes('inconclusive') ||
    normalized.includes('negative') ||
    normalized.includes('broken') ||
    normalized.includes('blocked') ||
    normalized.includes('discard')
  ) {
    return 'risk'
  }
  return 'default'
}

function focusChipHtml(label, value, tone = 'default') {
  const text = String(value || '').trim()
  if (!text) {
    return ''
  }
  return `<span class="focus-chip ${escapeHtml(tone)}">${escapeHtml(label)}: ${escapeHtml(text)}</span>`
}

function normalizeFocusText(value) {
  return String(value || '')
    .replace(/\s+/g, ' ')
    .trim()
}

function focusComparisonText(value) {
  return normalizeFocusText(value).toLowerCase()
}

function focusIsPlaceholderText(value) {
  const text = focusComparisonText(value)
  return !text || FOCUS_PLACEHOLDER_TEXTS.has(text)
}

function focusMeaningfulText(value) {
  return focusIsPlaceholderText(value) ? '' : normalizeFocusText(value)
}

function focusTextsMatch(left, right) {
  const normalizedLeft = focusComparisonText(left)
  const normalizedRight = focusComparisonText(right)
  return Boolean(normalizedLeft) && normalizedLeft === normalizedRight
}

function focusStatHtml(label, value, meta = '') {
  const metaText = normalizeFocusText(meta)
  return `
    <article class="focus-stat-card">
      <div class="focus-stat-label">${escapeHtml(label)}</div>
      <div class="focus-stat-value">${escapeHtml(String(value || '-'))}</div>
      ${metaText ? `<div class="focus-stat-meta">${escapeHtml(metaText)}</div>` : ''}
    </article>
  `
}

function focusDetailHtml(label, value) {
  const text = focusMeaningfulText(value)
  if (!text) {
    return ''
  }
  return `
    <article class="focus-detail-card">
      <div class="focus-detail-label">${escapeHtml(label)}</div>
      <div class="focus-detail-value">${escapeHtml(text)}</div>
    </article>
  `
}

function focusMetricPillHtml(value) {
  const text = String(value || '').trim()
  if (!text) {
    return ''
  }
  return `<span class="focus-metric-pill">${escapeHtml(text)}</span>`
}

function focusLinkHtml(url, label) {
  const safeUrl = safeHttpUrl(url)
  if (!safeUrl) {
    return ''
  }
  return `<div class="focus-link"><a href="${escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(label || 'Open details')} &rarr;</a></div>`
}

function focusDetailGridHtml(items) {
  return items
    .map(([label, value]) => focusDetailHtml(label, value))
    .filter(Boolean)
    .join('')
}

function focusExperimentCardHtml(experiment) {
  const title = escapeHtml(experiment?.title || 'Untitled experiment')
  const subtitleParts = [
    String(experiment?.category_label || '').trim(),
    String(experiment?.date_range_label || '').trim(),
  ].filter(Boolean)
  const subtitle = subtitleParts.join(' | ')
  const chips = [
    focusChipHtml('Verdict', experiment?.verdict, focusVerdictTone(experiment?.verdict)),
    focusChipHtml('Status', experiment?.status_summary, focusVerdictTone(experiment?.status_summary)),
  ]
    .filter(Boolean)
    .join('')
  const summaryText =
    focusMeaningfulText(experiment?.plain_english_result) ||
    focusMeaningfulText(experiment?.findings) ||
    focusMeaningfulText(experiment?.executive_summary) ||
    'No concise result captured yet.'
  const summarySubtextRaw = focusMeaningfulText(experiment?.executive_summary)
  const summarySubtext = focusTextsMatch(summaryText, summarySubtextRaw) ? '' : summarySubtextRaw
  const rollup = experiment?.resource_rollup || {}
  const metricPills = [
    rollup?.summary ? focusMetricPillHtml(rollup.summary) : '',
    Number(rollup?.tracked_metric_count || 0) > 0
      ? focusMetricPillHtml(`${Number(rollup.tracked_metric_count)} metrics tracked`)
      : '',
    Number(rollup?.improved_metric_count || 0) > 0
      ? focusMetricPillHtml(`${Number(rollup.improved_metric_count)} improved`)
      : '',
    Number(rollup?.significant_positive_metric_count || 0) > 0
      ? focusMetricPillHtml(`${Number(rollup.significant_positive_metric_count)} significant positive`)
      : '',
  ]
    .filter(Boolean)
    .join('')
  const timing = experiment?.timing || {}
  const statCards = [
    focusMeaningfulText(experiment?.date_range_label) ? focusStatHtml('Range', experiment?.date_range_label) : '',
    Number(experiment?.run_count || 0) > 0 || normalizeFocusText(experiment?.status_summary)
      ? focusStatHtml('Runs', experiment?.run_count || 0, experiment?.status_summary)
      : '',
    !focusIsPlaceholderText(experiment?.latest_step_label)
      ? focusStatHtml('Latest Step', experiment?.latest_step_label)
      : '',
    !focusIsPlaceholderText(timing?.wall_clock_label) && focusComparisonText(timing?.wall_clock_label) !== '0h'
      ? focusStatHtml('Wall Clock', timing?.wall_clock_label)
      : '',
  ].join('')
  const experimentDetails = focusDetailGridHtml([
    ['Why We Did It', experiment?.why_it_ran],
    ['What Changed', experiment?.what_changed],
    ['What Was Involved', experiment?.what_it_involved],
    ['Findings', focusTextsMatch(summaryText, experiment?.findings) ? '' : experiment?.findings],
    ['Biggest Confound', experiment?.biggest_confound],
    ['Next Step', experiment?.next_step],
  ])
  const timingDetails = focusDetailGridHtml([
    ['Human Time', timing?.human_time_label],
    ['LLM Loop Time', timing?.llm_loop_time_label],
    ['Frustration', timing?.frustration_label],
    ['Timing Note', focusTextsMatch(timing?.note, DEFAULT_TRAINING_FOCUS_TIMING_NOTE) ? '' : timing?.note],
  ])
  const chipsHtml = chips ? `<div class="focus-chip-row">${chips}</div>` : ''

  return `
    <article class="focus-experiment-card">
      <div class="focus-experiment-top">
        <div>
          <h4 class="focus-experiment-title">${title}</h4>
          <p class="focus-experiment-subtitle">${escapeHtml(subtitle || 'Grouped experiment brief')}</p>
        </div>
        ${chipsHtml}
      </div>
      <article class="focus-summary-card">
        <div class="focus-summary-label">Plain-English Result</div>
        <div class="focus-summary-text">${escapeHtml(summaryText)}</div>
        ${summarySubtext ? `<div class="focus-summary-subtext">${escapeHtml(summarySubtext)}</div>` : ''}
      </article>
      ${statCards ? `<div class="focus-stat-grid">${statCards}</div>` : ''}
      ${experimentDetails ? `<div class="focus-detail-grid">${experimentDetails}</div>` : ''}
      ${timingDetails ? `<div class="focus-detail-grid">${timingDetails}</div>` : ''}
      ${metricPills ? `<div class="focus-metric-row">${metricPills}</div>` : ''}
      ${focusLinkHtml(experiment?.primary_link_url, experiment?.primary_link_label || 'Open analysis')}
    </article>
  `
}

function focusGoalCopy(group) {
  const experiments = group?.experiments || []
  for (const experiment of experiments) {
    const summary = focusMeaningfulText(experiment?.executive_summary)
    if (summary && !focusTextsMatch(summary, experiment?.plain_english_result)) {
      return summary
    }
  }
  return ''
}

function focusGoalGroupHtml(group) {
  const experiments = group?.experiments || []
  const goalLabel = group?.goal_label || 'Training systems'
  const experimentCount = Number(group?.experiment_count || experiments.length)
  const goalCopy = focusGoalCopy(group)
  return `
    <article class="focus-goal-card">
      <div class="focus-goal-head">
        <div>
          <p class="section-kicker">Research Goal</p>
          <h3>${escapeHtml(goalLabel)}</h3>
        </div>
        <span class="pill">${experimentCount} experiment${experimentCount === 1 ? '' : 's'}</span>
      </div>
      ${goalCopy ? `<p class="focus-goal-copy">${escapeHtml(goalCopy)}</p>` : ''}
      <div class="focus-experiment-grid">${experiments.map(focusExperimentCardHtml).join('')}</div>
    </article>
  `
}

function renderTrainingFocusDashboard(data) {
  const groupsRoot = document.getElementById('trainingFocusGoals')
  const metaRoot = document.getElementById('trainingFocusMeta')
  if (!groupsRoot || !metaRoot) {
    return
  }

  const goalGroups = data?.goal_groups || []
  const experimentCount = goalGroups.reduce((total, group) => total + Number(group?.experiment_count || 0), 0)
  const rangeLabel = String(data?.range_label || '').trim() || 'Range unavailable'
  metaRoot.textContent = `${goalGroups.length} goals | ${experimentCount} experiments | covers ${rangeLabel}`

  if (!data?.available || goalGroups.length === 0) {
    groupsRoot.innerHTML = '<div class="feed-empty">No grouped experiment briefs yet.</div>'
    return
  }

  groupsRoot.innerHTML = goalGroups.map(focusGoalGroupHtml).join('')
}

function renderTrainingControls(data) {
  const controlsRoot = document.getElementById('trainingRunsControls')
  if (!controlsRoot) return

  const rangeControls = TRAINING_RANGE_OPTIONS.map((option) => {
    const activeClass = option.id === selectedTrainingRange ? ' training-range-pill-active' : ''
    return `<button type="button" class="pill${activeClass}" data-range="${option.id}">${option.label}</button>`
  }).join('')
  const normalizationControls = TRAINING_NORMALIZATION_OPTIONS.map((option) => {
    const activeClass = option.id === selectedTrainingNormalization ? ' training-range-pill-active' : ''
    return `<button type="button" class="pill${activeClass}" data-normalization="${option.id}">${option.label}</button>`
  }).join('')
  controlsRoot.innerHTML = `
    <div class="training-controls-group">
      <span class="training-controls-label">Range</span>
      ${rangeControls}
    </div>
    <div class="training-controls-group">
      <span class="training-controls-label">Normalize</span>
      ${normalizationControls}
    </div>
  `

  controlsRoot.querySelectorAll('[data-range]').forEach((button) => {
    button.addEventListener('click', () => {
      selectedTrainingRange = button.getAttribute('data-range') || DEFAULT_TRAINING_RANGE
      renderTrainingDashboard(data)
    })
  })
  controlsRoot.querySelectorAll('[data-normalization]').forEach((button) => {
    button.addEventListener('click', () => {
      selectedTrainingNormalization = button.getAttribute('data-normalization') || DEFAULT_TRAINING_NORMALIZATION
      renderTrainingDashboard(data)
    })
  })
}

function formatTrainingRunTimestamp(submittedAt) {
  const seconds = Number(submittedAt)
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return '-'
  }
  return formatDate(seconds * 1000)
}

function trainingRunNameHtml(job) {
  const name = escapeHtml(job?.job_name || `job ${job?.job_id || '-'}`)
  const linkUrl = safeHttpUrl(job?.wandb_url)
  if (!linkUrl) {
    return name
  }
  return `<a href="${escapeHtml(linkUrl)}" target="_blank" rel="noopener noreferrer">${name}</a>`
}

function renderTrainingRunsChart(jobs) {
  const chartRoot = document.getElementById('trainingRunsChart')
  if (!chartRoot) {
    return
  }
  destroyTrainingRunsChart()
  if (jobs.length === 0) {
    chartRoot.innerHTML = '<div class="feed-empty">No W&B training runs in this time range.</div>'
    return
  }

  const chartLib = window.Chart
  if (!chartLib) {
    chartRoot.innerHTML = '<div class="feed-empty">Chart library failed to load.</div>'
    return
  }

  const { labels, datasets } = buildTrainingSeries(jobs, selectedTrainingNormalization)
  if (labels.length === 0 || datasets.length === 0) {
    chartRoot.innerHTML = '<div class="feed-empty">No chartable W&B run data in this time range.</div>'
    return
  }

  chartRoot.innerHTML = '<canvas id="trainingRunsCanvas" aria-label="W&B training runs over time" role="img"></canvas>'
  const canvas = document.getElementById('trainingRunsCanvas')
  if (!canvas) {
    return
  }

  trainingRunsChart = new chartLib(canvas, {
    type: 'bar',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: {
        mode: 'index',
        intersect: false,
      },
      scales: {
        x: {
          stacked: true,
          ticks: {
            color: cssVar('--muted', '#586b85'),
          },
          grid: {
            color: cssVar('--line-soft', '#d6e1ee'),
          },
        },
        y: {
          stacked: true,
          beginAtZero: true,
          ticks: {
            color: cssVar('--muted', '#586b85'),
          },
          grid: {
            color: cssVar('--line-soft', '#d6e1ee'),
          },
          title: {
            display: true,
            text: selectedTrainingNormalization === 'compute' ? 'Compute-Adjusted Hours' : 'Wall-Clock Hours',
            color: cssVar('--text', '#102033'),
          },
        },
      },
      plugins: {
        legend: {
          labels: {
            color: cssVar('--text', '#102033'),
          },
        },
        tooltip: {
          callbacks: {
            label(context) {
              const magnitude = Number(context.raw?.y || 0)
              const runCount = Number(context.raw?.runCount || 0)
              return `${context.dataset.label}: ${formatNumber(magnitude, 2)} ${selectedTrainingUnit()} | ${runCount} run${runCount === 1 ? '' : 's'}`
            },
          },
        },
      },
    },
  })
}

function renderTrainingDashboard(data) {
  const chartRoot = document.getElementById('trainingRunsChart')
  if (!chartRoot) {
    return
  }

  renderTrainingControls(data)

  const jobs = data?.jobs || []
  if (!data?.available && jobs.length === 0) {
    destroyTrainingRunsChart()
    chartRoot.innerHTML = '<div class="feed-empty">W&B training snapshot is unavailable.</div>'
    if (latestBoardContext) {
      renderHeroSummary(latestBoardContext)
      renderSummaryFeed(latestBoardContext.summaryFeed)
    }
    return
  }

  const filteredJobs = filterTrainingJobsByRange(jobs, selectedTrainingRange)
  renderTrainingRunsChart(filteredJobs)
  if (latestBoardContext) {
    renderHeroSummary(latestBoardContext)
    renderSummaryFeed(latestBoardContext.summaryFeed)
  }
}

function renderHeroSummary(context) {
  const generatedNode = document.getElementById('generatedAt')
  const scoringNode = document.getElementById('scoringMode')
  const rangeNode = document.getElementById('statusRange')
  const normalizationNode = document.getElementById('statusNormalization')
  const runsNode = document.getElementById('statusTrainingRuns')
  const runningNode = document.getElementById('statusRunningNow')
  const programsNode = document.getElementById('statusPrograms')
  const rankedTasksNode = document.getElementById('statusRankedTasks')
  if (
    !generatedNode ||
    !scoringNode ||
    !rangeNode ||
    !normalizationNode ||
    !runsNode ||
    !runningNode ||
    !programsNode ||
    !rankedTasksNode
  ) {
    return
  }

  const snapshot = context?.snapshot || {}
  const taskRanking = context?.taskRanking || {}
  const pipeline = context?.pipeline || {}
  const researchPrograms = context?.researchPrograms || {}
  const trainingDashboard = context?.trainingDashboard || {}
  const trainingFocus = context?.trainingFocus || {}

  const llmScoredTasks = Number(snapshot?.llm_scored_tasks || 0)
  const tasksTotal = Number(snapshot?.tasks_total || 0)
  const scoringSource = snapshot?.scoring_source || 'llm_only'
  const scoringLabel = scoringSource === 'llm_only' ? 'LLM only' : scoringSource
  const filteredTrainingRuns = filterTrainingJobsByRange(trainingDashboard?.jobs || [], selectedTrainingRange)
  const runningNow = Number(pipeline?.experiments?.running_now || 0)
  const rankedTasks = Number((taskRanking?.ranked_tasks || []).length)
  const programs = Number(researchPrograms?.program_count || 0)
  const axisCount = Number((snapshot?.ranked_axes || []).length)
  const scoringSummary =
    scoringSource === 'llm_only'
      ? `LLM ${llmScoredTasks}/${tasksTotal}`
      : `${scoringLabel} ${llmScoredTasks}/${tasksTotal}`

  generatedNode.textContent = `updated ${formatDate(snapshot.generated_at)}`
  scoringNode.textContent = scoringSummary
  rangeNode.textContent = trainingFocus?.range_label || selectedTrainingRangeLabel()
  normalizationNode.textContent = selectedTrainingNormalizationLabel()
  runsNode.textContent = String(filteredTrainingRuns.length)
  runningNode.textContent = String(runningNow)
  programsNode.textContent = String(programs)
  rankedTasksNode.textContent = String(rankedTasks)

  const statusParts = [
    `${llmScoredTasks}/${tasksTotal} scored`,
    `${axisCount} axes`,
    `${filteredTrainingRuns.length} runs in ${selectedTrainingRangeLabel().toLowerCase()} chart`,
  ]
  if (pipeline?.available === false) {
    statusParts.push('pipeline offline')
  } else {
    statusParts.push(`${runningNow} running`)
  }
  setStatus(statusParts.join(' | '))
}

async function fetchBoardData() {
  const response = await fetch(withBasePath('/api/v1/board'))
  if (!response.ok) {
    const message = await response.text()
    throw new Error(`request failed: ${response.status} ${message.slice(0, 200)}`)
  }
  return response.json()
}

function renderDashboard(
  summaryFeed,
  snapshot,
  taskRanking,
  pipeline,
  funnel,
  researchPrograms,
  pipelineAudit,
  trainingDashboard,
  trainingFocus
) {
  const generatedNode = document.getElementById('generatedAt')
  const scoringNode = document.getElementById('scoringMode')
  const panelRoot = document.getElementById('axisPanels')
  const topBetsRoot = document.getElementById('topBetsBuckets')
  if (!generatedNode || !panelRoot || !topBetsRoot || !scoringNode) {
    return
  }

  const rankedAxes = snapshot?.ranked_axes || []

  panelRoot.innerHTML = rankedAxes.map(axisPanelHtml).join('')
  const rankedTasks = taskRanking?.ranked_tasks || []
  const impactMetrics = taskRanking?.impact_metrics || []
  const executionMetrics = taskRanking?.execution_metrics || []
  const nowTasks = rankedTasks.slice(0, BETS_PER_BUCKET)
  const nextTasks = rankedTasks.slice(BETS_PER_BUCKET, BETS_PER_BUCKET * 2)
  const laterTasks = rankedTasks.slice(BETS_PER_BUCKET * 2, BETS_PER_BUCKET * 3)
  topBetsRoot.innerHTML = [
    bucketHtml('Now', 'now', nowTasks, impactMetrics, executionMetrics),
    bucketHtml('Next', 'next', nextTasks, impactMetrics, executionMetrics),
    bucketHtml('Later', 'later', laterTasks, impactMetrics, executionMetrics),
  ].join('')
  wireExpandables(topBetsRoot)
  renderSummaryFeed(summaryFeed)
  renderPipelineSnapshot(pipeline)
  renderPipelineAssessments(pipeline)
  renderPipelineAudit(pipelineAudit)
  renderResearchFunnel(funnel)
  renderResearchPrograms(researchPrograms)
  renderTrainingDashboard(trainingDashboard)
  renderTrainingFocusDashboard(trainingFocus)
  renderHeroSummary(latestBoardContext)
}

async function refreshDashboard(trigger = 'manual') {
  if (isRefreshing) {
    return
  }
  isRefreshing = true
  setStatus(trigger === 'auto' ? 'Auto-refreshing board...' : 'Refreshing board...')
  try {
    const board = await fetchBoardData()
    const summaryFeed = board.summary_feed || {}
    const snapshot = board.dashboard || {}
    const taskRanking = board.task_ranking || {}
    const pipeline = board.pipeline || {}
    const pipelineAudit = board.pipeline_audit || {}
    const funnel = board.research_funnel || {}
    const researchPrograms = board.research_programs || {}
    const trainingDashboard = board.training_dashboard || {}
    const trainingFocus = board.training_focus_dashboard || {}
    latestBoardContext = {
      summaryFeed,
      snapshot,
      taskRanking,
      pipeline,
      researchPrograms,
      trainingDashboard,
      trainingFocus,
    }
    renderDashboard(
      summaryFeed,
      snapshot,
      taskRanking,
      pipeline,
      funnel,
      researchPrograms,
      pipelineAudit,
      trainingDashboard,
      trainingFocus
    )
  } catch (error) {
    setStatus(`Failed to load dashboard: ${error.message}`, true)
  } finally {
    isRefreshing = false
  }
}

function init() {
  void refreshDashboard('initial')
  window.setInterval(() => {
    void refreshDashboard('auto')
  }, AUTO_REFRESH_MS)
}

init()
