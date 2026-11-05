// End-to-end tests: a real browser against the real API and a throw-away database.
// Run: npm run test:e2e (once: npx playwright install chromium)
import { defineConfig, devices } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const database = `sqlite:///${join(tmpdir(), `educsn-e2e-${Date.now()}.db`).replace(/\\/g, '/')}`;

export default defineConfig({
    testDir: './e2e',
    fullyParallel: false,
    workers: 1,               // one school lives through the whole story, step by step
    forbidOnly: !!process.env.CI,
    retries: 0,               // a flaky journey must be fixed, not retried until it passes
    timeout: 60_000,
    reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : [['list']],
    outputDir: 'test-results',
    use: {
        baseURL: 'http://localhost:3000', // an origin allowed by the API; the frontend calls localhost:8000
        locale: 'fr-FR',
        trace: 'retain-on-failure',
        screenshot: 'only-on-failure',
    },
    projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
    webServer: [
        {
            command: 'python -m uvicorn main:app --port 8000',
            cwd: 'backend',
            url: 'http://localhost:8000/api/health',
            reuseExistingServer: true,
            timeout: 60_000,
            env: {
                DATABASE_URL: database,
                ALLOWED_ORIGINS: 'http://localhost:3000',
                EDUCSN_MAX_REGISTRATIONS_PER_IP_HOUR: '1000',
            },
        },
        {
            command: 'python -m http.server 3000 --directory frontend',
            url: 'http://localhost:3000',
            reuseExistingServer: true,
        },
    ],
});
