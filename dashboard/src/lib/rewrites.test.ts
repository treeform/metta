import { describe, expect, it } from 'vitest'

import { profileRewrites } from './rewrites'

describe('profileRewrites', () => {
  it('always rewrites canonical profile paths to root app paths first', () => {
    expect(profileRewrites({ nodeEnv: 'production' }).slice(0, 4)).toEqual([
      { source: '/profile', destination: '/' },
      { source: '/profile/:path*', destination: '/:path*' },
      { source: '/api/vibeservatory', destination: 'https://api.vibeservatory.softmax-research.net' },
      { source: '/api/vibeservatory/:path*', destination: 'https://api.vibeservatory.softmax-research.net/:path*' },
    ])
  })

  it('defaults the profile API proxy to the hosted backend in production when explicit URLs are missing', () => {
    expect(profileRewrites({ nodeEnv: 'production' })).toEqual([
      { source: '/profile', destination: '/' },
      { source: '/profile/:path*', destination: '/:path*' },
      { source: '/api/vibeservatory', destination: 'https://api.vibeservatory.softmax-research.net' },
      { source: '/api/vibeservatory/:path*', destination: 'https://api.vibeservatory.softmax-research.net/:path*' },
      { source: '/bardo', destination: 'http://127.0.0.1:5175/bardo' },
      { source: '/bardo/:path*', destination: 'http://127.0.0.1:5175/bardo/:path*' },
      { source: '/pantheon', destination: 'http://127.0.0.1:5176/pantheon' },
      { source: '/pantheon/:path*', destination: 'http://127.0.0.1:5176/pantheon/:path*' },
      { source: '/diagnose', destination: 'http://127.0.0.1:5177/diagnose' },
      { source: '/diagnose/:path*', destination: 'http://127.0.0.1:5177/diagnose/:path*' },
    ])
  })

  it('adds proxy rewrites in production when explicit proxy URLs are provided', () => {
    expect(
      profileRewrites({
        nodeEnv: 'production',
        profileApiUrl: 'https://api.vibeservatory.softmax-research.net',
        bardoProxyUrl: 'http://127.0.0.1:5175/bardo',
        pantheonProxyUrl: 'http://127.0.0.1:5176/pantheon',
        diagnoseProxyUrl: 'http://127.0.0.1:5177/diagnose',
      })
    ).toEqual([
      { source: '/profile', destination: '/' },
      { source: '/profile/:path*', destination: '/:path*' },
      { source: '/api/vibeservatory', destination: 'https://api.vibeservatory.softmax-research.net' },
      { source: '/api/vibeservatory/:path*', destination: 'https://api.vibeservatory.softmax-research.net/:path*' },
      { source: '/bardo', destination: 'http://127.0.0.1:5175/bardo' },
      { source: '/bardo/:path*', destination: 'http://127.0.0.1:5175/bardo/:path*' },
      { source: '/pantheon', destination: 'http://127.0.0.1:5176/pantheon' },
      { source: '/pantheon/:path*', destination: 'http://127.0.0.1:5176/pantheon/:path*' },
      { source: '/diagnose', destination: 'http://127.0.0.1:5177/diagnose' },
      { source: '/diagnose/:path*', destination: 'http://127.0.0.1:5177/diagnose/:path*' },
    ])
  })

  it('defaults to localhost proxies outside production', () => {
    expect(profileRewrites({ nodeEnv: 'development' })).toEqual([
      { source: '/profile', destination: '/' },
      { source: '/profile/:path*', destination: '/:path*' },
      { source: '/api/vibeservatory', destination: 'http://127.0.0.1:8010' },
      { source: '/api/vibeservatory/:path*', destination: 'http://127.0.0.1:8010/:path*' },
      { source: '/bardo', destination: 'http://127.0.0.1:5175/bardo' },
      { source: '/bardo/:path*', destination: 'http://127.0.0.1:5175/bardo/:path*' },
      { source: '/pantheon', destination: 'http://127.0.0.1:5176/pantheon' },
      { source: '/pantheon/:path*', destination: 'http://127.0.0.1:5176/pantheon/:path*' },
      { source: '/diagnose', destination: 'http://127.0.0.1:5177/diagnose' },
      { source: '/diagnose/:path*', destination: 'http://127.0.0.1:5177/diagnose/:path*' },
    ])
  })
})
