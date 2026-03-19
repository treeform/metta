import type {
  ProfileAnalysisResponse,
  ProfileResponse,
  ProfileRolePercentilesResponse,
  DiagnoseDoctorNote,
  DiagnoseManifest,
  DiagnoseRunsResponse,
  DiagnoseUploadResponse,
  PantheonStoriesResponse,
} from './api.types'

export * from './api.types'

const DEFAULT_BASE_URL = '/api/vibeservatory'
const LOCAL_BACKEND_BASE_URL = 'http://127.0.0.1:8010'
const AUTH_COOKIE_NAME = process.env.NEXT_PUBLIC_OBSERVATORY_AUTH_COOKIE_NAME?.trim() || 'observatory_auth_token'
const VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY = 'vibeservatory-auth-token'
const POLICY_VERSIONS_BASE_PATH = '/profile/v1/policies/versions'
const DIAGNOSE_RUNS_BASE_PATH = '/diagnose/v1/runs'
const PANTHEON_STORIES_PATH = '/pantheon/v1/stories'
const PROFILE_DATA_INCLUDE_FLAGS = ['diagnose_runs'] as const

export const PROFILE_API_BASE_URL = process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL?.replace(/\/$/, '') ?? DEFAULT_BASE_URL

type RequestMethod = 'GET' | 'POST'
type RequestBody = string | FormData | undefined
type RequestOptions = {
  method?: RequestMethod
  body?: RequestBody
  headers?: Record<string, string>
}
type ProfileDefaultPolicyVersionResponse = {
  policy_version_id: string
}

function trimToNull(value: string | null | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed : null
}

function readFragmentToken(): string | null {
  if (typeof window === 'undefined') return null

  const url = new URL(window.location.href)
  const fragment = url.hash.startsWith('#') ? url.hash.slice(1) : url.hash
  if (!fragment) return null

  try {
    const token = trimToNull(decodeURIComponent(fragment))
    if (!token) return null
    window.sessionStorage.setItem(VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY, token)
    window.history.replaceState({}, '', `${url.pathname}${url.search}`)
    return token
  } catch {
    return null
  }
}

function readCookieToken(): string | null {
  if (typeof document === 'undefined') return null

  for (const part of document.cookie.split('; ')) {
    if (!part.startsWith(`${AUTH_COOKIE_NAME}=`)) continue
    return trimToNull(part.slice(AUTH_COOKIE_NAME.length + 1))
  }
  return null
}

export function readClientAuthToken(): string | null {
  const sessionToken =
    typeof window === 'undefined'
      ? null
      : trimToNull(window.sessionStorage.getItem(VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY))
  return readFragmentToken() ?? sessionToken ?? readCookieToken()
}

function requestHeaders(extraHeaders?: Record<string, string>, body?: RequestBody): Record<string, string> {
  const headers: Record<string, string> = body instanceof FormData ? {} : { 'Content-Type': 'application/json' }
  const token = readClientAuthToken()

  if (token) {
    headers['X-Auth-Token'] = token
  }
  if (!extraHeaders) {
    return headers
  }
  for (const [key, value] of Object.entries(extraHeaders)) {
    if (!value) continue
    headers[key] = value
  }
  return headers
}

function isLocalApiBaseUrl(apiBaseUrl: string): boolean {
  try {
    const parsed = new URL(apiBaseUrl)
    return parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost'
  } catch {
    return apiBaseUrl.includes('127.0.0.1') || apiBaseUrl.includes('localhost')
  }
}

function isNetworkLikeError(error: unknown): boolean {
  if (error instanceof TypeError) return true
  const message = error instanceof Error ? error.message : String(error)
  const lowered = message.toLowerCase()
  return lowered.includes('failed to fetch') || lowered.includes('networkerror')
}

function networkErrorMessage(): string {
  if (PROFILE_API_BASE_URL.startsWith('/')) {
    return (
      `Network error reaching ${PROFILE_API_BASE_URL}. ` +
      `Run the local backend on ${LOCAL_BACKEND_BASE_URL} or set ` +
      `NEXT_PUBLIC_PROFILE_API_BASE_URL=${LOCAL_BACKEND_BASE_URL}.`
    )
  }
  if (isLocalApiBaseUrl(PROFILE_API_BASE_URL)) {
    return (
      `Network/CORS error reaching ${PROFILE_API_BASE_URL}. ` +
      `Run the local backend on ${LOCAL_BACKEND_BASE_URL} and set ` +
      `NEXT_PUBLIC_PROFILE_API_BASE_URL=${LOCAL_BACKEND_BASE_URL}.`
    )
  }
  return (
    `Network/CORS error reaching ${PROFILE_API_BASE_URL}. ` +
    `Check VPN/network access and verify the profile API is reachable from your environment.`
  )
}

async function sleep(ms: number): Promise<void> {
  return await new Promise((resolve) => {
    setTimeout(resolve, ms)
  })
}

async function parseJsonOrThrow(response: Response): Promise<unknown> {
  const text = await response.text()
  let maybeJson: unknown = null
  let parseError: unknown = null
  if (text) {
    try {
      maybeJson = JSON.parse(text) as unknown
    } catch (error) {
      parseError = error
    }
  }

  if (response.ok) {
    if (parseError) {
      throw parseError
    }
    return maybeJson
  }

  const jsonObject =
    maybeJson && typeof maybeJson === 'object' && !Array.isArray(maybeJson)
      ? (maybeJson as Record<string, unknown>)
      : null
  if (response.status === 401) {
    throw new Error('401: Failed to authenticate. Refresh Observatory login and reopen Profile.')
  }
  if (response.status === 503) {
    throw new Error('503: Service temporarily unavailable - please try again.')
  }
  throw new Error(`${response.status}: ${String(jsonObject?.detail ?? jsonObject?.message ?? response.statusText)}`)
}

async function profileRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const send = async (): Promise<Response> => {
    try {
      return await fetch(`${PROFILE_API_BASE_URL}${path}`, {
        method,
        headers: requestHeaders(options.headers, options.body),
        body: options.body,
        cache: 'no-store',
      })
    } catch (error) {
      if (!isNetworkLikeError(error)) throw error
      throw new Error(networkErrorMessage())
    }
  }

  let response = await send()
  if (response.status === 503 && method === 'GET') {
    await sleep(350)
    response = await send()
  }
  return (await parseJsonOrThrow(response)) as T
}

function policyVersionPath(policyVersionId: string, suffix: string): string {
  return `${POLICY_VERSIONS_BASE_PATH}/${encodeURIComponent(policyVersionId)}${suffix}`
}

function diagnoseRunPath(runId: string, suffix: string): string {
  return `${DIAGNOSE_RUNS_BASE_PATH}/${encodeURIComponent(runId)}${suffix}`
}

function appendInclude(path: string, includeFlags: readonly string[]): string {
  if (includeFlags.length === 0) return path
  const params = new URLSearchParams()
  params.set('include', includeFlags.join(','))
  return `${path}?${params.toString()}`
}

export async function fetchProfileData(policyVersionId: string): Promise<ProfileResponse> {
  return await profileRequest<ProfileResponse>(
    appendInclude(policyVersionPath(policyVersionId, '/data'), PROFILE_DATA_INCLUDE_FLAGS)
  )
}

export async function fetchProfileDefaultData(): Promise<ProfileResponse> {
  try {
    return await profileRequest<ProfileResponse>(
      appendInclude(`${POLICY_VERSIONS_BASE_PATH}/default/data`, PROFILE_DATA_INCLUDE_FLAGS)
    )
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    if (!message.startsWith('422: Invalid policy version id format') && !message.startsWith('404:')) {
      throw error
    }
  }

  const defaultVersion = await profileRequest<ProfileDefaultPolicyVersionResponse>(
    `${POLICY_VERSIONS_BASE_PATH}/default`
  )
  const policyVersionId = defaultVersion.policy_version_id.trim()
  if (!policyVersionId) {
    throw new Error('500: Default policy endpoint returned empty policy_version_id')
  }
  return await fetchProfileData(policyVersionId)
}

export async function fetchProfileAnalysis(
  policyVersionId: string,
  anthropicApiKey?: string | null
): Promise<ProfileAnalysisResponse> {
  const key = anthropicApiKey?.trim()
  return await profileRequest<ProfileAnalysisResponse>(policyVersionPath(policyVersionId, '/analysis'), {
    method: 'POST',
    body: '{}',
    headers: key ? { 'X-Anthropic-Api-Key': key } : undefined,
  })
}

export async function fetchProfileRolePercentiles(policyVersionId: string): Promise<ProfileRolePercentilesResponse> {
  return await profileRequest<ProfileRolePercentilesResponse>(policyVersionPath(policyVersionId, '/role-percentiles'))
}

export async function fetchDiagnoseRuns(): Promise<DiagnoseRunsResponse> {
  return await profileRequest<DiagnoseRunsResponse>(DIAGNOSE_RUNS_BASE_PATH)
}

export async function fetchDiagnoseManifest(runId: string): Promise<DiagnoseManifest> {
  return await profileRequest<DiagnoseManifest>(diagnoseRunPath(runId, '/manifest'))
}

export async function fetchDiagnoseDoctorNote(runId: string): Promise<DiagnoseDoctorNote> {
  return await profileRequest<DiagnoseDoctorNote>(diagnoseRunPath(runId, '/doctor-note'))
}

export async function uploadDiagnoseBundle(bundle: File): Promise<DiagnoseUploadResponse> {
  const formData = new FormData()
  formData.append('bundle', bundle)
  return await profileRequest<DiagnoseUploadResponse>(`${DIAGNOSE_RUNS_BASE_PATH}/upload`, {
    method: 'POST',
    body: formData,
  })
}

export async function fetchPantheonStories(): Promise<PantheonStoriesResponse> {
  return await profileRequest<PantheonStoriesResponse>(PANTHEON_STORIES_PATH)
}

export function diagnoseArtifactUrl(runId: string, artifact: string): string {
  return `${PROFILE_API_BASE_URL}${diagnoseRunPath(runId, `/artifacts/${encodeURIComponent(artifact)}`)}`
}
