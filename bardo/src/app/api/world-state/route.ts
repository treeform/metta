import { NextRequest, NextResponse } from 'next/server'

import { bardoProxyHeaders } from './proxy-headers'

const REVALIDATE_HEADERS = {
  'Cache-Control': 'private, no-cache',
}
const WORLD_STATE_SOURCE_HEADER = 'X-Bardo-World-State-Source'

function bardoWorldStateUrl(): string {
  return (process.env.BARDO_WORLD_STATE_URL || 'http://127.0.0.1:8010/bardo/v1/world-state').replace(/\/$/, '')
}

function responseHeaders(etag: string | null, worldStateSource: string | null): HeadersInit {
  const headers: Record<string, string> = { ...REVALIDATE_HEADERS }
  if (etag) {
    headers.ETag = etag
  }
  if (worldStateSource) {
    headers[WORLD_STATE_SOURCE_HEADER] = worldStateSource
  }
  return headers
}

export async function GET(request: NextRequest) {
  const url = new URL(bardoWorldStateUrl())
  const nameFilter = request.nextUrl.searchParams.get('q')?.trim()
  if (nameFilter) {
    url.searchParams.set('q', nameFilter)
  }

  try {
    const headers = bardoProxyHeaders(request)
    const ifNoneMatch = request.headers.get('if-none-match')?.trim()
    if (ifNoneMatch) {
      headers['If-None-Match'] = ifNoneMatch
    }

    const response = await fetch(url, {
      cache: 'no-store',
      headers,
    })
    const etag = response.headers.get('etag')
    const worldStateSource = response.headers.get('x-bardo-world-state-source')
    if (response.status === 304) {
      return new NextResponse(null, {
        status: 304,
        headers: responseHeaders(etag, worldStateSource),
      })
    }
    const payload = await response.json()

    return NextResponse.json(payload, {
      status: response.status,
      headers: responseHeaders(etag, worldStateSource),
    })
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error)
    return NextResponse.json(
      { error: `Failed to load bardo world state: ${detail}` },
      { status: 502, headers: REVALIDATE_HEADERS }
    )
  }
}
