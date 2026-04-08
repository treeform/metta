// @vitest-environment node

import { afterEach, describe, expect, it, vi } from 'vitest'

import { diagnoseArtifactUrl, fetchDiagnoseManifest } from './api'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('diagnose api server requests', () => {
  it('uses an absolute backend URL for server-side fetches while keeping artifact links on the proxy path', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ run_id: 'run id' })))
    vi.stubGlobal('fetch', fetchMock)

    await fetchDiagnoseManifest('run id')

    expect(String(fetchMock.mock.calls[0][0])).toBe('http://127.0.0.1:8010/diagnose/v1/runs/run%20id/manifest')
    expect(diagnoseArtifactUrl('run id', 'report.html')).toBe(
      '/api/vibeservatory/diagnose/v1/runs/run%20id/artifacts/report.html'
    )
  })
})
