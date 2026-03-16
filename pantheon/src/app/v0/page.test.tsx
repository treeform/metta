import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { fetchPantheonStories } from '../../lib/api'
import PantheonV0Page from './page'

vi.mock('../../lib/api', () => ({
  fetchPantheonStories: vi.fn(),
}))

describe('PantheonV0Page', () => {
  it('serves the same pantheon surface as /pantheon', async () => {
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

    render(<PantheonV0Page />)

    expect(await screen.findByText('Pantheon Trajectory Bank')).toBeTruthy()
  })
})
