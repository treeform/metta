'use client'

import { useEffect, useMemo, useState } from 'react'

import { fetchPantheonStories, type PantheonStoriesResponse, type PantheonStory } from '../lib/api'

const PANTHEON_HALLS = ['fame', 'same', 'lame'] as const
const PANTHEON_HALL_LABELS: Record<(typeof PANTHEON_HALLS)[number], string> = {
  fame: 'Hall of Fame',
  same: 'Hall of Same',
  lame: 'Hall of Lame',
}
function pantheonSummaryFromStories(stories: PantheonStory[]): NonNullable<PantheonStoriesResponse['summary']> {
  const hall_counts = { fame: 0, same: 0, lame: 0 }
  const policies = new Set<string>()
  const learningTargets = new Set<string>()
  let replayLinkedCount = 0
  let trajectoryStoryCount = 0

  for (const story of stories) {
    hall_counts[story.hall] += 1
    if (story.replay_url?.trim()) replayLinkedCount += 1
    if (story.trajectory || story.beats?.length || story.evidence?.length) trajectoryStoryCount += 1
    if (story.policy.trim()) policies.add(story.policy.trim())
    for (const target of story.learning_targets ?? []) {
      if (target.trim()) learningTargets.add(target.trim())
    }
  }

  return {
    story_count: stories.length,
    hall_counts,
    policy_count: policies.size,
    replay_linked_count: replayLinkedCount,
    trajectory_story_count: trajectoryStoryCount,
    learning_target_count: learningTargets.size,
  }
}

function pantheonStoriesByHall(stories: PantheonStory[]): Record<(typeof PANTHEON_HALLS)[number], PantheonStory[]> {
  return PANTHEON_HALLS.reduce(
    (groups, hall) => {
      groups[hall] = stories.filter((story) => story.hall === hall)
      return groups
    },
    {
      fame: [] as PantheonStory[],
      same: [] as PantheonStory[],
      lame: [] as PantheonStory[],
    }
  )
}

function trajectoryFields(story: PantheonStory): string[] {
  const trajectory = story.trajectory
  if (!trajectory) return []
  return [
    trajectory.map_name ? `map ${trajectory.map_name}` : null,
    trajectory.role ? `role ${trajectory.role}` : null,
    trajectory.objective ? `objective ${trajectory.objective}` : null,
    trajectory.outcome ? `outcome ${trajectory.outcome}` : null,
    trajectory.duration_ticks != null ? `${trajectory.duration_ticks} ticks` : null,
  ].filter((value): value is string => value !== null)
}

function StoryCard({ story }: { story: PantheonStory }) {
  const trajectory = trajectoryFields(story)
  return (
    <article className="pantheon-story-card">
      <div className="pantheon-story-head">
        <strong>{story.title}</strong>
        <span>{story.source ?? 'unknown'}</span>
      </div>
      <p style={{ margin: 0 }}>{story.motif}</p>
      <p className="pantheon-story-summary" style={{ margin: 0 }}>
        {story.summary}
      </p>
      <p className="pantheon-story-meta">
        policy <code>{story.policy}</code>
        {story.run_id ? (
          <>
            {' '}
            · run <code>{story.run_id}</code>
          </>
        ) : null}
        {story.episode_id ? (
          <>
            {' '}
            · episode <code>{story.episode_id}</code>
          </>
        ) : null}
      </p>
      {trajectory.length > 0 ? <p className="pantheon-story-meta">{trajectory.join(' · ')}</p> : null}
      {story.beats && story.beats.length > 0 ? (
        <section className="pantheon-story-section">
          <strong>Trajectory beats</strong>
          <div className="pantheon-story-list">
            {story.beats.map((beat) => (
              <p key={`${story.story_id}-${beat.label}-${beat.tick ?? 'na'}`} style={{ margin: 0 }}>
                <span className="pantheon-story-emphasis">{beat.label}</span>
                {beat.tick != null ? ` · tick ${beat.tick}` : ''}
                {`: ${beat.summary}`}
              </p>
            ))}
          </div>
        </section>
      ) : null}
      {story.evidence && story.evidence.length > 0 ? (
        <section className="pantheon-story-section">
          <strong>Evidence</strong>
          <div className="pantheon-story-list">
            {story.evidence.map((item) => (
              <p key={`${story.story_id}-${item.label}`} style={{ margin: 0 }}>
                <span className="pantheon-story-emphasis">{item.label}</span>
                {`: ${item.detail}`}
              </p>
            ))}
          </div>
        </section>
      ) : null}
      {story.learning_targets && story.learning_targets.length > 0 ? (
        <div className="pantheon-chip-row">
          {story.learning_targets.map((target) => (
            <span key={`${story.story_id}-${target}`} className="pantheon-chip">
              {target}
            </span>
          ))}
        </div>
      ) : null}
      {Array.isArray(story.tags) && story.tags.length > 0 ? (
        <p className="pantheon-story-tags">
          tags: <code>{story.tags.join(', ')}</code>
        </p>
      ) : null}
      {story.replay_url ? (
        <a href={story.replay_url} target="_blank" rel="noreferrer">
          Open replay
        </a>
      ) : null}
    </article>
  )
}

export default function PantheonPage() {
  const [response, setResponse] = useState<PantheonStoriesResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    void fetchPantheonStories()
      .then((nextResponse) => {
        if (cancelled) return
        setResponse(nextResponse)
        setError(null)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setResponse(null)
        setError(err instanceof Error ? err.message : String(err))
      })
      .finally(() => {
        if (cancelled) return
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const stories = response?.stories ?? []
  const summary = response ? (response.summary ?? pantheonSummaryFromStories(stories)) : null
  const storiesByHall = useMemo(() => pantheonStoriesByHall(stories), [stories])

  return (
    <main className="grid" style={{ gap: 16 }}>
      <section className="card grid" style={{ gap: 8 }}>
        <h1 style={{ margin: 0 }}>{response?.title ?? 'Pantheon Trajectory Bank'}</h1>
        <p style={{ margin: 0 }}>
          {response?.description ??
            'Replay-mined motifs grouped into fame, same, and lame so trajectory analysis can explain behavior above aggregate scores.'}
        </p>
      </section>

      {summary && !loading && !error ? (
        <section className="pantheon-kpi-grid">
          <article className="card pantheon-kpi-card">
            <span>Motif Stories</span>
            <strong>{summary.story_count}</strong>
          </article>
          <article className="card pantheon-kpi-card">
            <span>Policies Covered</span>
            <strong>{summary.policy_count}</strong>
          </article>
          <article className="card pantheon-kpi-card">
            <span>Replay-linked</span>
            <strong>{summary.replay_linked_count}</strong>
          </article>
          <article className="card pantheon-kpi-card">
            <span>Trajectory-backed</span>
            <strong>{summary.trajectory_story_count}</strong>
          </article>
        </section>
      ) : null}

      {loading ? (
        <section className="card">
          <p style={{ margin: 0 }}>Loading Pantheon motifs...</p>
        </section>
      ) : error ? (
        <section className="card">
          <p className="pantheon-error" style={{ margin: 0 }}>
            <strong>Error:</strong> {error}
          </p>
        </section>
      ) : stories.length === 0 ? (
        <section className="card">
          <p style={{ margin: 0 }}>No Pantheon stories found yet.</p>
        </section>
      ) : (
        <section className="pantheon-hall-grid">
          {PANTHEON_HALLS.map((hall) => (
            <article key={hall} className={`card pantheon-hall-card pantheon-hall-${hall}`}>
              <div className="pantheon-hall-head">
                <h2 style={{ margin: 0 }}>{PANTHEON_HALL_LABELS[hall]}</h2>
                <span>{storiesByHall[hall].length}</span>
              </div>
              <div className="grid" style={{ gap: 8 }}>
                {storiesByHall[hall].map((story) => (
                  <StoryCard key={story.story_id} story={story} />
                ))}
              </div>
            </article>
          ))}
        </section>
      )}
    </main>
  )
}
