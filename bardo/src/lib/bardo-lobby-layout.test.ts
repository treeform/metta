import { describe, expect, it } from 'vitest'

import type { BardoPolicy, BardoSeason } from './types'
import {
  BARDO_COMMONS_COURTYARD,
  BARDO_PORTALS,
  buildBuildingPortals,
  buildSeasonBuildingPlan,
  pointOutsideBuildings,
  portalForPolicy,
} from './bardo-lobby-layout'

function makePolicy(policyId: string, seasonIds: string[]): BardoPolicy {
  return {
    policyId,
    policyVersionId: `${policyId}-v1`,
    name: policyId,
    userId: `${policyId}-user`,
    userName: `${policyId}-user`,
    createdAt: '2026-03-05T00:00:00Z',
    activeJobIds: [],
    seasonIds,
  }
}

function makeSeason(seasonId: string, seasonName: string, version: number): BardoSeason {
  return {
    seasonId,
    name: seasonName,
    version,
    compatVersion: '0.17',
    createdAt: '2026-03-05T00:00:00Z',
    stageCount: 2,
    entrantCount: 10,
    activeEntrantCount: 8,
  }
}

describe('buildSeasonBuildingPlan', () => {
  it('maps submitted policies to season buildings and leaves others outside', () => {
    const seasons = [makeSeason('beta-cvc', 'Beta CvC', 3), makeSeason('beta-cg', 'Beta CogsGuard', 2)]
    const policies = [
      makePolicy('slanky-v92', ['beta-cvc']),
      makePolicy('dinky-v24', ['beta-cvc', 'beta-cg']),
      makePolicy('mossy-v4', ['beta-cg']),
      makePolicy('free-agent-v1', []),
    ]

    const plan = buildSeasonBuildingPlan(policies, seasons)

    expect(plan.buildings).toHaveLength(2)
    expect(plan.policySeasonById['slanky-v92']).toBe('beta-cvc')
    expect(plan.policySeasonById['dinky-v24']).toBe('beta-cvc')
    expect(plan.policySeasonById['mossy-v4']).toBe('beta-cg')
    expect(plan.policySeasonById['free-agent-v1']).toBeUndefined()
    expect(plan.buildings.map((building) => [building.seasonId, building.policyCount])).toEqual([
      ['beta-cvc', 2],
      ['beta-cg', 1],
    ])
  })

  it('keeps building rectangles inside normalized bounds', () => {
    const seasons = [
      makeSeason('s1', 'S1', 1),
      makeSeason('s2', 'S2', 1),
      makeSeason('s3', 'S3', 1),
      makeSeason('s4', 'S4', 1),
      makeSeason('s5', 'S5', 1),
    ]
    const plan = buildSeasonBuildingPlan([], seasons)

    for (const building of plan.buildings) {
      expect(building.rect.minX).toBeGreaterThanOrEqual(0)
      expect(building.rect.minY).toBeGreaterThanOrEqual(0)
      expect(building.rect.maxX).toBeLessThanOrEqual(1)
      expect(building.rect.maxY).toBeLessThanOrEqual(1)
      expect(building.rect.maxX).toBeGreaterThan(building.rect.minX)
      expect(building.rect.maxY).toBeGreaterThan(building.rect.minY)
    }
  })

  it('keeps season rooms compact and outside the commons hall', () => {
    const seasons = Array.from({ length: 9 }, (_, idx) => makeSeason(`s${idx + 1}`, `S${idx + 1}`, 1))
    const plan = buildSeasonBuildingPlan([], seasons)

    for (const building of plan.buildings) {
      expect(building.rect.maxX - building.rect.minX).toBeLessThanOrEqual(0.19)
      expect(building.rect.maxY - building.rect.minY).toBeLessThanOrEqual(0.13)

      const overlapsCommons =
        building.rect.minX < BARDO_COMMONS_COURTYARD.maxX &&
        building.rect.maxX > BARDO_COMMONS_COURTYARD.minX &&
        building.rect.minY < BARDO_COMMONS_COURTYARD.maxY &&
        building.rect.maxY > BARDO_COMMONS_COURTYARD.minY

      expect(overlapsCommons).toBe(false)
    }
  })

  it('distributes season rooms around the ship perimeter', () => {
    const seasons = [
      makeSeason('s1', 'S1', 1),
      makeSeason('s2', 'S2', 1),
      makeSeason('s3', 'S3', 1),
      makeSeason('s4', 'S4', 1),
      makeSeason('s5', 'S5', 1),
    ]

    const plan = buildSeasonBuildingPlan([], seasons)

    expect(plan.buildings.map((building) => building.hullSide)).toEqual(['top', 'right', 'bottom', 'left', 'top'])
  })

  it('pulls paired side rooms inward away from the corners', () => {
    const seasons = Array.from({ length: 9 }, (_, idx) => makeSeason(`s${idx + 1}`, `S${idx + 1}`, 1))
    const plan = buildSeasonBuildingPlan([], seasons)

    for (const side of ['left', 'right'] as const) {
      const sideRooms = plan.buildings.filter((building) => building.hullSide === side).sort((a, b) => a.rect.minY - b.rect.minY)
      expect(sideRooms).toHaveLength(2)
      expect(sideRooms[0].rect.minY).toBeGreaterThan(0.32)
      expect(sideRooms[1].rect.maxY).toBeLessThan(0.68)
    }
  })
})

describe('bardo season layout helpers', () => {
  it('selects deterministic portals for policies', () => {
    const portal = portalForPolicy('policy-123')
    expect(BARDO_PORTALS).toContainEqual(portal)
    expect(portalForPolicy('policy-123')).toEqual(portal)
  })

  it('attaches a portal to each building', () => {
    const plan = buildSeasonBuildingPlan([], [
      makeSeason('beta-cvc', 'Beta CvC', 3),
      makeSeason('beta-cogsguard', 'Beta CogsGuard', 2),
      makeSeason('beta-teams', 'Beta Teams', 1),
      makeSeason('beta-mines', 'Beta Mines', 1),
    ])
    const portals = buildBuildingPortals(plan.buildings)
    expect(portals).toHaveLength(4)
    expect(portals.map((portal) => portal.seasonId)).toEqual([
      'beta-cvc',
      'beta-cogsguard',
      'beta-teams',
      'beta-mines',
    ])
    expect(portals.map((portal) => portal.dockSide)).toEqual(plan.buildings.map((building) => building.hullSide))
    for (const portal of portals) {
      expect(portal.x).toBeGreaterThanOrEqual(0)
      expect(portal.x).toBeLessThanOrEqual(1)
      expect(portal.y).toBeGreaterThanOrEqual(0)
      expect(portal.y).toBeLessThanOrEqual(1)
    }

    const rightBuilding = plan.buildings.find((building) => building.hullSide === 'right')!
    const rightPortal = portals.find((portal) => portal.seasonId === rightBuilding.seasonId)!
    expect(rightPortal.x - rightBuilding.rect.maxX).toBeCloseTo(0.028)

    const leftBuilding = plan.buildings.find((building) => building.hullSide === 'left')!
    const leftPortal = portals.find((portal) => portal.seasonId === leftBuilding.seasonId)!
    expect(leftBuilding.rect.minX - leftPortal.x).toBeCloseTo(0.028)
  })

  it('finds outside points that avoid buildings', () => {
    const plan = buildSeasonBuildingPlan([], [makeSeason('beta-cvc', 'Beta CvC', 3)])
    const point = pointOutsideBuildings('policy-outside', 0)
    const building = plan.buildings[0]
    const insideBuilding =
      point.x >= building.rect.minX &&
      point.x <= building.rect.maxX &&
      point.y >= building.rect.minY &&
      point.y <= building.rect.maxY
    expect(insideBuilding).toBe(false)
  })
})
