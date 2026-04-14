import { afterEach, describe, expect, it } from 'vitest'

import {
  isLocalApiBaseUrl,
  readVibeservatoryClientAuthToken,
} from '../../../vibeservatory/frontend_shared/vibeservatory'
import { prefixBardoPath } from './BardoLobby'

afterEach(() => {
  window.sessionStorage.clear()
  document.cookie = 'observatory_auth_token=; path=/; max-age=0'
  window.history.replaceState({}, '', '/')
})

describe('readVibeservatoryClientAuthToken', () => {
  it('prefers URL hash token over cookie token, stores it, and scrubs it from URL', () => {
    document.cookie = 'observatory_auth_token=cookie-token'
    window.history.replaceState({}, '', '/bardo?q=alpha#hash-token')

    expect(readVibeservatoryClientAuthToken()).toBe('hash-token')
    expect(window.sessionStorage.getItem('vibeservatory-auth-token')).toBe('hash-token')
    expect(new URL(window.location.href).hash).toBe('')
  })

  it('prefers sessionStorage token over cookie token when URL fragment is absent', () => {
    window.sessionStorage.setItem('vibeservatory-auth-token', 'session-token')
    document.cookie = 'observatory_auth_token=cookie-token'
    window.history.replaceState({}, '', '/bardo')

    expect(readVibeservatoryClientAuthToken()).toBe('session-token')
  })

  it('uses sessionStorage token when URL fragment and cookie are absent', () => {
    window.sessionStorage.setItem('vibeservatory-auth-token', 'session-token')

    expect(readVibeservatoryClientAuthToken()).toBe('session-token')
  })

  it('overrides stored session token when a fresh hash token appears', () => {
    window.sessionStorage.setItem('vibeservatory-auth-token', 'old-session-token')
    window.history.replaceState({}, '', '/bardo#fresh-token')

    expect(readVibeservatoryClientAuthToken()).toBe('fresh-token')
    expect(window.sessionStorage.getItem('vibeservatory-auth-token')).toBe('fresh-token')
  })

  it('falls back to the stored session token when the hash token is malformed', () => {
    window.sessionStorage.setItem('vibeservatory-auth-token', 'session-token')
    document.cookie = 'observatory_auth_token=cookie-token'
    window.history.replaceState({}, '', '/bardo#bad%zz')

    expect(readVibeservatoryClientAuthToken()).toBe('session-token')
    expect(new URL(window.location.href).hash).toBe('#bad%zz')
  })

  it('falls back to observatory auth cookie when no fragment or session token exists', () => {
    document.cookie = 'observatory_auth_token=cookie-token'

    expect(readVibeservatoryClientAuthToken()).toBe('cookie-token')
  })
})

describe('isLocalApiBaseUrl', () => {
  it('returns false instead of throwing on malformed URLs', () => {
    expect(isLocalApiBaseUrl('http://127.0.0.1:8010')).toBe(true)
    expect(isLocalApiBaseUrl('http://%zz')).toBe(false)
  })
})

describe('prefixBardoPath', () => {
  it('returns unchanged root path when base path is empty', () => {
    expect(prefixBardoPath('', '/assets/mettascope/objects/ship.png')).toBe('/assets/mettascope/objects/ship.png')
  })

  it('prefixes rooted paths with the configured base path', () => {
    expect(prefixBardoPath('/bardo', '/assets/mettascope/objects/ship.png')).toBe(
      '/bardo/assets/mettascope/objects/ship.png'
    )
  })

  it('normalizes trailing slashes and non-rooted input paths', () => {
    expect(prefixBardoPath('/bardo/', 'api/world-state')).toBe('/bardo/api/world-state')
  })
})
