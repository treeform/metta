'use client'

import Link from 'next/link'
import { useCallback, useEffect, useMemo, useState } from 'react'

import { fetchDiagnoseRuns, type DiagnoseRunSummary, type DiagnoseUploadResponse } from '../lib/api'
import { DiagnoseUploadPanel } from './DiagnoseUploadPanel'

function toErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function formatDateLabel(value: string | undefined): string {
  if (!value) return 'Awaiting run'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return value
  return parsed.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function humanizeStatus(value: string | undefined): string {
  if (!value) return 'Unknown'
  return value.replace(/_/g, ' ')
}

function runTitle(run: DiagnoseRunSummary): string {
  if (!run.manifest) return 'Diagnose run'
  return `${run.manifest.policy} (${run.manifest.pack_id}:${run.manifest.pack_version})`
}

function runSubtitle(run: DiagnoseRunSummary): string {
  if (!run.manifest) return 'manifest.json missing'
  return `Created ${formatDateLabel(run.manifest.created_at)}`
}

function statusTone(value: string | undefined): string {
  if (!value) return 'is-neutral'
  return value === 'complete' ? 'is-good' : 'is-warn'
}

function interpretationTone(stable: boolean | undefined): string {
  if (stable === true) return 'is-good'
  if (stable === false) return 'is-warn'
  return 'is-neutral'
}

function mergeUploadedRun(runs: DiagnoseRunSummary[], uploaded: DiagnoseUploadResponse): DiagnoseRunSummary[] {
  const nextRun: DiagnoseRunSummary = { run_id: uploaded.run_id, manifest: uploaded.manifest }
  return [nextRun, ...runs.filter((run) => run.run_id !== uploaded.run_id)]
}

function mergeServerRunsWithLocalRuns(
  serverRuns: DiagnoseRunSummary[],
  localRuns: DiagnoseRunSummary[]
): DiagnoseRunSummary[] {
  const serverRunIds = new Set(serverRuns.map((run) => run.run_id))
  const localOnlyRuns = localRuns.filter((run) => !serverRunIds.has(run.run_id))
  return [...serverRuns, ...localOnlyRuns]
}

function summarizeRuns(runs: DiagnoseRunSummary[]) {
  const completeCount = runs.filter((run) => run.manifest?.run_status === 'complete').length
  const stableCount = runs.filter((run) => run.manifest?.interpretation_stability?.stable === true).length
  const uploadedCount = runs.filter((run) => run.manifest === null).length
  const latestCreatedAt = runs
    .map((run) => run.manifest?.created_at ?? '')
    .filter((value) => value)
    .sort()
    .at(-1)

  return {
    total: runs.length,
    completeCount,
    incompleteCount: Math.max(0, runs.length - completeCount),
    stableCount,
    uploadedCount,
    latestCreatedAt: latestCreatedAt ?? null,
  }
}

export function DiagnoseIndexClient() {
  const [runs, setRuns] = useState<DiagnoseRunSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadRuns = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await fetchDiagnoseRuns()
      setRuns((current) => mergeServerRunsWithLocalRuns(response.runs, current))
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadRuns()
  }, [loadRuns])

  const onUploaded = useCallback((uploaded: DiagnoseUploadResponse) => {
    setError(null)
    setRuns((current) => mergeUploadedRun(current, uploaded))
  }, [])

  const summary = useMemo(() => summarizeRuns(runs), [runs])
  const heroBadges = [
    `${summary.total} runs tracked`,
    `${summary.completeCount} completed`,
    summary.latestCreatedAt ? `latest ${formatDateLabel(summary.latestCreatedAt)}` : 'read-only replica view',
  ]

  return (
    <main className="diagnose-page">
      <section className="diagnose-hero">
        <div className="diagnose-hero-copy">
          <p className="diagnose-kicker">Run Triage Surface</p>
          <h1>Cogames Diagnose</h1>
          <p className="diagnose-description">
            Review local doctor-note bundles, track pack health, and import fresh run artifacts without leaving the
            surface.
          </p>
          <div className="diagnose-hero-chip-row">
            {heroBadges.map((badge) => (
              <span key={badge} className="diagnose-hero-chip">
                {badge}
              </span>
            ))}
          </div>
        </div>

        <div className="diagnose-hero-metrics">
          <article className="diagnose-metric-card">
            <span>Cataloged Runs</span>
            <strong>{summary.total}</strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Completed</span>
            <strong>{summary.completeCount}</strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Interpretation Stable</span>
            <strong>{summary.stableCount}</strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Latest Run</span>
            <strong>{formatDateLabel(summary.latestCreatedAt ?? undefined)}</strong>
          </article>
        </div>
      </section>

      <section className="diagnose-section">
        <div className="diagnose-section-head">
          <div>
            <h2>Run Catalog</h2>
            <p>
              Local runs from <code>outputs/cogames-diagnose</code>
            </p>
          </div>
        </div>

        {loading ? (
          <div className="diagnose-empty-panel">
            <strong>Loading diagnose runs...</strong>
            <p>Refreshing the local catalog and manifest summaries.</p>
          </div>
        ) : error ? (
          <div className="diagnose-empty-panel diagnose-empty-panel-error">
            <strong>Error</strong>
            <p>{error}</p>
          </div>
        ) : runs.length === 0 ? (
          <div className="diagnose-empty-panel">
            <strong>No local runs found.</strong>
            <p>Import or generate a diagnose bundle to populate this control room.</p>
          </div>
        ) : (
          <div className="diagnose-run-grid">
            {runs.map((run) => (
              <article key={run.run_id} className="diagnose-run-card">
                <div className="diagnose-run-card-head">
                  <div>
                    <h3>{runTitle(run)}</h3>
                    <p className="diagnose-run-subtitle">{runSubtitle(run)}</p>
                  </div>
                  <Link href={`/${encodeURIComponent(run.run_id)}`} className="diagnose-link-button">
                    Open Run
                  </Link>
                </div>

                <div className="diagnose-pill-row">
                  <span className={`diagnose-pill ${statusTone(run.manifest?.run_status)}`}>
                    {humanizeStatus(run.manifest?.run_status)}
                  </span>
                  <span className="diagnose-pill is-neutral">stage {humanizeStatus(run.manifest?.stage_status)}</span>
                  <span
                    className={`diagnose-pill ${interpretationTone(run.manifest?.interpretation_stability?.stable)}`}
                  >
                    {run.manifest?.interpretation_stability?.stable === true
                      ? 'stable interpretation'
                      : run.manifest?.interpretation_stability?.stable === false
                        ? 'needs stabilization'
                        : 'awaiting interpretation'}
                  </span>
                </div>

                <div className="diagnose-run-meta">
                  <div>
                    <span>Run ID</span>
                    <strong>
                      <code>{run.run_id}</code>
                    </strong>
                  </div>
                  <div>
                    <span>Artifacts</span>
                    <strong>{run.manifest?.artifact_files?.length ?? 0}</strong>
                  </div>
                  <div>
                    <span>Pack</span>
                    <strong>
                      {run.manifest ? `${run.manifest.pack_id}:${run.manifest.pack_version}` : 'Missing manifest'}
                    </strong>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <DiagnoseUploadPanel onUploaded={onUploaded} />
    </main>
  )
}
