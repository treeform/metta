import type { BardoPolicy, BardoSeason } from './types'

export type BardoUnitRect = {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

export type BardoHullSide = 'top' | 'right' | 'bottom' | 'left'

export type BardoSeasonBuilding = {
  seasonId: string
  seasonName: string
  version: number
  compatVersion: string | null
  createdAt: string
  stageCount: number
  entrantCount: number
  activeEntrantCount: number
  label: string
  policyCount: number
  hullSide: BardoHullSide
  rect: BardoUnitRect
}

export type BardoSeasonPlan = {
  buildings: BardoSeasonBuilding[]
  policySeasonById: Record<string, string>
}

export type BardoPortal = {
  id: string
  label: string
  x: number
  y: number
}

export type BardoBuildingPortal = BardoPortal & {
  seasonId: string
  dockSide: BardoHullSide
}

type TileGrid = {
  cols: number
  rows: number
}

export const BARDO_COMMONS_COURTYARD: BardoUnitRect = {
  minX: 0.27,
  minY: 0.375,
  maxX: 0.73,
  maxY: 0.63375,
}

const RING_SIDE_ZONES: Record<BardoHullSide, BardoUnitRect> = {
  top: {
    minX: 0.16,
    minY: 0.19,
    maxX: 0.84,
    maxY: 0.32,
  },
  right: {
    minX: 0.775,
    minY: 0.24,
    maxX: 0.9,
    maxY: 0.76,
  },
  bottom: {
    minX: 0.16,
    minY: 0.69,
    maxX: 0.84,
    maxY: 0.82,
  },
  left: {
    minX: 0.1,
    minY: 0.24,
    maxX: 0.225,
    maxY: 0.76,
  },
}

const COMMONS_ESCAPE_POD_POSITIONS: ReadonlyArray<{ x: number; y: number }> = [
  { x: 0.5, y: 0.1 },
  { x: 0.84, y: 0.24 },
  { x: 0.9, y: 0.5 },
  { x: 0.84, y: 0.8 },
  { x: 0.5, y: 0.92 },
  { x: 0.16, y: 0.8 },
  { x: 0.1, y: 0.5 },
  { x: 0.16, y: 0.24 },
]

const SIDE_ORDER: readonly BardoHullSide[] = ['top', 'right', 'bottom', 'left']
const TILE_IDEAL_SIZE = 0.08
const ROOM_MAX_WIDTH = 0.18
const ROOM_MAX_HEIGHT = 0.125
const SIDE_BUILDING_PORTAL_OFFSET = 0.028

function clamp01(value: number): number {
  if (value < 0) return 0
  if (value > 1) return 1
  return value
}

function hashString(value: string): number {
  let hash = 2166136261
  for (let idx = 0; idx < value.length; idx += 1) {
    hash ^= value.charCodeAt(idx)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

function seededUnit(seed: string): number {
  return (hashString(seed) % 10_000) / 10_000
}

function canonicalSeasonLabel(name: string): string {
  const trimmed = name.trim()
  if (!trimmed) return 'Unknown Season'
  return trimmed.replace(/[_-]+/g, ' ')
}

function seasonOrderById(seasons: BardoSeason[]): Record<string, number> {
  return seasons.reduce(
    (acc, season, idx) => {
      acc[season.seasonId] = idx
      return acc
    },
    {} as Record<string, number>
  )
}

function policyPrimarySeasonId(policy: BardoPolicy, seasonOrder: Record<string, number>): string | null {
  if (policy.seasonIds.length === 0) return null
  const sorted = [...policy.seasonIds].sort((left, right) => {
    const leftOrder = seasonOrder[left] ?? Number.MAX_SAFE_INTEGER
    const rightOrder = seasonOrder[right] ?? Number.MAX_SAFE_INTEGER
    if (leftOrder !== rightOrder) return leftOrder - rightOrder
    return left.localeCompare(right)
  })
  return sorted[0] ?? null
}

function gridForRect(rect: BardoUnitRect): TileGrid {
  const width = rect.maxX - rect.minX
  const height = rect.maxY - rect.minY
  const cols = Math.max(3, Math.min(8, Math.round(width / TILE_IDEAL_SIZE)))
  const rows = Math.max(3, Math.min(8, Math.round(height / TILE_IDEAL_SIZE)))
  return { cols, rows }
}

function clampIndex(value: number, upperBoundExclusive: number): number {
  if (upperBoundExclusive <= 1) return 0
  return Math.max(0, Math.min(upperBoundExclusive - 1, value))
}

function tileCenter(rect: BardoUnitRect, col: number, row: number, grid: TileGrid): { x: number; y: number } {
  const width = rect.maxX - rect.minX
  const height = rect.maxY - rect.minY
  return {
    x: rect.minX + ((clampIndex(col, grid.cols) + 0.5) * width) / grid.cols,
    y: rect.minY + ((clampIndex(row, grid.rows) + 0.5) * height) / grid.rows,
  }
}

function nearestTileIndices(
  rect: BardoUnitRect,
  point: { x: number; y: number },
  grid: TileGrid
): { col: number; row: number } {
  const width = rect.maxX - rect.minX
  const height = rect.maxY - rect.minY
  const normalizedX = width <= 0 ? 0 : (point.x - rect.minX) / width
  const normalizedY = height <= 0 ? 0 : (point.y - rect.minY) / height
  return {
    col: clampIndex(Math.floor(normalizedX * grid.cols), grid.cols),
    row: clampIndex(Math.floor(normalizedY * grid.rows), grid.rows),
  }
}

function tileWalkPoint(
  seedKey: string,
  rect: BardoUnitRect,
  cycle: number,
  from?: {
    x: number
    y: number
  }
): {
  x: number
  y: number
  lingerMs: number
} {
  const grid = gridForRect(rect)
  if (!from) {
    const startCol = Math.floor(seededUnit(`${seedKey}:col:${cycle}`) * grid.cols)
    const startRow = Math.floor(seededUnit(`${seedKey}:row:${cycle}`) * grid.rows)
    return {
      ...tileCenter(rect, startCol, startRow, grid),
      lingerMs: 700 + Math.floor(900 * seededUnit(`${seedKey}:linger:${cycle}`)),
    }
  }

  const origin = nearestTileIndices(rect, from, grid)
  const candidateDeltas = [
    { col: 0, row: 0 },
    { col: 1, row: 0 },
    { col: -1, row: 0 },
    { col: 0, row: 1 },
    { col: 0, row: -1 },
    { col: 1, row: 1 },
    { col: -1, row: -1 },
    { col: 1, row: -1 },
    { col: -1, row: 1 },
  ]

  for (let attempt = 0; attempt < candidateDeltas.length; attempt += 1) {
    const delta =
      candidateDeltas[Math.floor(seededUnit(`${seedKey}:dir:${cycle}:${attempt}`) * candidateDeltas.length)] ??
      candidateDeltas[0]
    const nextCol = origin.col + delta.col
    const nextRow = origin.row + delta.row
    if (nextCol < 0 || nextCol >= grid.cols) continue
    if (nextRow < 0 || nextRow >= grid.rows) continue
    return {
      ...tileCenter(rect, nextCol, nextRow, grid),
      lingerMs: 650 + Math.floor(850 * seededUnit(`${seedKey}:linger:${cycle}:${attempt}`)),
    }
  }

  return {
    ...tileCenter(rect, origin.col, origin.row, grid),
    lingerMs: 850,
  }
}

function buildingRectForSide(side: BardoHullSide, sideIndex: number, sideCount: number): BardoUnitRect {
  const zone = RING_SIDE_ZONES[side]
  const spanWidth = zone.maxX - zone.minX
  const spanHeight = zone.maxY - zone.minY

  if (side === 'top' || side === 'bottom') {
    const slotWidth = spanWidth / Math.max(1, sideCount)
    const roomWidth = Math.min(ROOM_MAX_WIDTH, slotWidth - 0.032)
    const roomHeight = Math.min(0.108, spanHeight - 0.022)
    const minX = zone.minX + sideIndex * slotWidth + (slotWidth - roomWidth) * 0.5
    const minY = zone.minY + (spanHeight - roomHeight) * 0.5
    return {
      minX: clamp01(minX),
      minY: clamp01(minY),
      maxX: clamp01(minX + roomWidth),
      maxY: clamp01(minY + roomHeight),
    }
  }

  const slotHeight = spanHeight / Math.max(1, sideCount)
  const roomWidth = Math.min(0.128, spanWidth - 0.018)
  const roomHeight = Math.min(ROOM_MAX_HEIGHT, slotHeight - 0.032)
  const minX = zone.minX + (spanWidth - roomWidth) * 0.5
  const baseMinY = zone.minY + sideIndex * slotHeight + (slotHeight - roomHeight) * 0.5
  const inwardOffset = sideCount === 2 ? Math.min(0.026, slotHeight * 0.1) : 0
  const minY = baseMinY + (sideIndex === 0 ? inwardOffset : -inwardOffset)
  return {
    minX: clamp01(minX),
    minY: clamp01(minY),
    maxX: clamp01(minX + roomWidth),
    maxY: clamp01(minY + roomHeight),
  }
}

type SideAssignment = {
  side: BardoHullSide
  sideIndex: number
  sideCount: number
}

function sideAssignmentsForSeasonCount(seasonCount: number): SideAssignment[] {
  const counts = SIDE_ORDER.reduce(
    (acc, side) => {
      acc[side] = 0
      return acc
    },
    {} as Record<BardoHullSide, number>
  )

  for (let idx = 0; idx < seasonCount; idx += 1) {
    counts[SIDE_ORDER[idx % SIDE_ORDER.length]] += 1
  }

  const seen = SIDE_ORDER.reduce(
    (acc, side) => {
      acc[side] = 0
      return acc
    },
    {} as Record<BardoHullSide, number>
  )

  return Array.from({ length: seasonCount }, (_, idx) => {
    const side = SIDE_ORDER[idx % SIDE_ORDER.length]
    const assignment = {
      side,
      sideIndex: seen[side],
      sideCount: counts[side],
    }
    seen[side] += 1
    return assignment
  })
}

export function buildSeasonBuildingPlan(policies: BardoPolicy[], seasons: BardoSeason[]): BardoSeasonPlan {
  if (seasons.length === 0) {
    return { buildings: [], policySeasonById: {} }
  }

  const seasonOrder = seasonOrderById(seasons)
  const policySeasonById: Record<string, string> = {}
  const policyCountBySeasonId: Record<string, number> = {}

  for (const season of seasons) {
    policyCountBySeasonId[season.seasonId] = 0
  }

  for (const policy of policies) {
    const seasonId = policyPrimarySeasonId(policy, seasonOrder)
    if (!seasonId) continue
    if (!(seasonId in policyCountBySeasonId)) continue
    policySeasonById[policy.policyId] = seasonId
    policyCountBySeasonId[seasonId] += 1
  }

  const assignments = sideAssignmentsForSeasonCount(seasons.length)

  const buildings = seasons.map((season, idx) => {
    const assignment = assignments[idx]
    return {
      seasonId: season.seasonId,
      seasonName: season.name,
      version: season.version,
      compatVersion: season.compatVersion,
      createdAt: season.createdAt,
      stageCount: season.stageCount,
      entrantCount: season.entrantCount,
      activeEntrantCount: season.activeEntrantCount,
      label: `${canonicalSeasonLabel(season.name)} v${season.version}`,
      policyCount: policyCountBySeasonId[season.seasonId] ?? 0,
      hullSide: assignment.side,
      rect: buildingRectForSide(assignment.side, assignment.sideIndex, assignment.sideCount),
    }
  })

  return {
    buildings,
    policySeasonById,
  }
}

export const BARDO_PORTALS: ReadonlyArray<BardoPortal> = COMMONS_ESCAPE_POD_POSITIONS.map((point, idx) => ({
  id: `outer-pod-${idx + 1}`,
  label: `Outer Hull Launch Pod ${idx + 1}`,
  x: point.x,
  y: point.y,
}))

export function portalForPolicy(policyId: string): BardoPortal {
  return BARDO_PORTALS[hashString(`${policyId}:portal`) % BARDO_PORTALS.length]
}

export function buildBuildingPortals(buildings: ReadonlyArray<BardoSeasonBuilding>): BardoBuildingPortal[] {
  return buildings.map((building) => {
    const centerX = building.rect.minX + (building.rect.maxX - building.rect.minX) * 0.5
    const centerY = building.rect.minY + (building.rect.maxY - building.rect.minY) * 0.5

    switch (building.hullSide) {
      case 'top':
        return {
          id: `building-portal:${building.seasonId}`,
          seasonId: building.seasonId,
          label: `${canonicalSeasonLabel(building.seasonName)} Launch Pod`,
          dockSide: 'top',
          x: centerX,
          y: clamp01(building.rect.minY - 0.048),
        }
      case 'right':
        return {
          id: `building-portal:${building.seasonId}`,
          seasonId: building.seasonId,
          label: `${canonicalSeasonLabel(building.seasonName)} Launch Pod`,
          dockSide: 'right',
          x: clamp01(building.rect.maxX + SIDE_BUILDING_PORTAL_OFFSET),
          y: centerY,
        }
      case 'bottom':
        return {
          id: `building-portal:${building.seasonId}`,
          seasonId: building.seasonId,
          label: `${canonicalSeasonLabel(building.seasonName)} Launch Pod`,
          dockSide: 'bottom',
          x: centerX,
          y: clamp01(building.rect.maxY + 0.048),
        }
      case 'left':
      default:
        return {
          id: `building-portal:${building.seasonId}`,
          seasonId: building.seasonId,
          label: `${canonicalSeasonLabel(building.seasonName)} Launch Pod`,
          dockSide: 'left',
          x: clamp01(building.rect.minX - SIDE_BUILDING_PORTAL_OFFSET),
          y: centerY,
        }
    }
  })
}

export function pointInRect(
  seedKey: string,
  rect: BardoUnitRect,
  cycle: number,
  from?: {
    x: number
    y: number
  }
): {
  x: number
  y: number
  lingerMs: number
} {
  return tileWalkPoint(seedKey, rect, cycle, from)
}

export function pointOutsideBuildings(
  seedKey: string,
  cycle: number,
  from?: {
    x: number
    y: number
  }
): {
  x: number
  y: number
  lingerMs: number
} {
  return tileWalkPoint(seedKey, BARDO_COMMONS_COURTYARD, cycle, from)
}
