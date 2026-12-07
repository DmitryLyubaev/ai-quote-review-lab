import { defineConfig } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const port = 8765;
const origin = 'http://127.0.0.1:' + port;
const python = process.env.QUOTE_PYTHON || 'python';

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: { baseURL: origin, browserName: 'chromium', trace: 'retain-on-failure' },
  webServer: {
    cwd: root,
    command: '"' + python + '" -m uvicorn backend.quote_lab.main:app --host 127.0.0.1 --port ' + port,
    url: origin + '/api/health',
    reuseExistingServer: false,
    env: {
      QUOTE_EXTRACTOR: 'fixture',
      QUOTE_DB_PATH: resolve(root, '.data', 'e2e-' + randomUUID() + '.sqlite3'),
    },
  },
});
