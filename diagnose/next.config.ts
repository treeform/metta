import type { NextConfig } from 'next'

const basePath = process.env.DIAGNOSE_BASE_PATH?.trim()
const LOCAL_PROFILE_API_PROXY_URL = 'http://127.0.0.1:8010'
const HOSTED_PROFILE_API_PROXY_URL = 'https://api.vibeservatory.softmax-research.net'

function trimToNull(value: string | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed.replace(/\/$/, '') : null
}

const nextConfig: NextConfig = {
  output: 'standalone',
  ...(basePath ? { basePath } : {}),
  async rewrites() {
    const resolvedProxyUrl =
      trimToNull(process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL) ??
      (process.env.NODE_ENV === 'production' ? HOSTED_PROFILE_API_PROXY_URL : LOCAL_PROFILE_API_PROXY_URL)
    return [
      { source: '/api/vibeservatory', destination: resolvedProxyUrl },
      { source: '/api/vibeservatory/:path*', destination: `${resolvedProxyUrl}/:path*` },
    ]
  },
}

export default nextConfig
