import { afterEach, describe, expect, it, vi } from 'vitest'

import { POST } from './route'

describe('chat route', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    delete process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL
  })

  it('forwards auth headers to the backend chat endpoint', async () => {
    process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL = 'https://profile.softmax-research.net'
    const fetchMock = vi.fn().mockResolvedValue(new Response('ok'))
    vi.stubGlobal('fetch', fetchMock)

    const request = new Request('http://localhost/api/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Auth-Token': 'session-token',
        Authorization: 'Bearer bearer-token',
      },
      body: JSON.stringify({
        messages: [{ role: 'user', content: 'hello' }],
      }),
    })

    const response = await POST(request)

    expect(fetchMock).toHaveBeenCalledWith(
      'https://profile.softmax-research.net/profile/v1/policies/versions/chat',
      expect.objectContaining({
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-Auth-Token': 'session-token',
          Authorization: 'Bearer bearer-token',
        },
        body: JSON.stringify({
          messages: [{ role: 'user', content: 'hello' }],
        }),
      })
    )
    expect(response.status).toBe(200)
    expect(await response.text()).toBe('ok')
  })
})
