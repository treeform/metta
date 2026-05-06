export const runtime = 'nodejs'
export const maxDuration = 120

const DEFAULT_PROXY_BASE_PATH = '/api/vibeservatory'

export async function POST(req: Request) {
  const body = (await req.json()) as {
    messages: { role: 'user' | 'assistant'; content: string }[]
  }
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const authToken = req.headers.get('X-Auth-Token')?.trim()
  const authorization = req.headers.get('Authorization')?.trim()

  if (authToken) {
    headers['X-Auth-Token'] = authToken
  }
  if (authorization) {
    headers.Authorization = authorization
  }

  const backendBaseUrl = new URL(DEFAULT_PROXY_BASE_PATH, req.url).toString().replace(/\/$/, '')
  const response = await fetch(`${backendBaseUrl}/profile/v1/policies/versions/chat`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ messages: body.messages }),
  })

  if (!response.ok) {
    const text = await response.text()
    return new Response(`Backend error: ${text}`, { status: response.status })
  }

  if (!response.body) {
    return new Response('No response body', { status: 500 })
  }

  return new Response(response.body, {
    status: 200,
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
  })
}
