export type VibeservatoryRewrite = { source: string; destination: string }

export const DEFAULT_VIBESERVATORY_PROXY_BASE_URL = '/api/vibeservatory'
export const LOCAL_VIBESERVATORY_BACKEND_URL = 'http://127.0.0.1:8010'
export const HOSTED_VIBESERVATORY_BACKEND_URL = 'https://api.vibeservatory.softmax-research.net'

const DEFAULT_AUTH_COOKIE_NAME =
  process.env.NEXT_PUBLIC_OBSERVATORY_AUTH_COOKIE_NAME?.trim() || 'observatory_auth_token'
const VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY = 'vibeservatory-auth-token'

export type RequestBody = string | FormData | undefined

export function trimToNull(value: string | null | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed : null
}

export function trimVibeservatoryApiUrl(value: string | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed.replace(/\/$/, '') : null
}

export function defaultVibeservatoryApiUrl(nodeEnv: string | undefined): string {
  return nodeEnv === 'production' ? HOSTED_VIBESERVATORY_BACKEND_URL : LOCAL_VIBESERVATORY_BACKEND_URL
}

export function vibeservatoryProxyRewrites({
  apiUrl,
  nodeEnv,
}: {
  apiUrl?: string
  nodeEnv?: string
}): VibeservatoryRewrite[] {
  const resolvedProxyUrl = trimVibeservatoryApiUrl(apiUrl) ?? defaultVibeservatoryApiUrl(nodeEnv)
  return [
    { source: DEFAULT_VIBESERVATORY_PROXY_BASE_URL, destination: resolvedProxyUrl },
    { source: `${DEFAULT_VIBESERVATORY_PROXY_BASE_URL}/:path*`, destination: `${resolvedProxyUrl}/:path*` },
  ]
}

function isUtf8ContinuationByte(byte: number | undefined): boolean {
  return byte != null && (byte & 0xc0) === 0x80
}

function isValidUtf8(bytes: number[]): boolean {
  for (let index = 0; index < bytes.length; ) {
    const byte = bytes[index]
    if (byte <= 0x7f) {
      index += 1
      continue
    }
    if (byte >= 0xc2 && byte <= 0xdf) {
      if (!isUtf8ContinuationByte(bytes[index + 1])) return false
      index += 2
      continue
    }
    if (byte === 0xe0) {
      const nextByte = bytes[index + 1]
      if (nextByte == null || nextByte < 0xa0 || nextByte > 0xbf || !isUtf8ContinuationByte(bytes[index + 2])) {
        return false
      }
      index += 3
      continue
    }
    if ((byte >= 0xe1 && byte <= 0xec) || (byte >= 0xee && byte <= 0xef)) {
      if (!isUtf8ContinuationByte(bytes[index + 1]) || !isUtf8ContinuationByte(bytes[index + 2])) return false
      index += 3
      continue
    }
    if (byte === 0xed) {
      const nextByte = bytes[index + 1]
      if (nextByte == null || nextByte < 0x80 || nextByte > 0x9f || !isUtf8ContinuationByte(bytes[index + 2])) {
        return false
      }
      index += 3
      continue
    }
    if (byte === 0xf0) {
      const nextByte = bytes[index + 1]
      if (
        nextByte == null ||
        nextByte < 0x90 ||
        nextByte > 0xbf ||
        !isUtf8ContinuationByte(bytes[index + 2]) ||
        !isUtf8ContinuationByte(bytes[index + 3])
      ) {
        return false
      }
      index += 4
      continue
    }
    if (byte >= 0xf1 && byte <= 0xf3) {
      if (
        !isUtf8ContinuationByte(bytes[index + 1]) ||
        !isUtf8ContinuationByte(bytes[index + 2]) ||
        !isUtf8ContinuationByte(bytes[index + 3])
      ) {
        return false
      }
      index += 4
      continue
    }
    if (byte === 0xf4) {
      const nextByte = bytes[index + 1]
      if (
        nextByte == null ||
        nextByte < 0x80 ||
        nextByte > 0x8f ||
        !isUtf8ContinuationByte(bytes[index + 2]) ||
        !isUtf8ContinuationByte(bytes[index + 3])
      ) {
        return false
      }
      index += 4
      continue
    }
    return false
  }
  return true
}

function decodeUrlFragmentToken(rawFragment: string): string | null {
  let decodedFragment = ''
  const encodedBytes: number[] = []

  const flushEncodedBytes = (): boolean => {
    if (encodedBytes.length === 0) return true
    if (!isValidUtf8(encodedBytes)) return false
    decodedFragment += new TextDecoder().decode(Uint8Array.from(encodedBytes))
    encodedBytes.length = 0
    return true
  }

  for (let index = 0; index < rawFragment.length; index += 1) {
    const char = rawFragment[index]
    if (char !== '%') {
      if (!flushEncodedBytes()) return null
      decodedFragment += char
      continue
    }

    const hexByte = rawFragment.slice(index + 1, index + 3)
    if (!/^[0-9A-Fa-f]{2}$/.test(hexByte)) return null
    encodedBytes.push(Number.parseInt(hexByte, 16))
    index += 2
  }

  return flushEncodedBytes() ? decodedFragment : null
}

function readAuthTokenFromUrlFragment(): string | null {
  if (typeof window === 'undefined') return null

  const currentUrl = new URL(window.location.href)
  const rawFragment = currentUrl.hash.startsWith('#') ? currentUrl.hash.slice(1) : currentUrl.hash
  if (!rawFragment) return null

  const token = trimToNull(decodeUrlFragmentToken(rawFragment))
  if (!token) return null
  window.sessionStorage.setItem(VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY, token)
  window.history.replaceState({}, '', `${currentUrl.pathname}${currentUrl.search}`)
  return token
}

function readAuthTokenFromCookies(authCookieName: string): string | null {
  if (typeof document === 'undefined') return null

  for (const part of document.cookie.split('; ')) {
    if (!part.startsWith(`${authCookieName}=`)) continue
    return trimToNull(part.slice(authCookieName.length + 1))
  }
  return null
}

export function readVibeservatoryClientAuthToken(authCookieName: string = DEFAULT_AUTH_COOKIE_NAME): string | null {
  const sessionToken =
    typeof window === 'undefined'
      ? null
      : trimToNull(window.sessionStorage.getItem(VIBESERVATORY_AUTH_TOKEN_SESSION_STORAGE_KEY))
  return readAuthTokenFromUrlFragment() ?? sessionToken ?? readAuthTokenFromCookies(authCookieName)
}

export function buildVibeservatoryRequestHeaders({
  extraHeaders,
  body,
  authCookieName,
}: {
  extraHeaders?: Record<string, string>
  body?: RequestBody
  authCookieName?: string
} = {}): Record<string, string> {
  const headers: Record<string, string> = body instanceof FormData ? {} : { 'Content-Type': 'application/json' }
  const token = readVibeservatoryClientAuthToken(authCookieName)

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

export function isLocalApiBaseUrl(apiBaseUrl: string): boolean {
  const normalizedApiBaseUrl = trimToNull(apiBaseUrl)
  if (!normalizedApiBaseUrl) return false

  const withoutScheme = normalizedApiBaseUrl.replace(/^[a-z][a-z0-9+.-]*:\/\//i, '')
  const authority = withoutScheme.split('/')[0]?.split('@').at(-1)
  if (!authority || authority.startsWith('[')) return false

  const hostname = authority.split(':')[0]
  return hostname === '127.0.0.1' || hostname === 'localhost'
}

export function isLocalBrowserHostname(hostname: string | null | undefined): boolean {
  return hostname === '127.0.0.1' || hostname === 'localhost'
}
