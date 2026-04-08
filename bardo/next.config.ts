import type { NextConfig } from 'next'

const basePath = process.env.BARDO_BASE_PATH?.trim()

const nextConfig: NextConfig = {
  output: 'standalone',
  experimental: {
    externalDir: true,
  },
  ...(basePath ? { basePath } : {}),
}

export default nextConfig
