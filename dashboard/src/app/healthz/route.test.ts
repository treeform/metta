import { describe, expect, it } from 'vitest'

import { GET } from './route'

describe('healthz route', () => {
  it('returns a cheap success response for pod probes', async () => {
    const response = GET()

    expect(response.status).toBe(200)
    await expect(response.json()).resolves.toEqual({ ok: true })
  })
})
