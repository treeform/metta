import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchPantheonStories } from '../lib/api'
import PantheonPage from './page'

vi.mock('../lib/api', () => ({
  fetchPantheonStories: vi.fn(),
}))

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

describe('PantheonPage', () => {
  it('shows an empty state when there are no stories', async () => {
    vi.mocked(fetchPantheonStories).mockResolvedValue({
      generated_at: '2026-03-06T00:00:00Z',
      title: 'Pantheon Trajectory Bank',
      description: 'Replay-mined motifs.',
      summary: {
        story_count: 0,
        hall_counts: { fame: 0, same: 0, lame: 0 },
        policy_count: 0,
        replay_linked_count: 0,
        trajectory_story_count: 0,
        learning_target_count: 0,
      },
      stories: [],
    })

    render(<PantheonPage />)

    expect(await screen.findByText('No Pantheon stories found yet.')).toBeTruthy()
    expect(screen.queryByLabelText('Vibeservatory surfaces')).toBeNull()
  })

  it('shows grouped hall counts from API data', async () => {
    vi.mocked(fetchPantheonStories).mockResolvedValue({
      generated_at: '2026-03-06T00:00:00Z',
      title: 'Pantheon Trajectory Bank',
      description: 'Replay-mined motifs.',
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
          story_id: 'story-1',
          hall: 'fame',
          title: 'Fame Story',
          motif: 'motif',
          summary: 'summary',
          policy: 'policy-a',
          created_at: '2026-03-06T00:00:00Z',
          trajectory: {
            map_name: 'frozen_junction',
            role: 'aligner',
            objective: 'junction-hold',
            outcome: 'win',
            duration_ticks: 280,
          },
          beats: [{ label: 'Stabilize lane', summary: 'Hold the west lane.', tick: 33 }],
          evidence: [{ label: 'Control window', detail: 'Held 3 junctions for 141 ticks.' }],
          learning_targets: ['closing discipline', 'support rotation'],
          replay_url: 'https://example.com/replay',
        },
      ],
    })

    render(<PantheonPage />)

    expect(await screen.findByText('Hall of Fame')).toBeTruthy()
    expect(screen.getByText('Fame Story')).toBeTruthy()
    expect(screen.getAllByText('Trajectory-backed').length).toBeGreaterThan(0)
    expect(screen.getByText('Stabilize lane')).toBeTruthy()
    expect(screen.getByText('Control window')).toBeTruthy()
    expect(screen.getByText('closing discipline')).toBeTruthy()
  })

  it('derives summary and fallback copy for legacy Pantheon responses', async () => {
    vi.mocked(fetchPantheonStories).mockResolvedValue({
      generated_at: '2026-03-06T00:00:00Z',
      stories: [
        {
          story_id: 'legacy-story',
          hall: 'fame',
          title: 'Legacy Story',
          motif: 'legacy motif',
          summary: 'legacy summary',
          policy: ' policy-a ',
          created_at: '2026-03-06T00:00:00Z',
          replay_url: 'https://example.com/replay',
          learning_targets: ['rotation discipline'],
        },
      ],
    })

    render(<PantheonPage />)

    expect(await screen.findByText('Pantheon Trajectory Bank')).toBeTruthy()
    expect(screen.getByText('Legacy Story')).toBeTruthy()
    expect(screen.getByText('Policies Covered').closest('article')?.textContent).toContain('1')
    expect(screen.getByText('Replay-linked').closest('article')?.textContent).toContain('1')
  })

  it('hides KPI cards when Pantheon fetch fails', async () => {
    vi.mocked(fetchPantheonStories).mockRejectedValue(new Error('401: Failed to authenticate'))

    render(<PantheonPage />)

    expect(await screen.findByText(/Failed to authenticate/)).toBeTruthy()
    expect(screen.queryByText('Policies Covered')).toBeNull()
    expect(screen.queryByText('Trajectory-backed')).toBeNull()
  })
})
