import type { NextConfig } from 'next'
import { vibeservatoryProxyRewrites } from '../vibeservatory/frontend_shared/vibeservatory'

const basePath = process.env.DIAGNOSE_BASE_PATH?.trim()
const nextConfig: NextConfig = {
  output: 'standalone',
  experimental: {
    externalDir: true,
  },
  ...(basePath ? { basePath } : {}),
  async rewrites() {
    return vibeservatoryProxyRewrites({
      apiUrl: process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL,
      nodeEnv: process.env.NODE_ENV,
    })
  },
}

export default nextConfig
