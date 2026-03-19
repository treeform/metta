import { cleanup, render, screen, waitFor } from '@testing-library/react'
import type { ComponentType } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ProfileResponse, ProfileRolePercentilesResponse } from '../lib/api'

const PROFILE_CACHE_STORAGE_KEY = 'policy-profile-response-cache:v1'
const ROLE_PERCENTILES_CACHE_STORAGE_KEY = 'policy-profile-role-percentiles-cache:v1'

const PROFILE_API_BASE_URL = 'https://api.profile.softmax-research.net'

type ProfileClientApiMocks = {
  fetchProfileData: ReturnType<typeof vi.fn>
  fetchProfileDefaultData: ReturnType<typeof vi.fn>
  fetchProfileAnalysis: ReturnType<typeof vi.fn>
  fetchProfileRolePercentiles: ReturnType<typeof vi.fn>
  fetchDiagnoseRuns: ReturnType<typeof vi.fn>
  fetchDiagnoseManifest: ReturnType<typeof vi.fn>
  fetchDiagnoseDoctorNote: ReturnType<typeof vi.fn>
  fetchPantheonStories: ReturnType<typeof vi.fn>
}

async function loadProfileClientWithMocks(): Promise<{
  ProfileClient: ComponentType
  mocks: ProfileClientApiMocks
}> {
  vi.resetModules()

  const mocks: ProfileClientApiMocks = {
    fetchProfileData: vi.fn(),
    fetchProfileDefaultData: vi.fn(),
    fetchProfileAnalysis: vi.fn(),
    fetchProfileRolePercentiles: vi.fn(),
    fetchDiagnoseRuns: vi.fn(),
    fetchDiagnoseManifest: vi.fn(),
    fetchDiagnoseDoctorNote: vi.fn(),
    fetchPantheonStories: vi.fn(),
  }

  vi.doMock('../lib/api', () => ({
    PROFILE_API_BASE_URL,
    ...mocks,
  }))

  const { ProfileClient } = await import('./ProfileClient')
  return { ProfileClient, mocks }
}

function buildProfileResponse(
  policyVersionId: string,
  policyName: string,
  generatedAt = '2026-02-24T10:35:00Z'
): ProfileResponse {
  return {
    policy: { id: policyVersionId, name: policyName, version: 2, rank: 1, score: 1.5, matches: 12 },
    episodes: [],
    season: 'beta-cvc',
    generated_at: generatedAt,
    derived: {
      kpis: {},
      failures: {},
      opponent_metrics: {},
    },
    selection: {
      sampled_episode_count: 0,
    },
  }
}

function buildPercentilesResponse(): ProfileRolePercentilesResponse {
  return {
    pool_id: 'pool-1',
    pool_name: 'default',
    roles: {},
    rows: [],
  }
}

function createStorageMock(): Storage {
  const map = new Map<string, string>()
  return {
    get length() {
      return map.size
    },
    clear() {
      map.clear()
    },
    getItem(key: string) {
      return map.has(key) ? map.get(key)! : null
    },
    key(index: number) {
      return [...map.keys()][index] ?? null
    },
    removeItem(key: string) {
      map.delete(key)
    },
    setItem(key: string, value: string) {
      map.set(key, value)
    },
  }
}

beforeEach(() => {
  const storage = createStorageMock()
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: storage,
  })
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: storage,
  })
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  window.history.replaceState({}, '', '/')
  vi.unmock('../lib/api')
  vi.resetModules()
  vi.clearAllMocks()
})

describe('ProfileClient cache persistence', () => {
  it('persists profile + parses caches to localStorage after a successful load', async () => {
    const response = buildProfileResponse('policy-cache-write', 'cache-write-policy')
    const percentiles = buildPercentilesResponse()
    const { ProfileClient, mocks } = await loadProfileClientWithMocks()

    mocks.fetchProfileData.mockResolvedValueOnce(response)
    mocks.fetchProfileRolePercentiles.mockResolvedValueOnce(percentiles)
    mocks.fetchDiagnoseRuns.mockResolvedValue({ runs: [] })

    window.history.replaceState({}, '', '/?policyVersionId=policy-cache-write')
    render(<ProfileClient />)

    await waitFor(() => {
      expect(mocks.fetchProfileData).toHaveBeenCalledWith('policy-cache-write')
    })
    await waitFor(() => {
      expect(mocks.fetchProfileRolePercentiles).toHaveBeenCalledWith('policy-cache-write')
    })

    const rawProfileCache = window.localStorage.getItem(PROFILE_CACHE_STORAGE_KEY)
    const rawRoleCache = window.localStorage.getItem(ROLE_PERCENTILES_CACHE_STORAGE_KEY)
    expect(rawProfileCache).toBeTruthy()
    expect(rawRoleCache).toBeTruthy()

    const parsedProfileCache = JSON.parse(String(rawProfileCache)) as {
      entries: Array<{ policyVersionId: string }>
    }
    const parsedRoleCache = JSON.parse(String(rawRoleCache)) as {
      entries: Array<{ cacheKey: string }>
    }

    expect(parsedProfileCache.entries.some((entry) => entry.policyVersionId === 'policy-cache-write')).toBe(true)
    expect(parsedRoleCache.entries.some((entry) => entry.cacheKey.startsWith('policy-cache-write:'))).toBe(true)
  })

  it('hydrates from valid persisted cache and skips network fetches for profile/parses', async () => {
    const cachedResponse = buildProfileResponse('policy-cache-hit', 'cached-policy')
    const savedAtMs = Date.now()
    window.localStorage.setItem(
      PROFILE_CACHE_STORAGE_KEY,
      JSON.stringify({
        version: 1,
        apiBaseUrl: PROFILE_API_BASE_URL,
        savedAtMs,
        entries: [{ policyVersionId: 'policy-cache-hit', response: cachedResponse }],
      })
    )
    window.localStorage.setItem(
      ROLE_PERCENTILES_CACHE_STORAGE_KEY,
      JSON.stringify({
        version: 1,
        apiBaseUrl: PROFILE_API_BASE_URL,
        savedAtMs,
        entries: [
          { cacheKey: `policy-cache-hit:${cachedResponse.generated_at}`, response: buildPercentilesResponse() },
        ],
      })
    )

    const { ProfileClient, mocks } = await loadProfileClientWithMocks()
    mocks.fetchDiagnoseRuns.mockResolvedValue({ runs: [] })

    window.history.replaceState({}, '', '/?policyVersionId=policy-cache-hit')
    render(<ProfileClient />)

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Overview' })).toBeTruthy()
    })
    expect(mocks.fetchProfileData).not.toHaveBeenCalled()
    expect(mocks.fetchProfileRolePercentiles).not.toHaveBeenCalled()
  })

  it('ignores expired persisted cache entries and refetches profile data', async () => {
    const expiredCachedResponse = buildProfileResponse('policy-cache-expired', 'stale-policy')
    const liveResponse = buildProfileResponse('policy-cache-expired', 'live-policy')
    window.localStorage.setItem(
      PROFILE_CACHE_STORAGE_KEY,
      JSON.stringify({
        version: 1,
        apiBaseUrl: PROFILE_API_BASE_URL,
        savedAtMs: Date.now() - 31 * 60 * 1000,
        entries: [{ policyVersionId: 'policy-cache-expired', response: expiredCachedResponse }],
      })
    )

    const { ProfileClient, mocks } = await loadProfileClientWithMocks()
    mocks.fetchProfileData.mockResolvedValueOnce(liveResponse)
    mocks.fetchProfileRolePercentiles.mockResolvedValueOnce(buildPercentilesResponse())
    mocks.fetchDiagnoseRuns.mockResolvedValue({ runs: [] })

    window.history.replaceState({}, '', '/?policyVersionId=policy-cache-expired')
    render(<ProfileClient />)

    await waitFor(() => {
      expect(mocks.fetchProfileData).toHaveBeenCalledWith('policy-cache-expired')
    })
    expect(await screen.findByText('live-policy')).toBeTruthy()
  })
})
