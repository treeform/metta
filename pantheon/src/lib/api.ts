import {
  buildVibeservatoryRequestHeaders,
  DEFAULT_VIBESERVATORY_PROXY_BASE_URL,
  isLocalApiBaseUrl,
  isLocalBrowserHostname,
  LOCAL_VIBESERVATORY_BACKEND_URL,
} from '../../../vibeservatory/frontend_shared/vibeservatory'

const DEFAULT_BASE_URL = DEFAULT_VIBESERVATORY_PROXY_BASE_URL
const LOCAL_BACKEND_BASE_URL = LOCAL_VIBESERVATORY_BACKEND_URL

export const VIBESERVATORY_API_BASE_URL = DEFAULT_BASE_URL

function pantheonNetworkErrorMessage(browserHostname?: string | null): string {
  if (VIBESERVATORY_API_BASE_URL === DEFAULT_BASE_URL) {
    if (!isLocalBrowserHostname(browserHostname)) {
      return `Network/CORS error reaching ${VIBESERVATORY_API_BASE_URL}. Check the Vibeservatory frontend proxy and backend reachability.`
    }
    return (
      `Network/CORS error reaching ${VIBESERVATORY_API_BASE_URL}. ` +
      `Run the local backend on ${LOCAL_BACKEND_BASE_URL} or set ` +
      `NEXT_PUBLIC_PROFILE_API_BASE_URL=${LOCAL_BACKEND_BASE_URL} so the Pantheon proxy can reach it.`
    )
  }
  if (isLocalApiBaseUrl(VIBESERVATORY_API_BASE_URL)) {
    return (
      `Network/CORS error reaching ${VIBESERVATORY_API_BASE_URL}. ` +
      `Run the local backend on ${LOCAL_BACKEND_BASE_URL} or set ` +
      `NEXT_PUBLIC_PROFILE_API_BASE_URL=${LOCAL_BACKEND_BASE_URL}.`
    )
  }
  return (
    `Network/CORS error reaching ${VIBESERVATORY_API_BASE_URL}. ` +
    `Check VPN/network access and verify the Vibeservatory API is reachable from your environment.`
  )
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms)
  })
}

async function parseJsonOrThrow(response: Response): Promise<unknown> {
  const text = await response.text()
  let maybeJson: unknown = null
  if (text) {
    try {
      maybeJson = JSON.parse(text)
    } catch {
      maybeJson = null
    }
  }

  if (!response.ok) {
    const jsonObject =
      maybeJson && typeof maybeJson === 'object' && !Array.isArray(maybeJson)
        ? (maybeJson as Record<string, unknown>)
        : null
    if (response.status === 401) {
      throw new Error('401: Failed to authenticate. Refresh Observatory login and reopen Pantheon.')
    }
    if (response.status === 503) {
      throw new Error('503: Service temporarily unavailable - please try again.')
    }
    const detail = jsonObject?.detail ?? jsonObject?.message ?? response.statusText
    throw new Error(`${response.status}: ${String(detail)}`)
  }

  return maybeJson
}

async function pantheonRequest<T>(path: string): Promise<T> {
  const send = async (): Promise<Response> => {
    try {
      return await fetch(`${VIBESERVATORY_API_BASE_URL}${path}`, {
        method: 'GET',
        headers: buildVibeservatoryRequestHeaders(),
        cache: 'no-store',
      })
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      const isNetworkLikeError =
        error instanceof TypeError ||
        message.toLowerCase().includes('failed to fetch') ||
        message.toLowerCase().includes('networkerror')
      if (!isNetworkLikeError) throw error
      throw new Error(pantheonNetworkErrorMessage(typeof window === 'undefined' ? null : window.location.hostname))
    }
  }

  let response = await send()
  if (response.status === 503) {
    await sleep(350)
    response = await send()
  }
  return (await parseJsonOrThrow(response)) as T
}

export type PantheonStory = {
  story_id: string
  hall: 'fame' | 'same' | 'lame'
  title: string
  motif: string
  summary: string
  policy: string
  run_id?: string | null
  episode_id?: string | null
  replay_url?: string | null
  source?: string
  tags?: string[]
  trajectory?: {
    map_name?: string | null
    role?: string | null
    objective?: string | null
    outcome?: string | null
    duration_ticks?: number | null
  } | null
  beats?: Array<{
    label: string
    summary: string
    tick?: number | null
  }>
  evidence?: Array<{
    label: string
    detail: string
  }>
  learning_targets?: string[]
  created_at: string
}

export type PantheonStoriesResponse = {
  generated_at: string
  title?: string
  description?: string
  summary?: {
    story_count: number
    hall_counts: {
      fame: number
      same: number
      lame: number
    }
    policy_count: number
    replay_linked_count: number
    trajectory_story_count: number
    learning_target_count: number
  }
  source_root?: string | null
  stories: PantheonStory[]
}

export async function fetchPantheonStories(): Promise<PantheonStoriesResponse> {
  return await pantheonRequest<PantheonStoriesResponse>('/pantheon/v1/stories')
}
