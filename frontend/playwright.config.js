import { defineConfig } from '@playwright/test'

const baseURL = process.env.FPS_E2E_BASE_URL || 'http://localhost:4173'

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  workers: 2,
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || undefined },
  webServer: process.env.FPS_E2E_BASE_URL ? undefined : {
    command: 'npm run dev -- --port 4173',
    url: baseURL,
    reuseExistingServer: false,
  },
})
