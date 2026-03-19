import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { type DiagnoseManifest, type DiagnoseRunsResponse, fetchDiagnoseRuns } from '../lib/api'
import { DiagnoseIndexClient } from './DiagnoseIndexClient'

vi.mock('../lib/api', () => ({
  fetchDiagnoseRuns: vi.fn(),
}))

let latestOnUploaded: ((uploaded: { run_id: string; manifest: null }) => void) | null = null
type DiagnoseManifestWithoutArtifacts = Omit<DiagnoseManifest, 'artifact_files'>

vi.mock('./DiagnoseUploadPanel', () => ({
  DiagnoseUploadPanel: ({ onUploaded }: { onUploaded?: (uploaded: { run_id: string; manifest: null }) => void }) => {
    latestOnUploaded = onUploaded ?? null
    return <div>upload-panel</div>
  },
}))

describe('DiagnoseIndexClient', () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    latestOnUploaded = null
  })

  it('omits the old back link copy', async () => {
    vi.mocked(fetchDiagnoseRuns).mockResolvedValue({ runs: [] })

    render(<DiagnoseIndexClient />)

    expect(await screen.findByText('No local runs found.')).toBeTruthy()
    expect(screen.queryByText(/← Back to/i)).toBeNull()
    expect(screen.queryByLabelText('Vibeservatory surfaces')).toBeNull()
  })

  it('preserves uploaded runs when an older load resolves later', async () => {
    let resolveFetch: ((value: DiagnoseRunsResponse) => void) | null = null
    const pendingFetch = new Promise<DiagnoseRunsResponse>((resolve) => {
      resolveFetch = resolve
    })
    vi.mocked(fetchDiagnoseRuns).mockReturnValue(pendingFetch)

    render(<DiagnoseIndexClient />)

    expect(latestOnUploaded).toBeTruthy()
    await act(async () => {
      latestOnUploaded?.({ run_id: 'run-uploaded', manifest: null })
    })

    await act(async () => {
      resolveFetch?.({ runs: [] })
      await pendingFetch
    })

    expect(screen.getByText('run-uploaded')).toBeTruthy()
    expect(screen.queryByText('No local runs found.')).toBeNull()
  })

  it('renders runs whose manifest omits artifact_files', async () => {
    const manifestWithoutArtifacts: DiagnoseManifestWithoutArtifacts = {
      run_id: 'run-missing-artifacts',
      created_at: '2026-03-18T18:00:00Z',
      command: 'metta diagnose',
      policy: 'steady-policy',
      pack_id: 'pack-alpha',
      pack_version: '42',
      stage_status: 'interpretation',
      run_status: 'complete',
      diagnose_validity: {
        valid: true,
        failed_check_ids: [],
        checks: [],
      },
      interpretation_stability: {
        stable: true,
      },
    }

    vi.mocked(fetchDiagnoseRuns).mockResolvedValue({
      runs: [
        {
          run_id: 'run-missing-artifacts',
          manifest: manifestWithoutArtifacts as unknown as DiagnoseManifest,
        },
      ],
    })

    render(<DiagnoseIndexClient />)

    expect(await screen.findByText('steady-policy (pack-alpha:42)')).toBeTruthy()
    expect(screen.getByText('Artifacts').parentElement?.textContent).toContain('0')
  })
})
