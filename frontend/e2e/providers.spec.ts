import { expect, test, type Page } from '@playwright/test'
import type { ProviderInfo } from '../src/features/providers/types'
import type { Overview } from '../src/features/settings/api'

const settings = '/api/settings'
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const choose = (page: Page, name: string) => page.getByRole('radio', { name, exact: true })
const planning = (page: Page) => page.getByLabel('图文策划模型', { exact: true })

const model = { local: false, configured: true, problem: '', input_rate: 1.25, output_rate: 4.5 }
const offline = { ...model, local: true, input_rate: 0, output_rate: 0 }
const providers: ProviderInfo[] = [
  { ...offline, id: 'mock', name: '本机模板', model: 'mock', destination: '' },
  { ...model, id: 'deepseek', name: 'DeepSeek', model: 'deepseek-flash', destination: 'https://text.invalid' },
  { ...model, id: 'kimi', name: 'Kimi', model: 'kimi-demo', destination: 'https://kimi.invalid/v1' },
  { ...model, id: 'compatible', name: '兼容接口', configured: false, model: '', destination: '', problem: '请先配置接口' },
  { ...offline, id: 'local', name: '本地模型', model: 'local-demo', destination: 'http://127.0.0.1:20001/v1' },
]

test.beforeEach(async ({ context, baseURL }) => {
  await context.route('**/*', route => {
    const request = route.request()
    const url = new URL(request.url())
    return request.method() === 'GET' && url.origin === baseURL ? route.continue() : route.abort()
  })
})

async function simulate(page: Page) {
  const base: Overview = await (await page.request.get(settings)).json()
  const defaults = { ...base.defaults, generator: 'mock' as const, planning_generator: null }
  let state: Overview = { ...base, providers, defaults, effective: defaults }
  const writes: unknown[] = []
  await page.route('**/api/settings', route => {
    if (route.request().method() === 'POST') {
      const body = route.request().postDataJSON()
      writes.push(body)
      state = { ...state, effective: body.preferences ?? defaults, customized: !!body.preferences, version: 'next' }
    }
    return route.fulfill({ json: state })
  })
  const checks: { path: string; body: unknown }[] = []
  await page.route('**/api/settings/providers/*/check', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    checks.push({ path, body: request.postDataJSON() })
    if (path.endsWith('/deepseek/check')) {
      return route.fulfill({ status: 409, json: { detail: '模型配置已变化，请刷新设置。' } })
    }
    return route.fulfill({ json: { model: path.endsWith('/local/check') ? 'local-demo' : 'kimi-demo' } })
  })
  await page.goto('/#settings')
  await expect(choose(page, '本机模板')).toBeChecked()
  return { writes, checks, version: base.version, defaults }
}

test('独立指定写稿和图文策划模型，撤销保留原值，保存仅发送偏好', async ({ page }, info) => {
  const { writes, checks, version, defaults } = await simulate(page)
  await expect(page.getByRole('radio')).toHaveCount(5)
  await expect(choose(page, '兼容接口')).toBeDisabled()
  await button(page, '兼容接口 配置说明').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('COMPATIBLE_BASE_URL')
  await expect(dialog).toContainText('COMPATIBLE_INPUT_RATE')
  await button(page, '知道了').click()
  const save = button(page, '保存设置')
  await planning(page).selectOption('local')
  await expect(save).toBeEnabled()
  await button(page, '撤销修改').click()
  await expect(planning(page)).toHaveValue('')
  await expect(save).toBeDisabled()
  await choose(page, 'Kimi').check()
  await expect(planning(page).locator('option:checked')).toHaveText('跟随写稿（Kimi）')
  await planning(page).selectOption('local')
  await button(page, '数据备份').click()
  await button(page, '模型与预算').click()
  await expect(planning(page)).toHaveValue('local')
  await expect(choose(page, 'Kimi')).toBeChecked()
  await expect(page.getByText(/输入 ¥1\.25 · 输出 ¥4\.5/).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('providers.png'), fullPage: true, animations: 'disabled' })
  await save.click()
  await expect(page.getByText('设置已保存', { exact: true })).toBeVisible()
  await page.reload()
  await expect(choose(page, 'Kimi')).toBeChecked()
  await expect(planning(page)).toHaveValue('local')
  expect(writes).toEqual([{ version, preferences: { ...defaults, generator: 'kimi', planning_generator: 'local' } }])
  expect(checks).toEqual([])
})

test('模型查询显示目标、单独确认和校验结果，过期设置禁止重发，窄屏可用', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 844 })
  await page.emulateMedia({ colorScheme: 'dark' })
  const { writes, checks, version } = await simulate(page)
  const dialog = page.getByRole('dialog')
  const query = button(page, 'Kimi 查询模型')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await query.click()
  await expect(dialog).toContainText('https://kimi.invalid/v1/models')
  await expect(dialog).toContainText('密钥')
  expect(await dialog.evaluate(node => node.scrollWidth - node.clientWidth)).toBeLessThanOrEqual(0)
  await button(page, '取消').click()
  expect(checks).toEqual([])
  await query.click()
  await button(page, '确认查询').click()
  await expect(dialog).toContainText('尚未验证实际生成能力')
  await button(page, '关闭窗口').click()
  await expect(page.getByText('已在模型列表中找到', { exact: true })).toBeVisible()
  await button(page, '本地模型 查询模型').click()
  await expect(dialog).toContainText('不附带密钥')
  await button(page, '确认查询').click()
  await expect(dialog).toContainText('列表中包含此模型')
  await button(page, '关闭窗口').click()
  await button(page, 'DeepSeek 查询模型').click()
  await button(page, '确认查询').click()
  await expect(dialog.getByRole('alert')).toContainText('配置已变化')
  await expect(button(page, '确认查询')).toHaveCount(0)
  await button(page, '关闭窗口').click()
  await expect(choose(page, '本机模板')).toBeChecked()
  await expect(button(page, '保存设置')).toBeDisabled()
  expect(writes).toEqual([])
  expect(checks).toEqual(['kimi', 'local', 'deepseek'].map(id => ({
    path: settings + '/providers/' + id + '/check', body: { version, confirmed: true },
  })))
})
