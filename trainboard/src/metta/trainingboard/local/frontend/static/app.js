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
const TRAINING_STATUS_SERIES = [
  { key: 'SUCCEEDED', label: 'Succeeded', colorVar: '--focus' },
  { key: 'FAILED', label: 'Failed', colorVar: '--danger' },
  { key: 'RUNNING', label: 'Running', colorVar: '--focus-2' },
  { key: 'CANCELLED', label: 'Cancelled', colorVar: '--muted' },
  { key: 'OTHER', label: 'Other', colorVar: '--line' },
]
const DEFAULT_TRAINING_RANGE = 'month'
const TRAINING_RUN_ROW_LIMIT = 18
let selectedTrainingRange = DEFAULT_TRAINING_RANGE
let trainingRunsChart = null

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
  return `
    <li>
      <div class="bet-axis">${escapeHtml(axisLabel)}</div>
      <div class="bet-title"><a href="${taskUrl}" target="_blank" rel="noopener noreferrer">${taskTitle}</a></div>
      <div class="bet-metrics">${metricPills}</div>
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
}

function kindStyle(kind) {
  const key = String(kind || '')
    .split('_')[0]
    .toLowerCase()
  return KIND_STYLES[key] || { badge: 'default', label: kind || 'Update' }
}

function feedItemHtml(post) {
  const style = kindStyle(post.kind)
  const header = escapeHtml(post.header || 'Untitled')
  const bodyText = escapeHtml(post.body || '')
  const time = formatDateOnly(post.timestamp)
  const linkUrl = safeHttpUrl(post.link_url)
  const linkHtml = linkUrl
    ? `<div class="feed-item-link"><a href="${escapeHtml(linkUrl)}" target="_blank" rel="noopener noreferrer">View details &rarr;</a></div>`
    : ''
  return `
    <li class="feed-item">
      <div class="feed-item-top">
        <span class="feed-kind-badge ${style.badge}">${escapeHtml(style.label)}</span>
        <span class="feed-time">${time}</span>
      </div>
      <div class="feed-item-header">${header}</div>
      <div class="feed-item-body">${bodyText}</div>
      ${linkHtml}
    </li>
  `
}

function renderAnalysisFeed(feed) {
  const listRoot = document.getElementById('analysisFeedList')
  if (!listRoot) return

  const posts = feed?.posts || []
  if (posts.length === 0) {
    listRoot.innerHTML = '<li class="feed-empty">No feed updates yet.</li>'
    return
  }
  listRoot.innerHTML = posts.map(feedItemHtml).join('')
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
    coverageRoot.innerHTML = kvRowHtml('Status', 'Enable W&B metrics')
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
      detail: (pipeline.notes || [])[0] || 'Enable live W&B metrics.',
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

function normalizeTrainingStatus(status) {
  const parts = String(status || '').split('.')
  const normalized = String(parts[parts.length - 1] || '').toUpperCase()
  if (normalized.includes('SUCCEEDED')) return 'SUCCEEDED'
  if (normalized.includes('FAILED')) return 'FAILED'
  if (normalized.includes('RUNNING')) return 'RUNNING'
  if (normalized.includes('CANCELLED')) return 'CANCELLED'
  return 'OTHER'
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

function buildTrainingSeries(jobs) {
  const countsByDay = new Map()
  for (const job of jobs) {
    const day = submittedDayKey(job)
    if (!day) continue
    if (!countsByDay.has(day)) {
      countsByDay.set(day, {
        SUCCEEDED: 0,
        FAILED: 0,
        RUNNING: 0,
        CANCELLED: 0,
        OTHER: 0,
      })
    }
    const status = normalizeTrainingStatus(job?.status)
    countsByDay.get(day)[status] += 1
  }

  const labels = [...countsByDay.keys()].sort()
  const datasets = TRAINING_STATUS_SERIES.map((series) => ({
    label: series.label,
    data: labels.map((label) => countsByDay.get(label)[series.key]),
    stack: 'runs',
    backgroundColor: cssVar(series.colorVar, '#6b7f99'),
    borderColor: cssVar(series.colorVar, '#6b7f99'),
    borderWidth: 1,
  })).filter((dataset) => dataset.data.some((value) => value > 0))
  return { labels, datasets }
}

function destroyTrainingRunsChart() {
  if (!trainingRunsChart) {
    return
  }
  trainingRunsChart.destroy()
  trainingRunsChart = null
}

function renderTrainingRangeControls(data) {
  const controlsRoot = document.getElementById('trainingRunsControls')
  if (!controlsRoot) return

  controlsRoot.innerHTML = TRAINING_RANGE_OPTIONS.map((option) => {
    const activeClass = option.id === selectedTrainingRange ? ' training-range-pill-active' : ''
    return `<button type="button" class="pill${activeClass}" data-range="${option.id}">${option.label}</button>`
  }).join('')

  controlsRoot.querySelectorAll('[data-range]').forEach((button) => {
    button.addEventListener('click', () => {
      selectedTrainingRange = button.getAttribute('data-range') || DEFAULT_TRAINING_RANGE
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

function trainingRunRowHtml(job) {
  const status = normalizeTrainingStatus(job?.status).replaceAll('_', ' ')
  const submittedAt = formatTrainingRunTimestamp(job?.submitted_at)
  const command = escapeHtml(job.run_command || '-')
  const metricLabel = escapeHtml(job.junction_held_metric || 'Junction held')
  const metricValue = Number.isFinite(Number(job.junction_held_value)) ? formatNumber(job.junction_held_value, 3) : '-'

  return `
    <li class="training-run-row">
      <div class="training-run-cell">
        <div class="training-run-label">Experiment</div>
        <div class="training-run-name">${trainingRunNameHtml(job)}</div>
        <div class="training-run-meta">
          <span>${escapeHtml(status)}</span>
          <span>${escapeHtml(submittedAt)}</span>
          <span>${escapeHtml(job?.user || '-')}</span>
        </div>
      </div>
      <div class="training-run-cell">
        <div class="training-run-label">Command</div>
        <code class="training-run-command">${command}</code>
      </div>
      <div class="training-run-cell training-run-metric">
        <div class="training-run-label">Junction Held</div>
        <div class="training-run-metric-value">${metricValue}</div>
        <div class="training-run-metric-key">${metricLabel}</div>
      </div>
    </li>
  `
}

function renderTrainingRunsList(jobs) {
  const listRoot = document.getElementById('trainingRunsList')
  if (!listRoot) {
    return
  }
  if (jobs.length === 0) {
    listRoot.innerHTML = '<li class="feed-empty">No training runs in this time range.</li>'
    return
  }

  const rows = [...jobs]
    .sort((left, right) => (Number(right?.submitted_at) || 0) - (Number(left?.submitted_at) || 0))
    .slice(0, TRAINING_RUN_ROW_LIMIT)
  listRoot.innerHTML = rows.map(trainingRunRowHtml).join('')
}

function renderTrainingRunsChart(jobs) {
  const chartRoot = document.getElementById('trainingRunsChart')
  if (!chartRoot) {
    return
  }
  destroyTrainingRunsChart()
  if (jobs.length === 0) {
    chartRoot.innerHTML = '<div class="feed-empty">No training runs in this time range.</div>'
    return
  }

  const chartLib = window.Chart
  if (!chartLib) {
    chartRoot.innerHTML = '<div class="feed-empty">Chart library failed to load.</div>'
    return
  }

  const { labels, datasets } = buildTrainingSeries(jobs)
  if (labels.length === 0 || datasets.length === 0) {
    chartRoot.innerHTML = '<div class="feed-empty">No chartable run data in this time range.</div>'
    return
  }

  chartRoot.innerHTML = '<canvas id="trainingRunsCanvas" aria-label="Training runs over time" role="img"></canvas>'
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
            precision: 0,
            color: cssVar('--muted', '#586b85'),
          },
          grid: {
            color: cssVar('--line-soft', '#d6e1ee'),
          },
          title: {
            display: true,
            text: 'Runs',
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
      },
    },
  })
}

function renderTrainingDashboard(data) {
  const chartRoot = document.getElementById('trainingRunsChart')
  const listRoot = document.getElementById('trainingRunsList')
  if (!chartRoot || !listRoot) {
    return
  }

  renderTrainingRangeControls(data)

  const jobs = data?.jobs || []
  if (!data?.available && jobs.length === 0) {
    destroyTrainingRunsChart()
    chartRoot.innerHTML = '<div class="feed-empty">Training runs snapshot is unavailable.</div>'
    listRoot.innerHTML = '<li class="feed-empty">No training runs yet.</li>'
    return
  }

  const filteredJobs = filterTrainingJobsByRange(jobs, selectedTrainingRange)
  renderTrainingRunsList(filteredJobs)
  renderTrainingRunsChart(filteredJobs)
}

async function fetchBoardData() {
  const response = await fetch(withBasePath('/api/v1/board'))
  if (!response.ok) {
    const message = await response.text()
    throw new Error(`request failed: ${response.status} ${message.slice(0, 200)}`)
  }
  return response.json()
}

function renderDashboard(snapshot, taskRanking, pipeline, funnel, pipelineAudit, analysisFeed, trainingDashboard) {
  const generatedNode = document.getElementById('generatedAt')
  const scoringNode = document.getElementById('scoringMode')
  const panelRoot = document.getElementById('axisPanels')
  const topBetsRoot = document.getElementById('topBetsBuckets')
  if (!generatedNode || !panelRoot || !topBetsRoot || !scoringNode) {
    return
  }

  const rankedAxes = snapshot?.ranked_axes || []
  const llmScoredTasks = Number(snapshot?.llm_scored_tasks || 0)
  const tasksTotal = Number(snapshot?.tasks_total || 0)
  const scoringSource = snapshot?.scoring_source || 'llm_only'
  const scoringLabel = scoringSource === 'llm_only' ? 'LLM only' : scoringSource

  generatedNode.textContent = `generated: ${formatDate(snapshot.generated_at)}`
  scoringNode.textContent = `scoring: ${scoringLabel} (${llmScoredTasks}/${tasksTotal})`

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
  renderAnalysisFeed(analysisFeed)
  renderPipelineSnapshot(pipeline)
  renderPipelineAssessments(pipeline)
  renderPipelineAudit(pipelineAudit)
  renderResearchFunnel(funnel)
  renderTrainingDashboard(trainingDashboard)
}

async function refreshDashboard(trigger = 'manual') {
  if (isRefreshing) {
    return
  }
  isRefreshing = true
  setStatus(trigger === 'auto' ? 'Auto-refreshing board...' : 'Refreshing board...')
  try {
    const board = await fetchBoardData()
    const snapshot = board.dashboard || {}
    const taskRanking = board.task_ranking || {}
    const pipeline = board.pipeline || {}
    const pipelineAudit = board.pipeline_audit || {}
    const funnel = board.research_funnel || {}
    const analysisFeed = board.summary_feed || {}
    const trainingDashboard = board.training_dashboard || {}
    renderDashboard(snapshot, taskRanking, pipeline, funnel, pipelineAudit, analysisFeed, trainingDashboard)
    const betCount = (taskRanking?.ranked_tasks || []).length
    const axisCount = (snapshot?.ranked_axes || []).length
    const llmScoredTasks = Number(snapshot?.llm_scored_tasks || 0)
    const tasksTotal = Number(snapshot?.tasks_total || 0)
    const runningNow = Number(pipeline?.experiments?.running_now || 0)
    const allTrainingRuns = trainingDashboard?.jobs || []
    const filteredTrainingRuns = filterTrainingJobsByRange(allTrainingRuns, selectedTrainingRange)
    const trainingRuns = filteredTrainingRuns.length
    setStatus(
      `Updated ${formatDate(snapshot.generated_at)} | running ${runningNow} | ${trainingRuns} runs | ${axisCount} axes | llm ${llmScoredTasks}/${tasksTotal} | ${betCount} ranked tasks | auto-refresh ${Math.floor(AUTO_REFRESH_MS / 1000)}s`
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
