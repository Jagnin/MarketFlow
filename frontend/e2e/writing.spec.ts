import { expect, test, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

test('直达写稿页，预览创作要求与选材', async ({ page }, info) => {
  await page.setViewportSize({ width: 1366, height: 850 })
  await page.goto('/#write')
  await page.getByLabel('写作主题').fill('没有网络时，如何记录课堂笔记？')
  await page.getByLabel('目标平台').selectOption('小红书')
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  await page.locator('.excerpt').filter({ hasText: '暂不支持跨设备同步' }).click()
  await expect(button(page, '生成模板草稿')).toBeEnabled()
  await page.screenshot({ path: info.outputPath('writer.png'), fullPage: true })
  await button(page, '项目资料').click()
  await page.reload()
  await expect(page.getByRole('article')).toContainText('松页笔记')
})

test('从历史资料写稿，换版清空选段，草稿按项目保存', async ({ page, baseURL }) => {
  const external: string[] = []
  page.on('request', req => {
    if (new URL(req.url()).origin !== baseURL) external.push(req.url())
  })
  await page.goto('/#library')
  await page.getByLabel('资料版本').selectOption('1')
  await button(page, '用这版写稿').click()
  const submit = button(page, '生成模板草稿')
  await expect(submit).toBeDisabled()
  await expect(page.getByLabel('依据版本')).toHaveValue('1')
  await button(page, 'AI 模型').click()
  await expect(page.getByRole('dialog')).toContainText('.env.example')
  await expect(page.getByRole('link', { name: '系统设置' })).toHaveAttribute('href', '#settings')
  await expect(button(page, '查询模型列表')).toHaveCount(0)
  await button(page, '知道了').click()
  await page.getByLabel('写作主题').fill('课堂笔记可以导出吗？')
  await page.getByLabel('目标平台').selectOption('微信公众号')
  await page.getByLabel('稿件类型').selectOption('短文')
  const excerpt = page.locator('.excerpt').filter({ hasText: '支持将单篇笔记' })
  await excerpt.click()
  await expect(submit).toBeEnabled()
  await page.getByLabel('依据版本').selectOption('2')
  await expect(excerpt).toContainText('纯文本')
  await expect(submit).toBeDisabled()
  await page.getByLabel('依据版本').selectOption('1')
  await excerpt.click()
  await submit.click()
  await expect(page.locator('.draft-reader')).toContainText('本地模板 · 未调用 AI')
  await expect(page.locator('.draft-body')).toContainText('Markdown 文件')
  await expect(page.locator('.draft-body')).not.toContainText('纯文本')
  await expect(page.locator('.draft-reader')).toContainText('微信公众号 · 短文')
  await expect(page.locator('.quote')).toContainText('行 11')
  await expect(page.locator('.older')).toContainText('仍引用 v1')
  await page.reload()
  await button(page, 'AI 写稿').click()
  await page.getByRole('button', { name: /生成记录/ }).click()
  await expect(page.locator('.draft-reader')).toContainText('课堂笔记')
  await button(page, '晴格清单').click()
  await button(page, 'AI 写稿').click()
  await button(page, '生成记录 0').click()
  await expect(page.getByText('还没有草稿')).toBeVisible()
  expect(external).toEqual([])
})

test('模拟付费弹窗，取消不发请求，勾选确认后仅发送票据', async ({ page }) => {
  let confirmations = 0
  const ticket = 'fake'.repeat(10)
  const budget = { daily_limit: 1000000, monthly_limit: 20000000, today: 0, month: 0, held: 0 }
  const draft = {
    id: 27, topic: '复习心得', channel: '通用', kind: '短帖', audience: '大学生',
    created_at: '2026-12-26T09:00:00+08:00', model: 'deepseek-flash',
    number: 2, latest: 2, source: '示例', filename: 'guide-update.md',
    excerpts: [{ line: 7, text: '断网时可以新建和编辑本机笔记。' }],
    body: '<img src="https://example.invalid/picture"> 模拟正文',
    cost_micro: 740, input_tokens: 170, output_tokens: 50,
  }
  // Intercept every writing endpoint in this test. The server also forces offline mode.
  await page.route('**/api/products/1/drafts**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/drafts')) {
      return route.fulfill({ json: { enabled: true, budget, drafts: confirmations ? [draft] : [] } })
    }
    if (path.endsWith('/preview')) {
      expect(route.request().postDataJSON().blocks).toEqual([3])
      return route.fulfill({ json: {
        ticket, model: draft.model, estimate_micro: 13000, max_tokens: 1200, budget,
        messages: [{ role: 'system', content: '写作要求' }, { role: 'user', content: '复习心得 · 断网时可以新建' }],
      } })
    }
    if (path.endsWith('/confirm')) {
      expect(route.request().postDataJSON()).toEqual({ ticket, confirm_charge: true })
      confirmations++
    } else expect(path).toMatch(/\/27$/)
    return route.fulfill({ json: draft })
  })
  await page.goto('/')
  await button(page, 'AI 写稿').click()
  await page.getByLabel('写作主题').fill('复习心得')
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  await button(page, '预览内容与费用').click()
  await expect(page.getByRole('dialog')).toContainText('¥0.013')
  const pay = button(page, '确认付费生成')
  await expect(pay).toBeDisabled()
  await button(page, '取消').click()
  expect(confirmations).toBe(0)
  await button(page, '预览内容与费用').click()
  await page.getByRole('checkbox').check()
  await pay.click()
  await expect(page.locator('.draft-reader')).toContainText('模拟正文')
  await expect(page.locator('.draft-reader img')).toHaveCount(0)
  await expect(page.locator('.draft-reader')).toContainText('¥0.00074')
  expect(confirmations).toBe(1)
})

test('写稿页适配明暗与窄屏，选满后仍可取消', async ({ page }) => {
  await startWithLightTheme(page)
  await page.goto('/')
  await button(page, '深色模式').click()
  await button(page, 'AI 写稿').click()
  const items = page.locator('.excerpt')
  for (let i = 0; i < 5; i++) await items.nth(i).click()
  await expect(items.nth(5)).toBeDisabled()
  await items.first().click()
  await expect(items.nth(5)).toBeEnabled()
  for (const width of [1440, 1024, 961, 768, 540, 390, 320]) {
    await page.setViewportSize({ width, height: 860 })
    await expect(page.locator('.composer')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await page.getByLabel('依据文件').selectOption({ label: 'faq.md' })
  await expect(page.getByText('已选 0 / 5')).toBeVisible()
})
