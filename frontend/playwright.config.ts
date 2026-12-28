import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:18927/qa/drm/'

export default defineConfig({
  testDir: 'tests',
  workers: 1,
  timeout: 25000,
  use: {
    baseURL,
    channel: 'chrome',
    viewport: { width: 1440, height: 900 },
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'cd ../backend && exec ../.venv/bin/python -m tests.browser_server',
    gracefulShutdown: { signal: 'SIGINT', timeout: 8000 },
    url: baseURL + 'api/health',
    timeout: 20000,
    reuseExistingServer: false,
  },
})
