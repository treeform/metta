import {
  trimVibeservatoryApiUrl,
  type VibeservatoryRewrite,
  vibeservatoryProxyRewrites,
} from '../../../vibeservatory/frontend_shared/vibeservatory'

export type ProfileRewrite = VibeservatoryRewrite

const DEFAULT_BARDO_PROXY_URL = 'http://127.0.0.1:5175/bardo'
const DEFAULT_PANTHEON_PROXY_URL = 'http://127.0.0.1:5176/pantheon'
const DEFAULT_DIAGNOSE_PROXY_URL = 'http://127.0.0.1:5177/diagnose'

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

  rewrites.push(...vibeservatoryProxyRewrites({ apiUrl: profileApiUrl, nodeEnv }))
  appendProxyRewrites(rewrites, 'bardo', trimVibeservatoryApiUrl(bardoProxyUrl) ?? DEFAULT_BARDO_PROXY_URL)
  appendProxyRewrites(
    rewrites,
    'pantheon',
    trimVibeservatoryApiUrl(pantheonProxyUrl) ?? DEFAULT_PANTHEON_PROXY_URL
  )
  appendProxyRewrites(
    rewrites,
    'diagnose',
    trimVibeservatoryApiUrl(diagnoseProxyUrl) ?? DEFAULT_DIAGNOSE_PROXY_URL
  )

  return rewrites
}
