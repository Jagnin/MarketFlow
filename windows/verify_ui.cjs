// Use the test browser from the build machine. The installed application uses
// the system browser and does not depend on Node.js, Chrome or Playwright.
const { createRequire } = require('node:module')
const { resolve } = require('node:path')
const { readFile } = require('node:fs/promises')
const frontend = createRequire(resolve(__dirname, '../frontend/package.json'))
const { chromium, expect } = frontend('@playwright/test')

async function check() {
  const baseURL = 'http://127.0.0.1:' + Number(process.argv[2])
  const browser = await chromium.launch({ channel: 'chrome', headless: true })
  try {
    const page = await browser.newPage({ baseURL, viewport: { width: 1360, height: 890 } })
    page.setDefaultTimeout(7000)
    const problems = []
    page.on('pageerror', error => problems.push(error.message))
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin === baseURL) return route.continue()
      problems.push('Unexpected external request')
      return route.abort()
    })
    const click = name => page.getByRole('button', { name, exact: true }).click()
    await page.goto('/?desktop=1')
    await expect(page.getByRole('dialog', { name: '欢迎使用 MarketFlow' })).toBeVisible()
    await page.screenshot({ path: process.argv[3] })
    await click('体验松页笔记')
    await page.getByLabel('写作主题').fill('断网时如何记笔记？')
    await click('小红书短帖 + 公众号短文')
    await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
    await page.locator('.excerpt').filter({ hasText: '暂不支持跨设备同步' }).click()
    await click('生成 2 份模板草稿')
    await expect(page.locator('.draft-reader')).toContainText('本地模板')
    await click('打开当前稿件')
    await click('提交审核')
    await click('批准')
    await click('确认批准')
    const pending = page.waitForEvent('download')
    await click('导出 TXT')
    const file = await pending
    expect(await readFile(await file.path(), 'utf8')).toContain('暂不支持跨设备同步')
    await click('内容日历')
    await expect(page.getByRole('button', { name: '新建计划' })).toBeVisible()
    await click('项目设置')
    await expect(page.getByLabel('项目名称')).toHaveValue('松页笔记')
    await click('取消')
    await page.goto('/?desktop=1')
    await expect(page.locator('.board')).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    expect(problems).toEqual([])
    console.log('Installed UI: welcome, project settings, calendar, two drafts, review and export passed.')
  } finally {
    await browser.close()
  }
}

check().catch(error => { console.error(error); process.exitCode = 1 })
