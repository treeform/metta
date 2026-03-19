type ProfileRecord = Record<string, unknown>

export type ProfileEpisode = ProfileRecord & {
  episode_id: string
  id?: string
  job_id?: string
  created_at?: string | null
  replay_url?: string | null
  thumbnail_url?: string | null
  status: string
  avg_reward?: number
  reward: number
  opponent_name: string
  opponent_version?: number
  team_composition: string
  diagnostic_tags: string[]
  behavior_tags?: string[]
  error_type?: string | null
  error_message?: string | null
  steps: number
  metrics?: Record<string, unknown>
}

export type ProfileKpis = ProfileRecord & {
  diagnostics?: string[]
  avg_reward?: number
  mean_reward?: number
  success_rate?: number
  failure_rate?: number
  total_episodes?: number
  noop_rate?: number
  reward_consistency?: number
  reward_nonzero_pct?: number
  vibe_change_rate?: number
  net_alignment_rate?: number
  hearts_to_junction_rate?: number
  resource_efficiency_per_step?: number
  resource_retention?: number
  junction_control_rate?: number
  alignment_stability?: number
  move_efficiency?: number
  action_success_rate?: number
  freeze_vulnerability?: number
  profile_aggressive?: number
  profile_defensive?: number
  profile_resource_hoarder?: number
  profile_junction_hunter?: number
  profile_mobile_scout?: number
}

export type ProfileFailures = ProfileRecord & {
  total_episodes?: number
  completed_episodes?: number
  failed_episodes?: number
  failed_rate?: number
  timeout_failures?: number
  oom_failures?: number
  crash_failures?: number
  other_failures?: number
  freeze_heavy_completed?: number
  noop_heavy_completed?: number
}

export type ProfileOutcomeSnapshot = ProfileRecord & {
  id?: string
  name?: string
  version?: number
  rank?: number | null
  score?: number | null
  matches?: number
  season?: string
}

export type ProfileOutcomeDelta = ProfileRecord & {
  rank_delta?: number | null
  score_delta?: number | null
  matches_delta?: number | null
}

export type ProfileOutcome = ProfileRecord & {
  verdict?: string
  evidence_sufficient?: boolean
  reason?: string
  current?: ProfileOutcomeSnapshot
  baseline?: ProfileOutcomeSnapshot | null
  delta?: ProfileOutcomeDelta
}

export type ProfileOpponentStats = ProfileRecord & {
  count: number
  total_reward: number
  avg_reward: number
  avg_metrics: Record<string, number>
  strategy_profile: Record<string, number>
}

export type ProfileTeamCompStats = ProfileRecord & {
  composition?: string
  count?: number
  avg_reward?: number
  avg_move_efficiency?: number
  avg_junction_aligned?: number
  avg_resource_gained?: number
}

export type ProfileMatchupSlice = ProfileRecord & {
  key?: string
  count?: number
  avg_reward?: number
  delta_vs_policy?: number
  baseline_count?: number | null
  baseline_avg_reward?: number | null
  delta_vs_baseline?: number | null
}

export type ProfileMatchupSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  interaction_specific_issue?: boolean
  reason?: string
  current_avg_reward?: number
  baseline_avg_reward?: number | null
  global_reward_delta?: number | null
  opponent_spread?: number
  best_opponent?: string | null
  worst_opponent?: string | null
  composition_spread?: number
  best_composition?: string | null
  worst_composition?: string | null
  opponent_slices?: ProfileMatchupSlice[]
  composition_slices?: ProfileMatchupSlice[]
}

export type ProfileTrendPoint = ProfileRecord & {
  id?: string
  name?: string
  version?: number
  rank?: number | null
  score?: number | null
  matches?: number
  has_leaderboard_data?: boolean
}

export type ProfileTrendSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  direction?: string
  reason?: string
  score_delta_from_oldest?: number | null
  rank_delta_from_oldest?: number | null
  points?: ProfileTrendPoint[]
}

export type ProfileTrendExplorerSeries = ProfileRecord & {
  key: string
  label: string
  higher_is_better?: boolean
  direction?: string
  reason?: string
  values?: Array<number | null>
  deltas?: Array<number | null>
}

export type ProfileTrendDistribution = ProfileRecord & {
  count?: number
  mean?: number | null
  median?: number | null
  p10?: number | null
  p90?: number | null
}

export type ProfileTrendMetricOverlay = ProfileRecord & {
  key: string
  label?: string
  higher_is_better?: boolean
  current_value?: number | null
  current_display?: string
  team?: ProfileTrendDistribution
  population?: ProfileTrendDistribution
  delta_vs_team_mean?: number | null
  delta_vs_population_mean?: number | null
  signal?: string
  reason?: string
}

export type ProfileSubmissionPatternGroup = ProfileRecord & {
  code?: string
  title?: string
  metric_key?: string
  severity?: string
  count?: number
  versions?: string[]
  evidence?: string
  next_action?: string
}

export type ProfileTrendExplorerSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  selected_metric?: string
  version_labels?: string[]
  series?: ProfileTrendExplorerSeries[]
  metric_overlays?: ProfileTrendMetricOverlay[]
  submission_patterns?: ProfileSubmissionPatternGroup[]
}

export type ProfileConfidenceInterval = ProfileRecord & {
  key?: string
  label?: string
  point_estimate?: number | null
  lower?: number | null
  upper?: number | null
  crosses_zero?: boolean | null
  current_samples?: number
  baseline_samples?: number
  interpretation?: string
}

export type ProfileConfidenceSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  intervals?: ProfileConfidenceInterval[]
  recommended_actions?: string[]
}

export type ProfilePatternSignal = ProfileRecord & {
  code?: string
  title?: string
  severity?: string
  confidence?: string
  evidence?: string
  next_action?: string
}

export type ProfilePatternSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  headline?: string
  signals?: ProfilePatternSignal[]
}

export type ProfileUnsupportedIssue = ProfileRecord & {
  code?: string
  severity?: string
  message?: string
  affected_count?: number
  total_count?: number
  recommended_action?: string
}

export type ProfileUnsupportedSummary = ProfileRecord & {
  has_unsupported_state?: boolean
  issues?: ProfileUnsupportedIssue[]
}

export type ProfileInstrumentationCheck = ProfileRecord & {
  key?: string
  kind?: string
  required?: boolean
  present_count?: number
  total_count?: number
  coverage?: number
  status?: string
  message?: string
}

export type ProfileInstrumentationSummary = ProfileRecord & {
  template_version?: string
  min_coverage_threshold?: number
  compliant?: boolean
  score?: number
  checks?: ProfileInstrumentationCheck[]
  recommended_actions?: string[]
}

export type ProfileStatsInventoryField = ProfileRecord & {
  key?: string
  kind?: string
  present_count?: number
  total_count?: number
  coverage?: number
}

export type ProfileStatsInventorySummary = ProfileRecord & {
  total_episodes?: number
  completed_episodes?: number
  failed_episodes?: number
  distinct_metric_keys?: number
  distinct_tag_keys?: number
  top_metric_keys?: ProfileStatsInventoryField[]
  top_tag_keys?: ProfileStatsInventoryField[]
  notes?: string[]
}

export type ProfileActionSummary = ProfileRecord & {
  rollout_recommendation?: string
  headline?: string
  actions?: string[]
}

export type ProfileOrchestrationExperimentHook = ProfileRecord & {
  id?: string
  priority?: number
  title?: string
  objective?: string
  rationale?: string
  actions?: string[]
  acceptance_checks?: string[]
}

export type ProfileOrchestrationPayloadTemplate = ProfileRecord & {
  template_version?: string
  policy_version_id?: string
  rollout_gate?: string
  mode?: string
  experiment_ids?: string[]
}

export type ProfileOrchestrationSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  mode?: string
  headline?: string
  experiments?: ProfileOrchestrationExperimentHook[]
  payload_template?: ProfileOrchestrationPayloadTemplate
}

export type ProfileCrashDumpSignature = ProfileRecord & {
  signature?: string
  count?: number
  error_type?: string
  example_message?: string | null
}

export type ProfileCrashDumpEntry = ProfileRecord & {
  episode_id?: string
  job_id?: string
  created_at?: string | null
  error_type?: string | null
  error_message?: string | null
  analysis_command?: string
  replay_url?: string | null
}

export type ProfileCrashDumpSummary = ProfileRecord & {
  evidence_sufficient?: boolean
  headline?: string
  total_failed?: number
  signatures?: ProfileCrashDumpSignature[]
  entries?: ProfileCrashDumpEntry[]
}

export type ProfileCapabilityCodeStatus = ProfileRecord & {
  status?: 'yes' | 'partial' | 'no' | 'planned' | string
  support_type?: 'trained' | 'backed' | string
  training_source?: string | null
  evidence?: string[]
}

export type ProfileCapabilityCodeAudit = ProfileRecord & {
  template_version?: string
  generated_at?: string
  capabilities?: Record<string, ProfileCapabilityCodeStatus>
  sources?: Record<string, ProfileCapabilityCodeStatus>
}

export type ProfileDerived = ProfileRecord & {
  kpis: ProfileKpis
  failures: ProfileFailures
  team_comp?: ProfileTeamCompStats[]
  opponent_metrics: Record<string, ProfileOpponentStats>
  outcome?: ProfileOutcome
  matchup?: ProfileMatchupSummary | null
  trend?: ProfileTrendSummary | null
  trend_explorer?: ProfileTrendExplorerSummary | null
  confidence?: ProfileConfidenceSummary | null
  patterns?: ProfilePatternSummary | null
  unsupported?: ProfileUnsupportedSummary | null
  instrumentation?: ProfileInstrumentationSummary | null
  stats_inventory?: ProfileStatsInventorySummary | null
  actions?: ProfileActionSummary | null
  orchestration?: ProfileOrchestrationSummary | null
  crash_dump?: ProfileCrashDumpSummary | null
  capability_code_audit?: ProfileCapabilityCodeAudit | null
}

export type ProfilePolicy = ProfileRecord & {
  id: string
  name: string
  version: number
  rank?: number | null
  score?: number | null
  matches?: number
}

export type ProfileSelection = ProfileRecord & {
  sampled_episode_count: number
  limit?: number
  offset?: number
  ordering?: string
  includes_failed_jobs_without_episode?: boolean
  baseline_limit?: number | null
}

export type ProfileResponse = ProfileRecord & {
  policy: ProfilePolicy
  season: string
  generated_at: string
  episodes: ProfileEpisode[]
  derived: ProfileDerived
  selection: ProfileSelection
  role_percentiles?: ProfileRolePercentilesResponse | null
  diagnose_runs?: DiagnoseRunSummary[] | null
}

export type ProfileAnalysisResponse = {
  analysis: string
  data_sources: string[]
}

export type ReplayAnalysisSummary = {
  kpis: Record<string, unknown>
  opponents: Record<string, unknown>
  strategies: Record<string, unknown>
  patterns: Record<string, unknown>
  [key: string]: unknown
}

export type ReplayAnalysisResponse = {
  context: string
}

export type ProfileRoleMetricDef = {
  key: string
  source_names: string[]
  higher_is_better: boolean
  include_in_overall?: boolean
  overall_weight?: number
}

export type ProfileRolePercentileMetric = {
  avg?: number
  percentile?: number
  higher_is_better?: boolean
  samples?: number
  source_names?: string[]
  source_metrics?: Record<string, unknown>
}

export type ProfileRolePercentileRow = {
  role: string
  percentile: number
  details?: {
    metrics?: Record<string, ProfileRolePercentileMetric>
    overall_percentile?: number
    [key: string]: unknown
  }
  updated_at: string
}

export type ProfileRolePercentilesResponse = {
  pool_id: string | null
  pool_name: string | null
  roles: Record<string, ProfileRoleMetricDef[]>
  rows: ProfileRolePercentileRow[]
}

export type DiagnoseAxis = 'stability' | 'efficiency' | 'control' | 'social_coordination'

export type DiagnoseValidityCheck = {
  check_id: string
  passed: boolean
  details: string
}

export type DiagnoseValidityReport = {
  valid: boolean
  failed_check_ids: string[]
  checks: DiagnoseValidityCheck[]
}

export type DiagnoseInterpretationStability = ProfileRecord & {
  stable: boolean
  snapshot_count?: number
  dominant_issue_stable?: boolean
  top_symptom_stable?: boolean
  notes?: string[]
}

export type DiagnoseManifest = ProfileRecord & {
  run_id: string
  created_at: string
  command: string
  policy: string
  pack_id: string
  pack_version: string
  stage_status: string
  run_status: string
  artifact_files: string[]
  diagnose_validity: DiagnoseValidityReport
  interpretation_stability: DiagnoseInterpretationStability
}

export type DiagnoseAxisScore = ProfileRecord & {
  axis: DiagnoseAxis
  normalized_score: number
  raw_score: number
  confirmed: boolean
  derived_metrics: {
    reward_variance: number
    non_zero_episode_pct: number
    timeout_rate: number
    mean_move_success: number
    mean_action_failed: number
    mean_stuck_steps: number
    [key: string]: number
  }
}

export type DiagnoseProbeDefinition = ProfileRecord & {
  probe_id: string
  axis: DiagnoseAxis
  mission: string
  question: string
  validation_metric: string
  pass_fail_threshold: string
}

export type DiagnoseProbeEvaluation = ProfileRecord & {
  probe_id: string
  axis: DiagnoseAxis
  passed: boolean
  summary: string
  evidence_refs: string[]
}

export type DiagnoseSymptom = ProfileRecord & {
  symptom_id: string
  axis: DiagnoseAxis
  severity: number
  confidence: number
  likely_cause: string
  action: string
  expected_effect: string
}

export type DiagnosePrescription = ProfileRecord & {
  symptom_id: string
  action: string
  owner: string
  validation_metric: string
  pass_fail_threshold: string
}

export type DiagnoseTournamentObjectiveContext = {
  aligned_junction_held_stage1?: number | null
  aligned_junction_held_stage2_absolute?: number | null
  aligned_junction_held_stage2_mirror?: number | null
}

export type DiagnoseSocialReview = ProfileRecord & {
  confirmed: boolean
  severity: number
  confidence: number
  summary: string
  evidence_refs?: string[]
}

export type DiagnoseStage2DiagnosisDelta = ProfileRecord & {
  stage1_dominant_issue: string
  final_dominant_issue: string
  changed: boolean
  summary: string
  evidence_refs: string[]
}

export type DiagnoseEvidenceIndex = ProfileRecord & {
  metric_refs?: string[]
  replay_refs?: string[]
  baseline_refs?: string[]
}

export type DiagnoseDoctorNote = ProfileRecord & {
  run_id: string
  status: string
  diagnosis_status?: string
  stage_status: string
  dominant_issue: string
  notes: string[]
  axes: DiagnoseAxisScore[]
  stage1_probe_catalog: DiagnoseProbeDefinition[]
  stage1_probe_evaluations: DiagnoseProbeEvaluation[]
  symptoms: DiagnoseSymptom[]
  prescriptions: DiagnosePrescription[]
  tournament_objective_context: DiagnoseTournamentObjectiveContext
  social_review?: DiagnoseSocialReview | null
  stage2_diagnosis_delta?: DiagnoseStage2DiagnosisDelta | null
  evidence_index: DiagnoseEvidenceIndex
}

export type DiagnoseRunSummary = {
  run_id: string
  manifest: DiagnoseManifest | null
}

export type DiagnoseRunsResponse = {
  runs: DiagnoseRunSummary[]
}

export type DiagnoseUploadResponse = {
  run_id: string
  manifest: DiagnoseManifest | null
}

export type PantheonStory = {
  story_id: string
  hall: 'fame' | 'same' | 'lame'
  title: string
  motif: string
  summary: string
  policy: string
  run_id?: string | null
  episode_id?: string | null
  replay_url?: string | null
  source?: string
  tags?: string[]
  trajectory?: {
    map_name?: string | null
    role?: string | null
    objective?: string | null
    outcome?: string | null
    duration_ticks?: number | null
  } | null
  beats?: Array<{
    label: string
    summary: string
    tick?: number | null
  }>
  evidence?: Array<{
    label: string
    detail: string
  }>
  learning_targets?: string[]
  created_at: string
}

export type PantheonStoriesResponse = {
  generated_at: string
  title?: string
  description?: string
  summary?: {
    story_count: number
    hall_counts: {
      fame: number
      same: number
      lame: number
    }
    policy_count: number
    replay_linked_count: number
    trajectory_story_count: number
    learning_target_count: number
  }
  source_root?: string | null
  stories: PantheonStory[]
}
