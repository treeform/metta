export type ProfileRewrite = { source: string; destination: string }

const LOCAL_PROFILE_API_PROXY_URL = 'http://127.0.0.1:8010'
const HOSTED_PROFILE_API_PROXY_URL = 'https://api.vibeservatory.softmax-research.net'

function trimToNull(value: string | undefined): string | null {
  const trimmed = value?.trim()
  return trimmed ? trimmed.replace(/\/$/, '') : null
}

function defaultBardoProxyUrl(nodeEnv: string | undefined): string | null {
  void nodeEnv
  return 'http://127.0.0.1:5175/bardo'
}

function defaultPantheonProxyUrl(nodeEnv: string | undefined): string | null {
  void nodeEnv
  return 'http://127.0.0.1:5176/pantheon'
}

function defaultDiagnoseProxyUrl(nodeEnv: string | undefined): string | null {
  void nodeEnv
  return 'http://127.0.0.1:5177/diagnose'
}

function defaultProfileApiProxyUrl(nodeEnv: string | undefined): string {
  return nodeEnv === 'production' ? HOSTED_PROFILE_API_PROXY_URL : LOCAL_PROFILE_API_PROXY_URL
}

function appendProxyRewrites(rewrites: ProfileRewrite[], pathPrefix: string, resolvedProxyUrl: string | null): void {
  if (!resolvedProxyUrl) return
  rewrites.push(
    {
      source: `/${pathPrefix}`,
      destination: resolvedProxyUrl,
    },
    {
      source: `/${pathPrefix}/:path*`,
      destination: `${resolvedProxyUrl}/:path*`,
    }
  )
}

export function profileRewrites({
  profileApiUrl,
  bardoProxyUrl,
  pantheonProxyUrl,
  diagnoseProxyUrl,
  nodeEnv,
}: {
  profileApiUrl?: string
  bardoProxyUrl?: string
  pantheonProxyUrl?: string
  diagnoseProxyUrl?: string
  nodeEnv?: string
}): ProfileRewrite[] {
  const rewrites: ProfileRewrite[] = [
    {
      source: '/profile',
      destination: '/',
    },
    {
      source: '/profile/:path*',
      destination: '/:path*',
    },
  ]

  appendProxyRewrites(rewrites, 'api/vibeservatory', trimToNull(profileApiUrl) ?? defaultProfileApiProxyUrl(nodeEnv))
  appendProxyRewrites(rewrites, 'bardo', trimToNull(bardoProxyUrl) ?? defaultBardoProxyUrl(nodeEnv))
  appendProxyRewrites(rewrites, 'pantheon', trimToNull(pantheonProxyUrl) ?? defaultPantheonProxyUrl(nodeEnv))
  appendProxyRewrites(rewrites, 'diagnose', trimToNull(diagnoseProxyUrl) ?? defaultDiagnoseProxyUrl(nodeEnv))

  return rewrites
}
