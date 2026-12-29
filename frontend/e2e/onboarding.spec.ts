import { expect, test } from '@playwright/test'
import { button } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

const entry = '/?desktop=1'
const welcome = '欢迎使用 MarketFlow'

test('源码版和直达稿件不弹出引导，安装版跳过后可从使用指南重开', async ({ page }) => {
  const dialog = page.getByRole('dialog', { name: welcome })
  await page.goto('/')
  await expect(page.locator('.board')).toBeVisible()
  await expect(dialog).toHaveCount(0)
  await page.goto(entry + '#review/99999/1')
  await expect(page.getByText('找不到稿件所属的项目')).toBeVisible()
  await expect(dialog).toHaveCount(0)
  await page.goto('/')
  await page.goto(entry)
  await expect(dialog).toContainText('无需 API 密钥')
  await expect(dialog).toContainText('模拟发布')
  await expect(dialog).toContainText('%LOCALAPPDATA%\\MarketFlow\\UserData')
  await expect(dialog).toContainText('系统托盘')
  await button(page, '跳过引导').click()
  await page.reload()
  await expect(page.locator('.board')).toBeVisible()
  await expect(dialog).toHaveCount(0)
  await button(page, '使用指南').click()
  await button(page, '重新打开欢迎引导').click()
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('体验虚构示例会切到正确项目并打开写稿，不生成或外发内容', async ({ page, baseURL }) => {
  const unexpected: string[] = []
  await page.route('**/*', route => {
    const request = route.request()
    if (request.method() === 'GET' && new URL(request.url()).origin === baseURL) return route.continue()
    unexpected.push(request.method() + ' ' + request.url())
    return route.abort()
  })
  await page.addInitScript(() => localStorage.setItem('mf.product', '2'))
  await page.goto(entry)
  await expect(page.locator('.topbar')).toContainText('晴格清单')
  await button(page, '体验松页笔记').click()
  await expect(page).toHaveURL(/\?desktop=1#write$/)
  await expect(page.locator('.topbar')).toContainText('松页笔记')
  await expect(page.getByLabel('写作主题')).toBeVisible()
  expect(await page.evaluate(() => localStorage.getItem('mf.product'))).toBe('1')
  expect(unexpected).toEqual([])
})

test('空库引导适配窄屏，允许打开原有新建表单并保留空库', async ({ page }) => {
  await startWithLightTheme(page)
  await page.setViewportSize({ width: 320, height: 700 })
  await page.route('**/api/products', route => route.fulfill({ json: [] }))
  await page.goto(entry)
  const dialog = page.getByRole('dialog', { name: welcome })
  await expect(dialog).toBeVisible()
  await expect(button(page, '体验松页笔记')).toHaveCount(0)
  expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
  await button(page, '新建运营项目').click()
  await expect(page.getByRole('dialog', { name: '新建运营项目' }).getByLabel('项目名称')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(button(page, '创建项目')).toBeVisible()
})

test('同名自建项目不能充当虚构示例', async ({ page }) => {
  await page.route('**/api/products', route => route.fulfill({
    json: [{ id: 1, name: '松页笔记', demo: false }],
  }))
  await page.goto(entry)
  await expect(page.getByRole('dialog', { name: welcome })).toBeVisible()
  await expect(button(page, '体验松页笔记')).toHaveCount(0)
  await button(page, '跳过引导').click()
  await expect(page.locator('.board')).toBeVisible()
})
