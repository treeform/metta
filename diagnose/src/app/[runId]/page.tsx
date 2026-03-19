import Link from 'next/link'
import { notFound } from 'next/navigation'

import {
  diagnoseArtifactUrl,
  fetchDiagnoseDoctorNote,
  fetchDiagnoseManifest,
  type DiagnoseAxis,
  type DiagnoseAxisScore,
  type DiagnosePrescription,
  type DiagnoseProbeDefinition,
  type DiagnoseProbeEvaluation,
  type DiagnoseSymptom,
} from '../../lib/api'

const AXIS_ORDER: DiagnoseAxis[] = ['stability', 'efficiency', 'control', 'social_coordination']

const AXIS_LABEL: Record<DiagnoseAxis, string> = {
  stability: 'Stability',
  efficiency: 'Efficiency',
  control: 'Control',
  social_coordination: 'Social Coordination',
}

function formatScorePct(value: number, digits = 0): string {
  return `${value.toFixed(digits)}%`
}

function formatRatioPct(value: number, digits = 0): string {
  return `${(value * 100).toFixed(digits)}%`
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

function asArray<T>(value: T[] | null | undefined): T[] {
  return Array.isArray(value) ? value : []
}

function byAxis<T extends { axis: DiagnoseAxis }>(items: T[]): Record<DiagnoseAxis, T[]> {
  const grouped: Record<DiagnoseAxis, T[]> = {
    stability: [],
    efficiency: [],
    control: [],
    social_coordination: [],
  }
  for (const item of items) {
    if (!(item.axis in grouped)) continue
    grouped[item.axis].push(item)
  }
  return grouped
}

function statusTone(value: string | undefined): string {
  if (!value) return 'is-neutral'
  return value === 'complete' ? 'is-good' : 'is-warn'
}

export default async function DiagnoseRunPage({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params

  const [manifest, doctorNote] = await Promise.all([
    fetchDiagnoseManifest(runId).catch(() => null),
    fetchDiagnoseDoctorNote(runId).catch(() => null),
  ])
  if (doctorNote === null) {
    notFound()
  }

  const axes = asArray(doctorNote.axes)
  const symptoms = asArray(doctorNote.symptoms)
  const prescriptions = asArray(doctorNote.prescriptions)
  const probes = asArray(doctorNote.stage1_probe_catalog)
  const probeEvals = asArray(doctorNote.stage1_probe_evaluations)
  const notes = asArray(doctorNote.notes)

  const axisScores = Object.fromEntries(axes.map((axis) => [axis.axis, axis])) as Partial<
    Record<DiagnoseAxis, DiagnoseAxisScore>
  >
  const probesByAxis = byAxis(probes)
  const evalByProbeId = new Map<string, DiagnoseProbeEvaluation>(
    probeEvals.map((evaluation) => [evaluation.probe_id, evaluation])
  )
  const artifactFiles = asArray(manifest?.artifact_files)
  const artifactList = [
    'manifest.json',
    'doctor_note.json',
    ...artifactFiles.filter((artifact) => artifact !== 'manifest.json' && artifact !== 'doctor_note.json'),
  ]

  return (
    <main className="diagnose-page">
      <section className="diagnose-hero">
        <div className="diagnose-hero-copy">
          <p className="diagnose-kicker">Doctor Note Review</p>
          <h1>{manifest?.policy ?? 'Diagnose Run'}</h1>
          <p className="diagnose-description">
            Structured diagnose output for{' '}
            {manifest ? `${manifest.pack_id}:${manifest.pack_version}` : 'the selected pack'}, including axis scores,
            probe outcomes, symptoms, and concrete prescriptions.
          </p>
          <div className="diagnose-pill-row">
            <span className={`diagnose-pill ${statusTone(doctorNote.status)}`}>
              {humanizeStatus(doctorNote.status)}
            </span>
            <span className="diagnose-pill is-neutral">stage {humanizeStatus(doctorNote.stage_status)}</span>
            {doctorNote.dominant_issue ? (
              <span className="diagnose-pill is-neutral">dominant {humanizeStatus(doctorNote.dominant_issue)}</span>
            ) : null}
          </div>
        </div>
        <div className="diagnose-hero-metrics">
          <article className="diagnose-metric-card">
            <span>Run ID</span>
            <strong>
              <code>{runId}</code>
            </strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Artifacts</span>
            <strong>{artifactList.length}</strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Notes</span>
            <strong>{notes.length}</strong>
          </article>
          <article className="diagnose-metric-card">
            <span>Created</span>
            <strong>{formatDateLabel(manifest?.created_at)}</strong>
          </article>
        </div>
      </section>

      <section className="diagnose-section">
        <div className="diagnose-toolbar">
          <div className="diagnose-action-row">
            <Link href="/" className="diagnose-link-button">
              All Runs
            </Link>
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/profile" className="diagnose-link-button">
              Dashboard
            </a>
          </div>
          {manifest?.command ? <code className="diagnose-command-block">{manifest.command}</code> : null}
        </div>
      </section>

      <section className="diagnose-section">
        <div className="diagnose-section-head">
          <div>
            <h2>Artifacts</h2>
            <p>Direct links to the imported bundle contents for this run.</p>
          </div>
        </div>
        <div className="diagnose-artifact-row">
          {artifactList.map((artifact) => (
            <a
              key={artifact}
              href={diagnoseArtifactUrl(runId, artifact)}
              target="_blank"
              rel="noopener noreferrer"
              className="diagnose-link-button"
            >
              {artifact}
            </a>
          ))}
        </div>
      </section>

      <section className="diagnose-section">
        <div className="diagnose-section-head">
          <div>
            <h2>Stage 1 Axes</h2>
            <p>Normalized scores, derived metrics, and probe validation across the four diagnose axes.</p>
          </div>
        </div>

        <div className="diagnose-axis-grid">
          {AXIS_ORDER.map((axis) => {
            const score = axisScores[axis]
            return (
              <article key={axis} className="diagnose-axis-card">
                <div className="diagnose-axis-top">
                  <div>
                    <p className="diagnose-axis-kicker">Axis Score</p>
                    <h3>{AXIS_LABEL[axis]}</h3>
                  </div>
                  <span className={`diagnose-pill ${score?.confirmed ? 'is-good' : 'is-neutral'}`}>
                    {score?.confirmed ? 'Mastered' : 'Training'}
                  </span>
                </div>

                {score ? (
                  <div className="diagnose-score-card">
                    <div className="diagnose-score-track">
                      <div className="diagnose-score-fill" style={{ width: `${score.normalized_score}%` }} />
                    </div>
                    <strong>{formatScorePct(score.normalized_score, 0)}</strong>
                  </div>
                ) : (
                  <div className="diagnose-inline-note">No axis score available.</div>
                )}

                {score ? (
                  <div className="diagnose-run-meta">
                    <div>
                      <span>Move Success</span>
                      <strong>{formatRatioPct(score.derived_metrics.mean_move_success, 0)}</strong>
                    </div>
                    <div>
                      <span>Timeout Rate</span>
                      <strong>{formatRatioPct(score.derived_metrics.timeout_rate, 1)}</strong>
                    </div>
                    <div>
                      <span>Reward Variance</span>
                      <strong>{score.derived_metrics.reward_variance.toFixed(2)}</strong>
                    </div>
                    <div>
                      <span>Stuck Steps</span>
                      <strong>{score.derived_metrics.mean_stuck_steps.toFixed(0)}</strong>
                    </div>
                  </div>
                ) : null}

                <div className="diagnose-subsection">
                  <div className="diagnose-subsection-head">
                    <strong>Probes</strong>
                    <span>{probesByAxis[axis].length}</span>
                  </div>

                  {probesByAxis[axis].length === 0 ? (
                    <div className="diagnose-inline-note">No probes recorded for this axis.</div>
                  ) : (
                    <div className="diagnose-probe-list">
                      {probesByAxis[axis].map((probe: DiagnoseProbeDefinition) => {
                        const evaluation = evalByProbeId.get(probe.probe_id)
                        return (
                          <div key={probe.probe_id} className="diagnose-probe-card">
                            <div className="diagnose-probe-head">
                              <strong>{probe.probe_id}</strong>
                              <span className={`diagnose-pill ${evaluation?.passed ? 'is-good' : 'is-warn'}`}>
                                {evaluation?.passed ? 'passed' : 'failed'}
                              </span>
                            </div>
                            <p>{probe.question}</p>
                            <div className="diagnose-inline-note">
                              {probe.validation_metric} · {probe.pass_fail_threshold}
                            </div>
                            {evaluation?.summary ? (
                              <p className="diagnose-probe-summary">{evaluation.summary}</p>
                            ) : null}
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      </section>

      <section className="diagnose-split-grid">
        <article className="diagnose-section">
          <div className="diagnose-section-head">
            <div>
              <h2>Symptoms ({symptoms.length})</h2>
              <p>Problems surfaced by the doctor note that need explicit remediation.</p>
            </div>
          </div>

          {symptoms.length === 0 ? (
            <div className="diagnose-empty-panel">
              <strong>No symptoms recorded.</strong>
              <p>The doctor note did not surface any symptom bundles for this run.</p>
            </div>
          ) : (
            <div className="diagnose-list-grid">
              {symptoms.map((symptom: DiagnoseSymptom) => (
                <div key={symptom.symptom_id} className="diagnose-list-card">
                  <div className="diagnose-probe-head">
                    <strong>{symptom.symptom_id}</strong>
                    <span className="diagnose-pill is-neutral">{AXIS_LABEL[symptom.axis]}</span>
                  </div>
                  <p>{symptom.likely_cause}</p>
                  <div className="diagnose-inline-note">
                    severity={formatRatioPct(symptom.severity, 0)} · confidence={formatRatioPct(symptom.confidence, 0)}
                  </div>
                  <p className="diagnose-probe-summary">Action: {symptom.action}</p>
                </div>
              ))}
            </div>
          )}
        </article>

        <article className="diagnose-section">
          <div className="diagnose-section-head">
            <div>
              <h2>Prescriptions ({prescriptions.length})</h2>
              <p>Actionable follow-ups tied to the observed symptoms and validation metrics.</p>
            </div>
          </div>

          {prescriptions.length === 0 ? (
            <div className="diagnose-empty-panel">
              <strong>No prescriptions recorded.</strong>
              <p>This run has not produced any owner-scoped follow-up actions yet.</p>
            </div>
          ) : (
            <div className="diagnose-list-grid">
              {prescriptions.map((rx: DiagnosePrescription, idx: number) => (
                <div key={`${rx.symptom_id}-${idx}`} className="diagnose-list-card">
                  <div className="diagnose-probe-head">
                    <strong>{rx.symptom_id}</strong>
                    <span className="diagnose-pill is-neutral">{rx.owner}</span>
                  </div>
                  <p>{rx.action}</p>
                  <div className="diagnose-inline-note">
                    {rx.validation_metric} · {rx.pass_fail_threshold}
                  </div>
                </div>
              ))}
            </div>
          )}
        </article>
      </section>

      {notes.length > 0 ? (
        <section className="diagnose-section">
          <div className="diagnose-section-head">
            <div>
              <h2>Notes</h2>
              <p>Freeform observations that contextualize the doctor note output.</p>
            </div>
          </div>
          <ul className="diagnose-notes-list">
            {notes.map((note, idx) => (
              <li key={`${idx}-${note}`}>{note}</li>
            ))}
          </ul>
        </section>
      ) : null}
    </main>
  )
}

export async function generateMetadata({ params }: { params: Promise<{ runId: string }> }) {
  const { runId } = await params
  return {
    title: `Diagnose: ${runId} | Vibeservatory`,
  }
}
