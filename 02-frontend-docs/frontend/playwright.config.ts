import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:18761'
const python = process.platform === 'win32' ? '..\\.venv\\Scripts\\python.exe' : '../.venv/bin/python'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 20000,
  use: { baseURL, channel: process.env.MF_TEST_BROWSER || 'chrome', locale: 'zh-CN', colorScheme: 'light' },
  webServer: {
    cwd: '../backend',
    command: python + ' -m uvicorn browser_app:create_workspace --app-dir tests --factory --host 127.0.0.1 --port 18761 --no-access-log',
    url: baseURL + '/api/health',
    reuseExistingServer: false,
    env: { DEEPSEEK_API_KEY: '' },
  },
})
