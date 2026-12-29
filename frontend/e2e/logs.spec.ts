import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const logs = '/api/settings/logs'
const report = logs + '/report'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const rows = (page: Page) => page.getByRole('list', { name: '日志记录' }).getByRole('listitem')
const marker = 'private-fixture-do-not-log'
const fakeTrace = 'feedfacefee1dead'

test.beforeEach(async ({ context, baseURL }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === baseURL
    ? route.continue() : route.abort())
})

// Cause a real validation failure without creating or editing any product.
async function validationTrace(page: Page) {
  const response = await page.request.post('/api/products?note=' + marker + '-query', {
    headers: { 'X-MarketFlow': '1', 'X-MarketFlow-Trace': fakeTrace, 'X-Note': marker + '-header' },
    data: { name: (marker + '-body').repeat(3) },
  })
  expect(response.status()).toBe(422)
  const trace = response.headers()['x-marketflow-trace']
  expect(trace).toMatch(/^[0-9a-f]{16}$/)
  expect(trace).not.toBe(fakeTrace)
  expect(await response.text()).not.toContain(marker)
  return trace
}

async function findTrace(page: Page, trace: string) {
  const search = page.getByLabel('搜索日志', { exact: true })
  await search.fill(trace)
  const loaded = page.waitForResponse(response => {
    const url = new URL(response.url())
    return url.pathname === logs && url.searchParams.get('q') === trace
  })
  await search.press('Enter')
  const response = await loaded
  expect(response.status()).toBe(200)
  const payload = await response.text()
  expect(payload).toContain(trace)
  expect(payload).not.toContain(marker)
  await expect(rows(page)).toHaveCount(1)
  await expect(rows(page)).toContainText(trace)
}

test('运行日志可按服务端追踪号、级别和来源定位一次请求，详情不回显私人输入', async ({ page }, info) => {
  const trace = await validationTrace(page)
  await page.goto('/#settings')
  await button(page, '运行日志').click()
  await expect(page.getByRole('heading', { name: '运行日志' })).toBeVisible()
  await findTrace(page, trace)
  const level = page.getByLabel('日志级别', { exact: true })
  const source = page.getByLabel('日志来源', { exact: true })
  const empty = page.getByText('没有符合条件的日志', { exact: true })
  await level.selectOption('error')
  await expect(empty).toBeVisible()
  await level.selectOption('warning')
  await expect(rows(page)).toContainText(trace)
  await source.selectOption('settings')
  await expect(empty).toBeVisible()
  await source.selectOption('library')
  await expect(rows(page)).toContainText(trace)
  await page.mouse.move(0, 0)
  await page.screenshot({ path: info.outputPath('logs.png'), fullPage: true, animations: 'disabled' })
  await button(page, '查看详情').click()
  const dialog = page.getByRole('dialog', { name: '日志详情' })
  await expect(dialog).toContainText(trace)
  await expect(dialog).toContainText('422')
  await expect(dialog).toContainText('validation_failed')
  await expect(dialog).not.toContainText(marker)
  await expect(dialog).not.toContainText(fakeTrace)
  await page.keyboard.press('Escape')
  await button(page, '重置筛选').click()
  await expect(page.getByLabel('搜索日志', { exact: true })).toHaveValue('')
  await expect(level).toHaveValue('')
  await expect(source).toHaveValue('')
})

test('项目列表暂时不可用时仍可查看日志并重试连接', async ({ page }) => {
  const trace = await validationTrace(page)
  await page.route('**/api/products', route => route.fulfill({
    status: 503, json: { detail: '本机数据库正忙。' }, headers: { 'X-MarketFlow-Trace': trace },
  }), { times: 1 })
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('追踪号 ' + trace)
  await findTrace(page, trace)
  await button(page, '重新连接').click()
  await expect(button(page, '工作台')).toBeVisible()
})

test('窄屏深色日志页取消导出不生成报告，确认后下载仅含匹配事件的 JSON', async ({ page }) => {
  const previous = await validationTrace(page)
  const trace = await validationTrace(page)
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.setViewportSize({ width: 320, height: 840 })
  const exports: unknown[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname === report) exports.push(request.postDataJSON())
  })
  await page.goto('/#settings/logs')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await findTrace(page, trace)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  const open = button(page, '导出诊断报告')
  const dialog = page.getByRole('dialog', { name: '导出诊断报告' })
  await open.click()
  await expect(dialog).toBeVisible()
  expect(await dialog.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0)
  await dialog.getByRole('button', { name: '取消' }).click()
  await expect(dialog).toHaveCount(0)
  expect(exports).toEqual([])
  await open.click()
  const downloaded = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '确认导出' }).click()
  const file = await downloaded
  expect(file.suggestedFilename()).toMatch(/^marketflow-diagnostics-.*\.json$/)
  expect(exports).toEqual([{ confirmed: true, filters: expect.objectContaining({ q: trace }) }])
  const text = await readFile(await file.path(), 'utf8')
  for (const value of [previous, marker, fakeTrace]) expect(text).not.toContain(value)
  expect(JSON.parse(text).events).toEqual([
    expect.objectContaining({ trace_id: trace, code: 'validation_failed', status: 422 }),
  ])
})
