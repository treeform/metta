import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ProfileClient, percentileRank } from './ProfileClient'
import * as api from '../lib/api'
import type { ProfileEpisode, ProfileResponse, ProfileRolePercentilesResponse } from '../lib/api'

vi.mock('../lib/api', () => ({
  PROFILE_API_BASE_URL: 'https://api.profile.softmax-research.net',
  fetchProfileData: vi.fn(),
  fetchProfileDefaultData: vi.fn(),
  fetchProfileAnalysis: vi.fn(),
  fetchProfileRolePercentiles: vi.fn(),
  fetchDiagnoseRuns: vi.fn(),
  fetchDiagnoseManifest: vi.fn(),
  fetchDiagnoseDoctorNote: vi.fn(),
  fetchPantheonStories: vi.fn(),
}))

function deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void; reject: (error: unknown) => void } {
  let resolve!: (value: T) => void
  let reject!: (error: unknown) => void
  const promise = new Promise<T>((resolveValue, rejectValue) => {
    resolve = resolveValue
    reject = rejectValue
  })
  return { promise, resolve, reject }
}

const EMPTY_DERIVED = {
  kpis: {},
  failures: {},
  opponent_metrics: {},
} satisfies ProfileResponse['derived']

const EMPTY_PERCENTILES = {
  pool_id: 'pool-1',
  pool_name: 'default',
  roles: {},
  rows: [],
} satisfies ProfileRolePercentilesResponse

const EMPTY_DIAGNOSE_RUNS = { runs: [] } satisfies { runs: api.DiagnoseRunSummary[] }

function buildEpisode(overrides: Partial<ProfileEpisode> = {}): ProfileEpisode {
  return {
    episode_id: 'episode-1',
    status: 'completed',
    reward: 1,
    opponent_name: 'opponent',
    team_composition: 'miner,aligner,scout,scrambler',
    diagnostic_tags: [],
    steps: 100,
    ...overrides,
  }
}

function buildProfileResponse({
  policyVersionId,
  generatedAt = '2026-02-24T10:30:00Z',
  policy = {},
  episodes = [],
  derived = {},
  selection = {},
  diagnoseRuns,
}: {
  policyVersionId: string
  generatedAt?: string
  policy?: Partial<ProfileResponse['policy']>
  episodes?: ProfileEpisode[]
  derived?: Partial<ProfileResponse['derived']>
  selection?: Partial<ProfileResponse['selection']>
  diagnoseRuns?: ProfileResponse['diagnose_runs']
}): ProfileResponse {
  const { kpis = {}, failures = {}, opponent_metrics = {}, ...restDerived } = derived

  return {
    policy: {
      id: policyVersionId,
      name: 'glanky',
      version: 1,
      rank: 1,
      score: 1,
      matches: 1,
      ...policy,
    },
    season: 'beta-cvc',
    generated_at: generatedAt,
    episodes,
    derived: {
      ...EMPTY_DERIVED,
      ...restDerived,
      kpis: { ...EMPTY_DERIVED.kpis, ...kpis },
      failures: { ...EMPTY_DERIVED.failures, ...failures },
      opponent_metrics: { ...EMPTY_DERIVED.opponent_metrics, ...opponent_metrics },
    },
    selection: {
      sampled_episode_count: episodes.length,
      ...selection,
    },
    ...(diagnoseRuns === undefined ? {} : { diagnose_runs: diagnoseRuns }),
  }
}

function mockProfileLoad(
  response: ProfileResponse,
  {
    path = `/?policyVersionId=${response.policy.id}`,
    percentiles = EMPTY_PERCENTILES,
    diagnoseRuns = EMPTY_DIAGNOSE_RUNS,
  }: {
    path?: string
    percentiles?: ProfileRolePercentilesResponse
    diagnoseRuns?: { runs: api.DiagnoseRunSummary[] }
  } = {}
): void {
  vi.mocked(api.fetchProfileData).mockResolvedValueOnce(response)
  vi.mocked(api.fetchProfileRolePercentiles).mockResolvedValueOnce(percentiles)
  vi.mocked(api.fetchDiagnoseRuns).mockResolvedValue(diagnoseRuns)
  window.history.replaceState({}, '', path)
}

async function waitForProfileLoad(): Promise<void> {
  await waitFor(() => {
    expect(screen.queryByRole('progressbar')).toBeNull()
  })
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
  window.history.replaceState({}, '', '/')
})

describe('ProfileClient', () => {
  it('percentileRank ignores non-finite samples in denominator', () => {
    expect(percentileRank(10, [Number.NaN, 5, 10])).toBe(100)
    expect(percentileRank(10, [Number.NaN, Number.POSITIVE_INFINITY])).toBeNull()
  })

  it('toggles replay theater mode with the "t" shortcut', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-theater',
      generatedAt: '2026-02-25T08:00:00Z',
      policy: { version: 3, score: 2.1, matches: 8 },
      episodes: [
        buildEpisode({
          reward: 1.2,
          opponent_name: 'opponent-a',
          steps: 123,
          replay_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ',
        }),
      ],
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    const replayShell = await screen.findByTestId('replay-spotlight-shell')
    fireEvent.load(screen.getByTitle('Replay spotlight'))
    expect(replayShell.getAttribute('data-theater-mode')).toBe('off')

    fireEvent.keyDown(window, { key: 't' })
    expect(replayShell.getAttribute('data-theater-mode')).toBe('on')

    fireEvent.keyDown(window, { key: 't' })
    expect(replayShell.getAttribute('data-theater-mode')).toBe('off')
  })

  it('triggers replay fullscreen with the "f" shortcut and ignores typing contexts', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-fullscreen',
      generatedAt: '2026-02-25T08:15:00Z',
      policy: { version: 4, score: 2.4, matches: 9 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-2',
          reward: 1.3,
          opponent_name: 'opponent-b',
          steps: 240,
          replay_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ',
        }),
      ],
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    const replayShell = await screen.findByTestId('replay-spotlight-shell')
    fireEvent.load(screen.getByTitle('Replay spotlight'))
    const requestFullscreenSpy = vi.fn()
    Object.defineProperty(replayShell, 'requestFullscreen', {
      configurable: true,
      value: requestFullscreenSpy,
    })

    fireEvent.keyDown(window, { key: 'f' })
    expect(requestFullscreenSpy).toHaveBeenCalledTimes(1)

    const input = screen.getByLabelText('Policy version id:')
    fireEvent.keyDown(input, { key: 'f' })
    expect(requestFullscreenSpy).toHaveBeenCalledTimes(1)
  })

  it('does not block profile loading progress on replay spotlight iframe load', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-replay-load',
      generatedAt: '2026-02-25T09:00:00Z',
      policy: { version: 5, score: 2.5, matches: 10 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-replay-load',
          reward: 1.4,
          opponent_name: 'opponent-c',
          steps: 260,
          replay_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ',
        }),
      ],
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    expect(await screen.findByRole('progressbar')).toBeTruthy()
    await screen.findByTestId('replay-spotlight-shell')

    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull()
    })

    expect(screen.getByTestId('replay-spotlight-loading')).toBeTruthy()
    fireEvent.load(screen.getByTitle('Replay spotlight'))
    await waitFor(() => {
      expect(screen.queryByTestId('replay-spotlight-loading')).toBeNull()
    })
  })

  it('loads diagnose runs after profile data resolves when not embedded', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-prefetch',
      generatedAt: '2026-02-25T09:15:00Z',
      policy: { version: 6, score: 2.6, matches: 11 },
    })

    const pendingProfile = deferred<ProfileResponse>()
    const pendingDiagnoseRuns = deferred<{ runs: api.DiagnoseRunSummary[] }>()
    vi.mocked(api.fetchProfileData).mockReturnValueOnce(pendingProfile.promise)
    vi.mocked(api.fetchProfileRolePercentiles).mockResolvedValueOnce(EMPTY_PERCENTILES)
    vi.mocked(api.fetchDiagnoseRuns).mockReturnValueOnce(pendingDiagnoseRuns.promise)

    window.history.replaceState({}, '', '/?policyVersionId=policy-prefetch')
    render(<ProfileClient />)

    await waitFor(() => {
      expect(api.fetchProfileData).toHaveBeenCalledWith('policy-prefetch')
    })
    expect(api.fetchDiagnoseRuns).toHaveBeenCalledTimes(0)

    pendingProfile.resolve(response)
    pendingDiagnoseRuns.resolve({ runs: [] })

    await waitFor(() => {
      expect(api.fetchDiagnoseRuns).toHaveBeenCalledTimes(1)
    })
    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull()
    })
    expect(api.fetchDiagnoseRuns).toHaveBeenCalledTimes(1)
  })

  it('skips diagnose run fetch when profile payload embeds diagnose runs', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-embedded-diagnose',
      generatedAt: '2026-02-25T09:20:00Z',
      policy: { version: 7, score: 2.7, matches: 12 },
      diagnoseRuns: [
        {
          run_id: 'embedded-run-1',
          manifest: {
            run_id: 'embedded-run-1',
            created_at: '2026-02-25T09:19:59Z',
            command: 'uv run cogames diagnose',
            policy: 'glanky:v7',
            pack_id: 'cogsguard',
            pack_version: 'v1',
            stage_status: 'stage1_complete',
            run_status: 'completed',
            artifact_files: [],
            diagnose_validity: { valid: true, failed_check_ids: [], checks: [] },
            interpretation_stability: { stable: true, snapshot_count: 1, notes: [] },
          },
        },
      ],
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull()
    })
    expect(api.fetchDiagnoseRuns).toHaveBeenCalledTimes(0)
  })

  it('does not block profile render on parses preload', async () => {
    const response = buildProfileResponse({ policyVersionId: 'test-policy-id' })

    const pending = deferred<ProfileResponse>()
    const pendingPercentiles = deferred<ProfileRolePercentilesResponse>()
    const percentiles: ProfileRolePercentilesResponse = EMPTY_PERCENTILES
    vi.mocked(api.fetchProfileData).mockReturnValueOnce(pending.promise)
    vi.mocked(api.fetchProfileRolePercentiles).mockReturnValueOnce(pendingPercentiles.promise)
    vi.mocked(api.fetchDiagnoseRuns).mockResolvedValue(EMPTY_DIAGNOSE_RUNS)

    window.history.replaceState({}, '', '/?policyVersionId=test-policy-id')
    render(<ProfileClient />)

    expect(await screen.findByText(/Generating profile summary\./)).toBeTruthy()
    expect(screen.getByRole('progressbar')).toBeTruthy()
    expect(screen.getAllByText('Profile payload').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Role parses').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Diagnose catalog').length).toBeGreaterThan(0)

    await waitFor(() => {
      expect(api.fetchProfileRolePercentiles).toHaveBeenCalledWith('test-policy-id')
    })

    pending.resolve(response)

    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull()
    })
    expect(screen.getByRole('button', { name: 'Overview' })).toBeTruthy()

    pendingPercentiles.resolve(percentiles)
  })

  it('loads the default profile when no policy version id is present', async () => {
    const response: ProfileResponse = {
      ...buildProfileResponse({
        policyVersionId: 'default-top-policy-uuid',
        generatedAt: '2026-02-24T10:35:00Z',
        policy: { version: 2, score: 1.5, matches: 12 },
        diagnoseRuns: [],
      }),
      role_percentiles: EMPTY_PERCENTILES,
    }

    vi.mocked(api.fetchProfileDefaultData).mockResolvedValueOnce(response)
    render(<ProfileClient />)

    expect(await screen.findByText('glanky')).toBeTruthy()
    expect(api.fetchProfileDefaultData).toHaveBeenCalledTimes(1)
    expect(api.fetchProfileData).not.toHaveBeenCalled()
    expect(api.fetchProfileRolePercentiles).not.toHaveBeenCalled()
    expect(api.fetchDiagnoseRuns).not.toHaveBeenCalled()
    expect(new URL(window.location.href).searchParams.get('policyVersionId')).toBe('default-top-policy-uuid')
  })

  it('keeps the overview summary in the hero and removes the old KPI strip', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-pill-cleanup',
      generatedAt: '2026-03-01T09:20:00Z',
      policy: { version: 8, rank: 4, score: 1.7, matches: 22 },
      episodes: [
        buildEpisode({ episode_id: 'episode-pill-cleanup-1', reward: 0.9, opponent_name: 'opponent-z', steps: 180 }),
      ],
      derived: {
        kpis: {
          avg_reward: 1.24,
          move_efficiency: 0.65,
          action_success_rate: 0.73,
          junction_control_rate: 0.83,
          resource_retention: 0,
          freeze_vulnerability: 0,
          noop_rate: 0.033,
          reward_consistency: 0,
        },
        instrumentation: {
          compliant: false,
          score: 0.7,
          checks: [
            {
              key: 'created_at',
              kind: 'field',
              coverage: 1,
              present_count: 1,
              total_count: 1,
              status: 'pass',
              message: 'ok',
            },
            {
              key: 'replay_url',
              kind: 'field',
              coverage: 0,
              present_count: 0,
              total_count: 1,
              status: 'missing',
              message: 'missing',
            },
          ],
        },
        unsupported: {
          has_unsupported_state: true,
          issues: [
            {
              code: 'missing_replay_urls',
              severity: 'warn',
              message: 'Some completed episodes have no replay URL.',
              affected_count: 1,
              total_count: 1,
              recommended_action: 'Enable replay artifact upload.',
            },
          ],
        },
      },
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    await waitForProfileLoad()

    expect(screen.getAllByText(/^Reward$/).length).toBeGreaterThan(0)
    expect(screen.getByText(/^Action success$/)).toBeTruthy()
    expect(screen.getByText(/^Junction control$/)).toBeTruthy()
    expect(screen.getByText(/^Clean play$/)).toBeTruthy()
    expect(screen.getByText('Sample percentile from completed episodes.')).toBeTruthy()
    expect(screen.getByText('Reward signal: P100')).toBeTruthy()
    expect(screen.queryByText(/^Data Quality$/)).toBeNull()
    expect(screen.queryByText('Unsupported-state warnings:')).toBeNull()

    expect(screen.queryByText(/^Move Efficiency$/)).toBeNull()
    expect(screen.queryByText(/^Outcome Verdict$/)).toBeNull()
    expect(screen.queryByText(/^Version Trend$/)).toBeNull()
    expect(screen.queryByText(/^Unsupported Issues$/)).toBeNull()
    expect(screen.queryByText(/^Instrumentation Score$/)).toBeNull()
    expect(screen.queryByText(/^Check Failures$/)).toBeNull()
    expect(screen.queryByText(/^Template$/)).toBeNull()
    expect(screen.queryByText(/^Resource Retention$/)).toBeNull()
    expect(screen.queryByText(/^Freeze Vulnerability$/)).toBeNull()
    expect(screen.queryByText(/^Reward Consistency$/)).toBeNull()
  })

  it('renders a profile hero with autogenerated avatar and percentile-based level summary', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-hero-summary',
      generatedAt: '2026-03-02T15:30:00Z',
      policy: { name: 'glanky', version: 11, rank: 2, score: 2.4, matches: 30 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-hero-summary-1',
          reward: 1.6,
          opponent_name: 'opponent-y',
          steps: 200,
        }),
      ],
      derived: {
        kpis: {
          avg_reward: 1.6,
          action_success_rate: 0.89,
          junction_control_rate: 0.71,
          noop_rate: 0.02,
        },
      },
    })

    mockProfileLoad(response, {
      percentiles: {
        pool_id: 'pool-hero-summary',
        pool_name: 'default',
        roles: {
          aligner: [{ key: 'junction.aligned', label: 'Junction aligned', higher_is_better: true }],
          miner: [{ key: 'germanium.deposited', label: 'Germanium deposited', higher_is_better: true }],
          scrambler: [{ key: 'junction.scrambled', label: 'Junction scrambled', higher_is_better: true }],
          scout: [{ key: 'cell.visited', label: 'Cells visited', higher_is_better: true }],
        },
        rows: [
          {
            role: 'aligner',
            percentile: 65.4,
            details: { metrics: { reward: { percentile: 88.2, avg: 1.6, higher_is_better: true, samples: 8 } } },
            updated_at: '2026-03-02T15:30:00Z',
          },
          { role: 'miner', percentile: 44.4, details: {}, updated_at: '2026-03-02T15:30:00Z' },
          { role: 'scrambler', percentile: 66.1, details: {}, updated_at: '2026-03-02T15:30:00Z' },
          { role: 'scout', percentile: 49.2, details: {}, updated_at: '2026-03-02T15:30:00Z' },
        ],
      },
    })
    render(<ProfileClient />)

    await waitForProfileLoad()

    expect(screen.getByRole('img', { name: 'Autogenerated avatar for glanky' })).toBeTruthy()
    expect(screen.getByText('Performance readout')).toBeTruthy()
    expect(screen.getByText('Level 7')).toBeTruthy()
    expect(screen.getByText('Aligner parse')).toBeTruthy()
    expect(screen.getByText('Scout parse')).toBeTruthy()
  })

  it('prefers parse-derived reward percentile when available', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-pill-parse-percentile',
      generatedAt: '2026-03-02T15:30:00Z',
      policy: { version: 9, rank: 3, score: 2.0, matches: 30 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-pill-parse-percentile-1',
          reward: 1.6,
          opponent_name: 'opponent-y',
          steps: 200,
        }),
      ],
      derived: {
        kpis: {
          avg_reward: 1.6,
          action_success_rate: 0.91,
          junction_control_rate: 0.72,
          noop_rate: 0.02,
        },
      },
    })

    mockProfileLoad(response, {
      percentiles: {
        pool_id: 'pool-parse',
        pool_name: 'default',
        roles: {},
        rows: [
          {
            role: 'aligner',
            percentile: 80,
            details: {
              metrics: {
                reward: {
                  percentile: 88.2,
                  avg: 1.6,
                  higher_is_better: true,
                },
              },
              overall_percentile: 80,
            },
            updated_at: '2026-03-02T15:30:00Z',
          },
        ],
      },
    })
    render(<ProfileClient />)

    await waitForProfileLoad()

    await waitFor(() => {
      expect(screen.getByText('Reward signal: P88')).toBeTruthy()
    })
  })

  it('marks missing instrumentation as non-clean data quality', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-pill-missing-inst',
      generatedAt: '2026-03-02T15:30:00Z',
      policy: { version: 10, rank: 3, score: 2.0, matches: 30 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-pill-missing-inst-1',
          reward: 1.6,
          opponent_name: 'opponent-y',
          steps: 200,
        }),
      ],
      derived: {
        kpis: {
          avg_reward: 1.6,
          action_success_rate: 0.91,
          junction_control_rate: 0.72,
          noop_rate: 0.02,
        },
      },
    })

    mockProfileLoad(response, {
      percentiles: {
        pool_id: 'pool-missing-inst',
        pool_name: 'default',
        roles: {},
        rows: [],
      },
    })
    render(<ProfileClient />)

    await waitForProfileLoad()

    expect(screen.getByText('Data quality: partial')).toBeTruthy()
  })

  it('keeps parse summary in the hero and coordination details in their dedicated sections', async () => {
    const response: ProfileResponse = {
      policy: {
        id: 'policy-overview-coordination-layout',
        name: 'glanky',
        version: 11,
        rank: 2,
        score: 2.4,
        matches: 40,
      },
      episodes: [
        {
          episode_id: 'episode-overview-coordination-layout-1',
          status: 'completed',
          reward: 12.4,
          opponent_name: 'unknown',
          team_composition: 'miner,aligner,scout,scrambler',
          diagnostic_tags: [],
          steps: 220,
          replay_url: 'https://www.youtube.com/embed/dQw4w9WgXcQ',
        },
      ],
      season: 'beta-cvc',
      generated_at: '2026-03-03T10:00:00Z',
      derived: {
        kpis: {
          avg_reward: 11.85,
          action_success_rate: 0.89,
          junction_control_rate: 0.71,
          noop_rate: 0.02,
        },
        failures: {},
        opponent_metrics: {
          unknown: {
            count: 5,
            avg_reward: 53.531,
            strategy_profile: {
              aggressive: 0,
              defensive: 50,
              resource_hoarder: 0,
              junction_hunter: 0,
              mobile_scout: 50,
            },
          },
          nim_random: {
            count: 4,
            avg_reward: 1.0,
            strategy_profile: { aggressive: 0, defensive: 0, resource_hoarder: 0, junction_hunter: 0, mobile_scout: 0 },
          },
        },
        matchup: {
          reason: 'Teammate pairings improved overall (global reward delta +4.80).',
          current_avg_reward: 11.85,
          baseline_avg_reward: 7.054,
          global_reward_delta: 4.796,
          evidence_sufficient: true,
          opponent_spread: 52.501,
          best_opponent: 'unknown',
          worst_opponent: 'buggy',
          composition_spread: 8.819,
          best_composition: '?v?',
          worst_composition: '4v4',
          opponent_slices: [
            { key: 'unknown', avg_reward: 53.531, count: 5, delta_vs_baseline: 4.8, delta_vs_policy: 41.681 },
          ],
          composition_slices: [
            { key: '4v4', avg_reward: 2.0, count: 6, delta_vs_baseline: -1.0, delta_vs_policy: -9.85 },
          ],
        },
      },
      selection: {
        sampled_episode_count: 1,
      },
    }

    vi.mocked(api.fetchProfileData).mockResolvedValueOnce(response)
    vi.mocked(api.fetchProfileRolePercentiles).mockResolvedValueOnce({
      pool_id: 'pool-overview-coordination-layout',
      pool_name: 'default',
      roles: {},
      rows: [
        { role: 'aligner', percentile: 65.4, details: {}, updated_at: '2026-03-03T10:00:00Z' },
        { role: 'miner', percentile: 44.4, details: {}, updated_at: '2026-03-03T10:00:00Z' },
        { role: 'scrambler', percentile: 66.1, details: {}, updated_at: '2026-03-03T10:00:00Z' },
        { role: 'scout', percentile: 49.2, details: {}, updated_at: '2026-03-03T10:00:00Z' },
      ],
    })
    vi.mocked(api.fetchDiagnoseRuns).mockResolvedValue({ runs: [] })

    window.history.replaceState({}, '', '/?policyVersionId=policy-overview-coordination-layout')
    render(<ProfileClient />)

    await waitFor(() => {
      expect(screen.queryByRole('progressbar')).toBeNull()
    })

    expect(screen.getByText(/Best parse: Scrambler at P66/)).toBeTruthy()
    expect(screen.queryByText('Parse Percentile Summary')).toBeNull()
    expect(screen.queryByText('Scrambler Parse Metrics')).toBeNull()
    expect(screen.getByText('Best Teammate Pairing')).toBeTruthy()
    expect(screen.getByText('Lowest-Reward Teammate Pairing')).toBeTruthy()
    expect(screen.getByText('Teammate Pairing Diagnosis')).toBeTruthy()
    expect(screen.getByText('Teammate Breakdown')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Coordination' }))

    expect(screen.queryByText('Best Teammate Pairing')).toBeNull()
    expect(screen.queryByText('Teammate Pairing Diagnosis')).toBeNull()
    expect(screen.queryByText('Teammate Breakdown')).toBeNull()
    expect(screen.getByText('Teammate Pairing Slices (Current Relative to Baseline)')).toBeTruthy()
    expect(screen.getByText('Composition Slices')).toBeTruthy()
  })

  it('renders rank over time in the overview instead of the old episode-metric trend', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-rank-trend',
      generatedAt: '2026-03-04T12:00:00Z',
      policy: { version: 12, rank: 3, score: 2.8, matches: 34 },
      episodes: [
        buildEpisode({
          episode_id: 'episode-rank-trend-1',
          reward: 1.5,
          opponent_name: 'opponent-rank',
          steps: 210,
        }),
      ],
      derived: {
        trend: {
          evidence_sufficient: true,
          direction: 'improving',
          reason: 'Recent rank trend is improving (5 places) from v8 to v12.',
          rank_delta_from_oldest: -5,
          points: [
            { id: 'pv-8', version: 8, rank: 8, score: 1.9, matches: 12, has_leaderboard_data: true },
            { id: 'pv-10', version: 10, rank: 6, score: 2.2, matches: 18, has_leaderboard_data: true },
            { id: 'pv-12', version: 12, rank: 3, score: 2.8, matches: 34, has_leaderboard_data: true },
          ],
        },
      },
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    await waitForProfileLoad()

    expect(screen.getByText('Leaderboard Trend Over Time')).toBeTruthy()
    expect(screen.queryByText('Episode Metrics Over Time')).toBeNull()
    expect(screen.getByDisplayValue('Leaderboard rank')).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Leaderboard rank over time' })).toBeTruthy()
    expect(screen.getAllByText('Recent rank trend is improving (5 places) from v8 to v12.').length).toBeGreaterThan(0)
    expect(screen.getByText('v8 (#8)')).toBeTruthy()
    expect(screen.getByText('v12 (#3)')).toBeTruthy()
    expect(screen.getByText('improved 5 places')).toBeTruthy()
  })

  it('loads pantheon motifs when the Pantheon tab is preselected in the URL', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-pantheon',
      generatedAt: '2026-03-05T00:10:00Z',
      policy: { version: 12, score: 3.1, matches: 18 },
    })

    mockProfileLoad(response, { path: '/?policyVersionId=policy-pantheon&tab=pantheon' })
    vi.mocked(api.fetchPantheonStories).mockResolvedValue({
      generated_at: '2026-03-05T00:10:30Z',
      title: 'Pantheon Trajectory Bank',
      description: 'Replay-mined motifs that explain policy behavior above aggregate scores.',
      summary: {
        story_count: 1,
        hall_counts: { fame: 1, same: 0, lame: 0 },
        policy_count: 1,
        replay_linked_count: 1,
        trajectory_story_count: 1,
        learning_target_count: 2,
      },
      stories: [
        {
          story_id: 'motif-1',
          hall: 'fame',
          title: 'Frozen Junction Hold',
          motif: 'Disciplined hold motif',
          summary: 'Held junction through final ticks.',
          policy: 'glanky:v12',
          created_at: '2026-03-05T00:10:10Z',
          source: 'seeded',
          tags: ['junction-control'],
          trajectory: {
            map_name: 'frozen_junction',
            role: 'aligner',
            objective: 'junction-hold',
            outcome: 'win',
            duration_ticks: 284,
          },
          beats: [{ label: 'Stabilize west lane', summary: 'Defenders held the west route.', tick: 34 }],
          evidence: [{ label: 'Control window', detail: 'Held three junctions for 141 ticks.' }],
          learning_targets: ['closing discipline', 'support rotation'],
          replay_url: 'https://example.com/replay',
        },
      ],
    })

    render(<ProfileClient />)

    await waitFor(() => {
      expect(api.fetchPantheonStories).toHaveBeenCalledTimes(1)
    })
    expect(screen.getByText('Frozen Junction Hold')).toBeTruthy()
    expect(screen.getByText('Hall of Fame')).toBeTruthy()
    expect(screen.getByText('Trajectory-backed')).toBeTruthy()
    expect(screen.getByText('Stabilize west lane')).toBeTruthy()
  })

  it('updates the tab query parameter when switching profile tabs', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-tab-sync',
      generatedAt: '2026-03-05T00:10:00Z',
      policy: { version: 12, score: 3.1, matches: 18 },
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    await waitForProfileLoad()

    fireEvent.click(screen.getByRole('button', { name: 'Capabilities' }))
    expect(window.location.search).toContain('tab=capabilities')
    expect(window.location.search).toContain(`policyVersionId=${response.policy.id}`)

    fireEvent.click(screen.getByRole('button', { name: 'Episodes' }))
    expect(window.location.search).toContain('tab=performance')
    expect(window.location.search).toContain(`policyVersionId=${response.policy.id}`)
  })

  it('derives Pantheon summary details from legacy responses without summary metadata', async () => {
    const response: ProfileResponse = {
      policy: { id: 'policy-pantheon-legacy', name: 'glanky', version: 13, rank: 1, score: 3.2, matches: 19 },
      episodes: [],
      season: 'beta-cvc',
      generated_at: '2026-03-05T00:11:00Z',
      derived: {
        kpis: {},
        failures: {},
        opponent_metrics: {},
      },
      selection: {
        sampled_episode_count: 0,
      },
    }

    vi.mocked(api.fetchProfileData).mockResolvedValueOnce(response)
    vi.mocked(api.fetchProfileRolePercentiles).mockResolvedValueOnce({
      pool_id: 'pool-1',
      pool_name: 'default',
      roles: {},
      rows: [],
    })
    vi.mocked(api.fetchDiagnoseRuns).mockResolvedValue({ runs: [] })
    vi.mocked(api.fetchPantheonStories).mockResolvedValue({
      generated_at: '2026-03-05T00:11:30Z',
      stories: [
        {
          story_id: 'legacy-story',
          hall: 'fame',
          title: 'Legacy Story',
          motif: 'Legacy motif',
          summary: 'Legacy summary.',
          policy: ' policy-a ',
          created_at: '2026-03-05T00:11:10Z',
          replay_url: 'https://example.com/replay',
          learning_targets: ['rotation discipline'],
        },
      ],
    })

    window.history.replaceState({}, '', '/?policyVersionId=policy-pantheon-legacy&tab=pantheon')
    render(<ProfileClient />)

    expect(await screen.findByText('Legacy Story')).toBeTruthy()
    expect(screen.getByText('Pantheon Trajectory Bank')).toBeTruthy()
    expect(screen.getByText('Policies Covered').closest('article')?.textContent).toContain('1')
    expect(screen.getByText('Replay-linked').closest('article')?.textContent).toContain('1')
  })

  it('hides Pantheon KPI cards when the Pantheon fetch fails', async () => {
    const response: ProfileResponse = {
      policy: { id: 'policy-pantheon-error', name: 'glanky', version: 14, rank: 1, score: 3.3, matches: 20 },
      episodes: [],
      season: 'beta-cvc',
      generated_at: '2026-03-05T00:12:00Z',
      derived: {
        kpis: {},
        failures: {},
        opponent_metrics: {},
      },
      selection: {
        sampled_episode_count: 0,
      },
    }

    vi.mocked(api.fetchProfileData).mockResolvedValueOnce(response)
    vi.mocked(api.fetchProfileRolePercentiles).mockResolvedValueOnce({
      pool_id: 'pool-1',
      pool_name: 'default',
      roles: {},
      rows: [],
    })
    vi.mocked(api.fetchDiagnoseRuns).mockResolvedValue({ runs: [] })
    vi.mocked(api.fetchPantheonStories).mockRejectedValue(new Error('401: Failed to authenticate'))

    window.history.replaceState({}, '', '/?policyVersionId=policy-pantheon-error&tab=pantheon')
    render(<ProfileClient />)

    expect(await screen.findByText(/Failed to authenticate/)).toBeTruthy()
    expect(screen.queryByText('Policies Covered')).toBeNull()
    expect(screen.queryByText('Trajectory-backed')).toBeNull()
  })

  it('does not refetch parse percentiles when switching non-coordination tabs', async () => {
    const response = buildProfileResponse({
      policyVersionId: 'policy-123',
      generatedAt: '2026-02-24T10:35:00Z',
      policy: { version: 2, score: 1.5, matches: 12 },
    })

    mockProfileLoad(response)
    render(<ProfileClient />)

    await waitFor(() => {
      expect(api.fetchProfileRolePercentiles).toHaveBeenCalledTimes(1)
    })

    fireEvent.click(screen.getByRole('button', { name: 'Episodes' }))
    fireEvent.click(screen.getByRole('button', { name: 'Capabilities' }))
    fireEvent.click(screen.getByRole('button', { name: 'Overview' }))

    expect(api.fetchProfileRolePercentiles).toHaveBeenCalledTimes(1)
  })
})
