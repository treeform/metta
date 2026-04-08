import type { NextConfig } from 'next'
import { profileRewrites } from './src/lib/rewrites'

const nextConfig: NextConfig = {
  output: 'standalone',
  experimental: {
    externalDir: true,
  },
  async rewrites() {
    return profileRewrites({
      profileApiUrl: process.env.NEXT_PUBLIC_PROFILE_API_BASE_URL,
      bardoProxyUrl: process.env.BARDO_PROXY_URL,
      pantheonProxyUrl: process.env.PANTHEON_PROXY_URL,
      diagnoseProxyUrl: process.env.DIAGNOSE_PROXY_URL,
      nodeEnv: process.env.NODE_ENV,
    })
  },
}

export default nextConfig
