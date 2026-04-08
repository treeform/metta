const LOCAL_BARDO_WORLD_STATE_URL = 'http://127.0.0.1:8010/bardo/v1/world-state'
const HOSTED_BARDO_WORLD_STATE_URL = 'https://api.vibeservatory.softmax-research.net/bardo/v1/world-state'

export function bardoWorldStateUrl({
  nodeEnv = process.env.NODE_ENV,
  worldStateUrl = process.env.BARDO_WORLD_STATE_URL,
}: {
  nodeEnv?: string
  worldStateUrl?: string
} = {}): string {
  return (
    worldStateUrl ||
    (nodeEnv === 'production' ? HOSTED_BARDO_WORLD_STATE_URL : LOCAL_BARDO_WORLD_STATE_URL)
  ).replace(/\/$/, '')
}
