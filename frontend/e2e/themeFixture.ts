import type { Page } from '@playwright/test'

// Only seed a fresh workspace. Reloads must retain the choice made in the UI.
export async function startWithLightTheme(page: Page) {
  await page.addInitScript(() => {
    if (window.top !== window || !['127.0.0.1', 'localhost'].includes(location.hostname)) return
    if (localStorage.getItem('mf.theme') === null) localStorage.setItem('mf.theme', 'light')
  })
}
