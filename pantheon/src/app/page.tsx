'use client'

import { useEffect, useMemo, useState } from 'react'

import { fetchPantheonStories, type PantheonStoriesResponse, type PantheonStory } from '../lib/api'

const PANTHEON_HALLS = ['fame', 'same', 'lame'] as const

const PANTHEON_HALL_LABELS: Record<(typeof PANTHEON_HALLS)[number], string> = {
  fame: 'Hall of Fame',
  same: 'Hall of Same',
  lame: 'Hall of Lame',
}

const PANTHEON_HALL_DESCRIPTIONS: Record<(typeof PANTHEON_HALLS)[number], string> = {
  fame: 'Patterns worth copying into future training, evals, and retrieval sets.',
  same: 'Stable common motifs that define the current meta and should stay legible.',
  lame: 'Failure loops and timing misses that deserve fast diagnosis and explicit counter-training.',
}
const EMPTY_STORIES: PantheonStory[] = []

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

function formatGeneratedLabel(value: string | undefined): string {
  if (!value) return 'Awaiting stories'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function formatHallShare(count: number, total: number): string {
  if (total <= 0) return '0%'
  return `${Math.round((count / total) * 100)}% of library`
}

function StoryCard({ story }: { story: PantheonStory }) {
  const trajectory = trajectoryFields(story)

  return (
    <article className={`pantheon-story-card pantheon-story-card-${story.hall}`}>
      <div className="pantheon-story-head">
        <div className="pantheon-story-heading">
          <p className="pantheon-story-kicker">{story.motif}</p>
          <h3 className="pantheon-story-title">{story.title}</h3>
        </div>
        <span className="pantheon-story-source">{story.source ?? 'seeded'}</span>
      </div>

      <p className="pantheon-story-summary">{story.summary}</p>

      <div className="pantheon-detail-grid">
        <div>
          <span>Policy</span>
          <strong>{story.policy}</strong>
        </div>
        {story.run_id ? (
          <div>
            <span>Run</span>
            <strong>
              <code>{story.run_id}</code>
            </strong>
          </div>
        ) : null}
        {story.episode_id ? (
          <div>
            <span>Episode</span>
            <strong>
              <code>{story.episode_id}</code>
            </strong>
          </div>
        ) : null}
        {story.created_at ? (
          <div>
            <span>Captured</span>
            <strong>{formatGeneratedLabel(story.created_at)}</strong>
          </div>
        ) : null}
      </div>

      {trajectory.length > 0 ? (
        <div className="pantheon-story-rail">
          <span>Trajectory</span>
          <p>{trajectory.join(' · ')}</p>
        </div>
      ) : null}

      {story.beats && story.beats.length > 0 ? (
        <section className="pantheon-story-section">
          <div className="pantheon-story-section-head">
            <strong>Trajectory Beats</strong>
            <span>{story.beats.length}</span>
          </div>
          <div className="pantheon-story-list">
            {story.beats.map((beat) => (
              <p key={`${story.story_id}-${beat.label}-${beat.tick ?? 'na'}`}>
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
          <div className="pantheon-story-section-head">
            <strong>Evidence</strong>
            <span>{story.evidence.length}</span>
          </div>
          <div className="pantheon-story-list">
            {story.evidence.map((item) => (
              <p key={`${story.story_id}-${item.label}`}>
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

      <div className="pantheon-story-footer">
        {Array.isArray(story.tags) && story.tags.length > 0 ? (
          <p className="pantheon-story-tags">
            <span>tags</span>
            <code>{story.tags.join(', ')}</code>
          </p>
        ) : (
          <span className="pantheon-story-tags pantheon-story-tags-empty">No tags recorded</span>
        )}
        {story.replay_url ? (
          <a className="pantheon-story-link" href={story.replay_url} target="_blank" rel="noreferrer">
            Open Replay
          </a>
        ) : null}
      </div>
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

  const stories = response?.stories ?? EMPTY_STORIES
  const summary = response ? (response.summary ?? pantheonSummaryFromStories(stories)) : null
  const storiesByHall = useMemo(() => pantheonStoriesByHall(stories), [stories])
  const surfaceTitle = response?.title?.trim() || 'Pantheon Trajectory Bank'
  const heroBadges = summary
    ? [
        `${summary.hall_counts.fame} fame motifs`,
        `${summary.replay_linked_count} replay-linked`,
        `${summary.learning_target_count} training targets`,
      ]
    : ['trajectory library', 'replay-linked evidence', 'retrieval-ready motifs']
  const summaryCards = summary
    ? [
        ['Motif Stories', summary.story_count],
        ['Policies Covered', summary.policy_count],
        ['Replay-linked', summary.replay_linked_count],
        ['Trajectory-backed', summary.trajectory_story_count],
        ['Learning Targets', summary.learning_target_count],
      ]
    : []

  return (
    <main className="pantheon-shell">
      <section className="pantheon-card">
        <div className="pantheon-page">
          <section className="pantheon-hero">
            <div className="pantheon-hero-copy">
              <p className="pantheon-kicker">Trajectory Story Bank</p>
              <div className="pantheon-title-row">
                <h1>Pantheon</h1>
                <p className="pantheon-subtitle">{surfaceTitle}</p>
              </div>
              <p className="pantheon-description">
                {response?.description ??
                  'Replay-mined motifs grouped into fame, same, and lame so trajectory analysis can explain behavior above aggregate scores.'}
              </p>
              <div className="pantheon-hero-badge-row">
                {heroBadges.map((badge) => (
                  <span key={badge} className="pantheon-hero-badge">
                    {badge}
                  </span>
                ))}
              </div>
            </div>

            <div className="pantheon-hero-meta">
              <article className="pantheon-meta-card">
                <span>Generated</span>
                <strong>{formatGeneratedLabel(response?.generated_at)}</strong>
                <p>Latest refresh of the surface-visible motif library.</p>
              </article>
              <article className="pantheon-meta-card">
                <span>Coverage</span>
                <strong>{summary ? `${summary.policy_count} policies` : 'Waiting on data'}</strong>
                <p>Cross-run motif coverage that can seed evaluation review and retrieval.</p>
              </article>
              <article className="pantheon-meta-card">
                <span>Signal Quality</span>
                <strong>{summary ? `${summary.trajectory_story_count} trajectory-backed` : 'Pending'}</strong>
                <p>Stories carrying explicit beats or evidence rather than raw narrative copy alone.</p>
              </article>
            </div>
          </section>

          {summary && !loading && !error ? (
            <section className="pantheon-summary-grid">
              {summaryCards.map(([label, value]) => (
                <article key={label} className="pantheon-summary-card">
                  <span>{label}</span>
                  <strong>{value}</strong>
                </article>
              ))}
            </section>
          ) : null}

          {loading ? (
            <section className="pantheon-state-panel">
              <strong>Loading Pantheon motifs...</strong>
              <p>Refreshing the current motif bank and trajectory evidence.</p>
            </section>
          ) : error ? (
            <section className="pantheon-state-panel pantheon-state-panel-error">
              <strong>Error</strong>
              <p>{error}</p>
            </section>
          ) : stories.length === 0 ? (
            <section className="pantheon-state-panel">
              <strong>No Pantheon stories found yet.</strong>
              <p>Export trajectory bundles into the Pantheon root to start building this atlas.</p>
            </section>
          ) : (
            <section className="pantheon-hall-stack">
              {PANTHEON_HALLS.map((hall) => (
                <article key={hall} className={`pantheon-hall-card pantheon-hall-${hall}`}>
                  <header className="pantheon-hall-head">
                    <div>
                      <p className="pantheon-hall-kicker">{PANTHEON_HALL_DESCRIPTIONS[hall]}</p>
                      <h2>{PANTHEON_HALL_LABELS[hall]}</h2>
                    </div>
                    <div className="pantheon-hall-metrics">
                      <strong>{storiesByHall[hall].length}</strong>
                      <span>{formatHallShare(storiesByHall[hall].length, stories.length)}</span>
                    </div>
                  </header>

                  {storiesByHall[hall].length > 0 ? (
                    <div className="pantheon-story-grid">
                      {storiesByHall[hall].map((story) => (
                        <StoryCard key={story.story_id} story={story} />
                      ))}
                    </div>
                  ) : (
                    <div className="pantheon-empty-hall">
                      <strong>No stories in {PANTHEON_HALL_LABELS[hall]}.</strong>
                      <p>As motif coverage grows, this hall will auto-populate.</p>
                    </div>
                  )}
                </article>
              ))}
            </section>
          )}
        </div>
      </section>
    </main>
  )
}
