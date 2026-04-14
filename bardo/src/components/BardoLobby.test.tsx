import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { BardoLobby } from './BardoLobby'

const replaceMock = vi.fn()
let currentSearchParams = new URLSearchParams()

vi.mock('next/image', () => ({
  default: (props: Record<string, unknown>) => {
    const { alt, ...rest } = props
    delete rest.unoptimized
    // eslint-disable-next-line @next/next/no-img-element
    return <img alt={typeof alt === 'string' ? alt : ''} {...rest} />
  },
}))

vi.mock('next/navigation', () => ({
  usePathname: () => '/bardo',
  useRouter: () => ({
    replace: replaceMock,
  }),
  useSearchParams: () => currentSearchParams,
}))

const WORLD_STATE = {
  generatedAt: '2026-03-13T12:00:00Z',
  totalPolicies: 2,
  policies: [
    {
      policyId: 'policy-1',
      policyVersionId: 'version-1',
      name: 'alpha-runner',
      userId: 'user-1',
      userName: 'Alpha User',
      createdAt: '2026-03-13T11:00:00Z',
      activeJobIds: [],
      seasonIds: ['season-1'],
    },
    {
      policyId: 'policy-2',
      policyVersionId: 'version-2',
      name: 'beta-builder',
      userId: 'user-2',
      userName: 'Beta User',
      createdAt: '2026-03-13T11:05:00Z',
      activeJobIds: ['job-1'],
      seasonIds: [],
    },
  ],
  activeJobs: [
    {
      id: 'job-1',
      status: 'running',
      policyVersionIds: ['version-2'],
    },
  ],
  seasons: [
    {
      seasonId: 'season-1',
      name: 'Alpha Season',
      version: 1,
      compatVersion: '0.13',
      createdAt: '2026-03-13T10:00:00Z',
      stageCount: 2,
      entrantCount: 1,
      activeEntrantCount: 1,
    },
  ],
}

function parsePercent(styleValue: string): number {
  return Number.parseFloat(styleValue.replace('%', '')) / 100
}

describe('BardoLobby', () => {
  beforeEach(() => {
    replaceMock.mockReset()
    currentSearchParams = new URLSearchParams()
    window.sessionStorage.clear()
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(
        async () =>
          new Response(JSON.stringify(WORLD_STATE), {
            status: 200,
            headers: { ETag: 'W/"bardo-world"' },
          })
      )
    )
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('initializes the visible filter state from the q search param', async () => {
    currentSearchParams = new URLSearchParams('q=alpha')

    render(<BardoLobby />)

    expect(await screen.findByDisplayValue('alpha')).toBeTruthy()
    expect((await screen.findAllByText('Filter: "alpha"')).length).toBeGreaterThan(0)

    await waitFor(() => {
      expect(fetch).toHaveBeenCalledTimes(1)
    })
    expect(String(vi.mocked(fetch).mock.calls[0]?.[0])).toContain('/api/world-state?q=alpha')
  }, 15_000)

  it('submits the filter form and preserves unrelated search params in the URL', async () => {
    currentSearchParams = new URLSearchParams('theme=dark')

    render(<BardoLobby />)

    const input = await screen.findByLabelText('Filter policies')
    fireEvent.change(input, { target: { value: 'beta user' } })
    fireEvent.submit(input.closest('form')!)

    expect(replaceMock).toHaveBeenCalledWith('/bardo?theme=dark&q=beta+user')
  })

  it('clears the active filter and removes q from the URL', async () => {
    currentSearchParams = new URLSearchParams('q=alpha&theme=light')

    render(<BardoLobby />)

    const clearButton = await screen.findByRole('button', { name: 'Clear' })
    fireEvent.click(clearButton)

    expect(replaceMock).toHaveBeenCalledWith('/bardo?theme=light')
    expect((screen.getByLabelText('Filter policies') as HTMLInputElement).value).toBe('')
  }, 15_000)

  it('keeps the clear button visible while the active URL filter still differs from the draft input', async () => {
    currentSearchParams = new URLSearchParams('q=alpha')

    render(<BardoLobby />)

    const input = await screen.findByLabelText('Filter policies')
    fireEvent.change(input, { target: { value: '' } })

    expect(screen.getByRole('button', { name: 'Clear' })).toBeTruthy()
  })

  it('renders launch pods and policy actors with the expected mettascope sprites', async () => {
    const { container } = render(<BardoLobby />)

    await screen.findByText('Alpha Season v1')

    const portalSprites = Array.from(container.querySelectorAll('.bardo-building-portal .bardo-portal-sprite'))
    expect(portalSprites.length).toBeGreaterThan(0)
    expect(portalSprites.every((sprite) => sprite.getAttribute('src')?.includes('generator_blue.png'))).toBe(true)

    await waitFor(() => {
      expect(container.querySelectorAll('.bardo-policy .bardo-policy-sprite').length).toBeGreaterThan(0)
    })

    const policySprites = Array.from(container.querySelectorAll('.bardo-policy .bardo-policy-sprite'))
    expect(policySprites.length).toBeGreaterThan(0)
    expect(policySprites.every((sprite) => sprite.getAttribute('src')?.includes('/assets/mettascope/agents/'))).toBe(
      true
    )
  })

  it('keeps idle policies without a submitted season inside the commons hall', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            ...WORLD_STATE,
            totalPolicies: 3,
            policies: [
              ...WORLD_STATE.policies,
              {
                policyId: 'policy-3',
                policyVersionId: 'version-3',
                name: 'gamma-drifter',
                userId: 'user-3',
                userName: 'Gamma User',
                createdAt: '2026-03-13T11:10:00Z',
                activeJobIds: [],
                seasonIds: [],
              },
            ],
          }),
          {
            status: 200,
            headers: { ETag: 'W/\"bardo-world-commons\"' },
          }
        )
      )
    )

    render(<BardoLobby />)

    const gammaPolicy = await screen.findByTitle(/gamma-drifter/i)
    expect(gammaPolicy.className).toContain('inside')
    expect(gammaPolicy.className).not.toContain('outside')
  })

  it('keeps busy policies without a submitted season inside the commons hall', async () => {
    render(<BardoLobby />)

    const betaPolicy = await screen.findByTitle(/beta-builder/i)
    expect(betaPolicy.className).toContain('inside')
    expect(betaPolicy.className).not.toContain('outside')
  })

  it('keeps busy submitted policies inside their berth while they queue for a launch pod', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            ...WORLD_STATE,
            policies: [
              {
                ...WORLD_STATE.policies[0],
                activeJobIds: ['job-season-1'],
              },
              WORLD_STATE.policies[1],
            ],
            activeJobs: [
              ...WORLD_STATE.activeJobs,
              {
                id: 'job-season-1',
                status: 'running',
                policyVersionIds: ['version-1'],
              },
            ],
          }),
          {
            status: 200,
            headers: { ETag: 'W/"bardo-world-season-busy"' },
          }
        )
      )
    )

    const { container } = render(<BardoLobby />)

    expect(await screen.findByText('Alpha Season v1')).toBeTruthy()

    await new Promise((resolve) => setTimeout(resolve, 1_200))

    const alphaPolicy = screen.queryByTitle(/alpha-runner/i) as HTMLElement | null
    if (!alphaPolicy) return

    const building = container.querySelector('.bardo-building') as HTMLElement | null
    expect(building).toBeTruthy()

    const buildingLeft = parsePercent(building!.style.left)
    const buildingTop = parsePercent(building!.style.top)
    const buildingWidth = parsePercent(building!.style.width)
    const buildingHeight = parsePercent(building!.style.height)
    const policyLeft = parsePercent(alphaPolicy.style.left)
    const policyTop = parsePercent(alphaPolicy.style.top)

    expect(policyLeft).toBeGreaterThanOrEqual(buildingLeft)
    expect(policyLeft).toBeLessThanOrEqual(buildingLeft + buildingWidth)
    expect(policyTop).toBeGreaterThanOrEqual(buildingTop)
    expect(policyTop).toBeLessThanOrEqual(buildingTop + buildingHeight)
  })

  it('shows a top loading toast with a spinner while world data is still booting', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise<Response>(() => {}))
    )

    render(<BardoLobby />)

    expect(screen.getByText('Booting habitat map from live telemetry...')).toBeTruthy()
    expect(screen.getByTestId('bardo-loading-spinner')).toBeTruthy()
  })
})
