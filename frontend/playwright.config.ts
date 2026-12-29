import { defineConfig } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'
import { tmpdir } from 'node:os'

const baseURL = 'http://127.0.0.1:18761'
const python = process.platform === 'win32' ? '..\\.venv\\Scripts\\python.exe' : '../.venv/bin/python'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 20000,
  use: { baseURL, channel: process.env.MF_TEST_BROWSER || 'chrome', locale: 'zh-CN', colorScheme: 'light' },
  webServer: {
    cwd: '../backend',
    command: python + ' -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 18761 --no-access-log',
    url: baseURL + '/api/health',
    reuseExistingServer: false,
    env: {
      MARKETFLOW_DATA_DIR: join(tmpdir(), 'marketflow-e2e-' + randomUUID()),
      MARKETFLOW_DEMO: 'true',
      MARKETFLOW_GENERATOR: 'mock',
      MARKETFLOW_LOCAL_ART: 'off',
      DEEPSEEK_API_KEY: '',
    },
  },
})
