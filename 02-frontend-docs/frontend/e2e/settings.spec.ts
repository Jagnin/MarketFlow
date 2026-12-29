import { expect, test, type Page } from '@playwright/test'
import type { Backup, Overview } from '../src/features/settings/api'

const settings = '/api/settings'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const daily = (page: Page) => page.getByLabel('每日上限（元）', { exact: true })
const monthly = (page: Page) => page.getByLabel('每月上限（元）', { exact: true })

async function overview(page: Page): Promise<Overview> {
  const response = await page.request.get(settings)
  expect(response.ok()).toBeTruthy()
  return response.json()
}

// The Playwright server uses one disposable workspace for the entire suite.
async function restoreDefaults(page: Page) {
  const state = await overview(page)
  if (!state.customized) return
  const restored = await page.request.post(settings, {
    headers: { 'X-MarketFlow': '1' }, data: { version: state.version, preferences: null },
  })
  expect(restored.ok()).toBeTruthy()
}

test.beforeEach(async ({ context, baseURL }) => {
  await context.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL && !url.pathname.endsWith('/check-key')) return route.continue()
    return route.abort()
  })
})

test('全局预算遵守配置上限，保存会更新两个产品，恢复默认需再次确认', async ({ page }, info) => {
  const initial = await overview(page)
  expect(initial.customized).toBe(false)
  await page.goto('/')
  await button(page, '系统设置').click()
  await expect(page).toHaveURL(/#settings$/)
  await expect(page.getByRole('heading', { name: '系统设置', level: 1 })).toBeVisible()
  await expect(page.getByRole('radio', { name: '本机模板' })).toBeChecked()
  await expect(page.getByRole('radio', { name: 'DeepSeek' })).toBeDisabled()
  await expect(page.getByRole('switch', { name: '启用本机绘图' })).toBeDisabled()
  const save = button(page, '保存设置')
  await expect(save).toBeDisabled()
  await page.mouse.move(0, 0)
  await page.screenshot({ path: info.outputPath('settings.png'), fullPage: true, animations: 'disabled' })
  await daily(page).fill('1.01')
  await expect(save).toBeDisabled()
  await daily(page).fill('0.25')
  await monthly(page).fill('3.50')
  try {
    await save.click()
    await expect(page.getByText(/设置已保存/)).toBeVisible()
    await page.reload()
    await expect(daily(page)).toHaveValue('0.25')
    await expect(monthly(page)).toHaveValue('3.50')
    for (const id of [1, 2]) {
      const desk = await page.request.get('/api/products/' + id + '/drafts')
      expect((await desk.json()).budget).toMatchObject({ daily_limit: 250000, monthly_limit: 3500000 })
    }
    const dialog = page.getByRole('dialog', { name: '恢复默认设置' })
    await button(page, '恢复默认').click()
    await dialog.getByRole('button', { name: '取消' }).click()
    expect((await overview(page)).customized).toBe(true)
    await button(page, '恢复默认').click()
    await dialog.getByRole('button', { name: '确认恢复' }).click()
    await expect(page.getByText(/已恢复默认设置/)).toBeVisible()
    expect(await overview(page)).toMatchObject({ customized: false, effective: initial.defaults })
  } finally {
    await restoreDefaults(page)
  }
})

test('两个窗口同时编辑，旧版本提交保留输入，离开与刷新都要确认', async ({ page, context }) => {
  const peer = await context.newPage()
  await Promise.all([page.goto('/#settings'), peer.goto('/#settings')])
  await daily(peer).fill('0.37')
  peer.once('dialog', prompt => prompt.dismiss())
  await button(peer, '工作台').click()
  await expect(peer).toHaveURL(/#settings$/)
  await expect(daily(peer)).toHaveValue('0.37')
  await daily(page).fill('0')
  try {
    await button(page, '保存设置').click()
    await expect(page.getByText(/设置已保存/)).toBeVisible()
    const conflict = peer.waitForResponse(r =>
      new URL(r.url()).pathname === settings && r.request().method() === 'POST')
    await button(peer, '保存设置').click()
    expect((await conflict).status()).toBe(409)
    await expect(peer.getByRole('alert')).toBeVisible()
    await expect(daily(peer)).toHaveValue('0.37')
    expect((await overview(page)).effective.daily_limit).toBe(0)
    peer.once('dialog', prompt => prompt.accept())
    await button(peer, '刷新设置').click()
    await expect(daily(peer)).toHaveValue('0.00')
    await expect(button(peer, '保存设置')).toBeDisabled()
  } finally {
    await restoreDefaults(page)
    await peer.close()
  }
})

test('手动创建并校验本机备份，系统诊断只在用户请求时运行', async ({ page }) => {
  const requests: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET' || path.endsWith('/diagnostics')) requests.push(path)
  })
  await page.goto('/#settings')
  await button(page, '数据备份').click()
  const dialog = page.getByRole('dialog', { name: '创建本机备份' })
  await button(page, '创建备份').click()
  await dialog.getByRole('button', { name: '取消' }).click()
  expect(requests).toEqual([])
  await button(page, '创建备份').click()
  const created = page.waitForResponse(r =>
    new URL(r.url()).pathname === settings + '/backups' && r.request().method() === 'POST')
  await dialog.getByRole('button', { name: '确认创建' }).click()
  const response = await created
  expect(response.status()).toBe(201)
  const backup: Backup = await response.json()
  expect(backup.size_bytes).toBeGreaterThan(0)
  await expect(page.getByText(/备份已创建/)).toBeVisible()
  await page.reload()
  await button(page, '数据备份').click()
  await expect(page.getByText(backup.name, { exact: true })).toBeVisible()
  const checked = page.waitForResponse('**/api/settings/backups/verify')
  await button(page, '校验').first().click()
  expect((await checked).request().postDataJSON()).toEqual({ name: backup.name })
  await expect(page.getByText(/校验通过/)).toBeVisible()
  await button(page, '系统诊断').click()
  expect(requests).toEqual([settings + '/backups', settings + '/backups/verify'])
  await button(page, '运行诊断').click()
  await expect(page.getByText(/诊断通过/)).toBeVisible()
  expect(requests.at(-1)).toBe(settings + '/diagnostics')
})

test('空产品工作区也能打开系统设置，深色窄屏各面板无横向溢出', async ({ page }) => {
  await page.route('**/api/products', route => route.fulfill({ json: [] }))
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.setViewportSize({ width: 320, height: 840 })
  await page.goto('/#settings')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await expect(daily(page)).toBeVisible()
  const fits = async () => expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await fits()
  await button(page, '数据备份').click()
  await expect(button(page, '创建备份')).toBeVisible()
  await fits()
  await button(page, '系统诊断').click()
  await button(page, '运行诊断').click()
  await expect(page.getByText(/诊断通过/)).toBeVisible()
  await fits()
})

test('已配置模型时切换模板和绘图仅提交允许的本机选项', async ({ page }) => {
  const base = await overview(page)
  const defaults = { ...base.defaults, generator: 'deepseek' as const, local_art: true }
  const providers = base.providers?.map(item => item.id === 'deepseek' ? { ...item, configured: true, problem: '' } : item)
  const snapshot = { ...base, providers, defaults, effective: defaults, installed: true }
  const writes: string[] = []
  page.on('request', request => {
    if (request.method() !== 'GET') writes.push(new URL(request.url()).pathname)
  })
  await page.route('**/api/settings', route => {
    if (route.request().method() === 'GET') return route.fulfill({ json: snapshot })
    const body = route.request().postDataJSON()
    expect(body).toEqual({
      version: base.version, preferences: { ...defaults, generator: 'mock', local_art: false },
    })
    return route.fulfill({ json: { ...snapshot, customized: true, effective: body.preferences } })
  })
  await page.goto('/#settings')
  await expect(page.getByRole('radio', { name: 'DeepSeek' })).toBeChecked()
  await expect(page.getByText(/已配置，未联网验证/)).toBeVisible()
  const local = page.getByRole('switch', { name: '启用本机绘图' })
  await expect(local).toBeChecked()
  await local.click()
  await expect(local).not.toBeChecked()
  await page.getByRole('radio', { name: '本机模板' }).check()
  await expect(page.getByText(/当前付费预览会失效/)).toBeVisible()
  await button(page, '数据备份').click()
  await button(page, '模型与预算').click()
  await expect(local).not.toBeChecked()
  await button(page, '保存设置').click()
  await expect(page.getByText(/设置已保存/)).toBeVisible()
  expect(writes).toEqual([settings])
})
