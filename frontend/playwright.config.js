import { defineConfig } from '@playwright/test'

const port = Number(process.env.FPS_E2E_PORT || 4173)
const baseURL = process.env.FPS_E2E_BASE_URL || `http://localhost:${port}`

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  workers: 2,
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || undefined },
  webServer: process.env.FPS_E2E_BASE_URL ? undefined : {
    command: `npm run dev -- --port ${port}`,
    url: baseURL,
    env: { FPS_E2E_DISABLE_HMR: '1' },
    reuseExistingServer: false,
  },
})
