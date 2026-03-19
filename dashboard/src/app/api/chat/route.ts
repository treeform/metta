export const runtime = 'nodejs'
export const maxDuration = 120

function proxyHeaders(req: Request): Record<string, string> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const authToken = req.headers.get('X-Auth-Token')?.trim()
  const authorization = req.headers.get('Authorization')?.trim()

  if (authToken) {
    headers['X-Auth-Token'] = authToken
  }
  if (authorization) {
    headers.Authorization = authorization
  }

  return headers
}

export async function POST(req: Request) {
  try {
    const body = (await req.json()) as {
      messages: { role: 'user' | 'assistant'; content: string }[]
    }

    const backendUrl = process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL || 'http://127.0.0.1:8010'
    const response = await fetch(`${backendUrl}/profile/v1/policies/versions/chat`, {
      method: 'POST',
      headers: proxyHeaders(req),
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
  } catch (error) {
    return new Response(`Error: ${error instanceof Error ? error.message : String(error)}`, { status: 500 })
  }
}
