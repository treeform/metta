import {
  trimVibeservatoryApiUrl,
  type VibeservatoryRewrite,
  vibeservatoryProxyRewrites,
} from '../../../vibeservatory/frontend_shared/vibeservatory'

export type ProfileRewrite = VibeservatoryRewrite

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
  appendProxyRewrites(rewrites, 'bardo', trimVibeservatoryApiUrl(bardoProxyUrl) ?? defaultBardoProxyUrl(nodeEnv))
  appendProxyRewrites(
    rewrites,
    'pantheon',
    trimVibeservatoryApiUrl(pantheonProxyUrl) ?? defaultPantheonProxyUrl(nodeEnv)
  )
  appendProxyRewrites(
    rewrites,
    'diagnose',
    trimVibeservatoryApiUrl(diagnoseProxyUrl) ?? defaultDiagnoseProxyUrl(nodeEnv)
  )

  return rewrites
}
