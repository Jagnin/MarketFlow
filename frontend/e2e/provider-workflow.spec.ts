import { expect, test } from '@playwright/test'
import type { ProviderInfo } from '../src/features/providers/types'
import { body, button, setup, title } from './publishingFixture'

const budget = { daily_limit: 1_000_000, monthly_limit: 20_000_000, today: 0, month: 0, held: 0 }
const kimi: ProviderInfo = {
  id: 'kimi', name: 'Kimi', model: 'fixture-text', destination: 'https://text.example.invalid/v1',
  local: false, input_rate: 3.5, output_rate: 12, configured: true, problem: '',
}
const local: ProviderInfo = {
  id: 'local', name: '本地模型', model: 'fixture-model:small', destination: 'http://127.0.0.1:11434/v1',
  local: true, input_rate: 0, output_rate: 0, configured: true, problem: '',
}
const messages = [{ role: 'system', content: '教学测试' }, { role: 'user', content: body }]

test.beforeEach(async ({ context, baseURL }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === baseURL
    ? route.continue() : route.abort())
})

test('写稿重新读取供应商保留输入，确认页按预览显示目的地址和费率', async ({ page }) => {
  const writes: string[] = []
  let provider: ProviderInfo = {
    ...kimi, id: 'deepseek', name: 'DeepSeek', model: 'deepseek-flash', destination: 'https://api.deepseek.com',
  }
  await page.route('**/api/products/1/drafts**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (request.method() !== 'GET') writes.push(path)
    if (path.endsWith('/drafts')) return route.fulfill({ json: { enabled: true, provider, budget, drafts: [] } })
    if (path.endsWith('/check-key')) {
      expect(request.postDataJSON()).toEqual({})
      return route.fulfill({ json: { model: provider.model } })
    }
    expect(path).toMatch(/\/preview$/)
    return route.fulfill({ json: {
      provider, ticket: 'fixture-ticket', model: provider.model, estimate_micro: 15_000, max_tokens: 1200, messages, budget,
    } })
  })
  await page.goto('/#write')
  await page.getByLabel('写作主题').fill(title)
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  await button(page, '模型配置与验证').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('api.deepseek.com')
  expect(writes).toEqual([])
  await button(page, '查询模型列表').click()
  await expect(dialog).toContainText('验证通过')
  provider = kimi
  await button(page, '重新读取模型').click()
  await expect(button(page, 'Kimi')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('写作主题')).toHaveValue(title)
  await button(page, '模型配置与验证').click()
  await expect(button(page, '查询模型列表')).toHaveCount(0)
  await button(page, '知道了').click()
  await button(page, '预览内容与费用').click()
  await expect(dialog).toContainText(kimi.destination)
  await expect(dialog).toContainText('输入 ¥3.5')
  await expect(dialog).toContainText('输出 ¥12')
  await expect(dialog).not.toContainText('DeepSeek')
  await expect(button(page, '确认付费生成')).toBeDisabled()
  await button(page, '取消').click()
  expect(writes).toEqual(['/api/products/1/drafts/check-key', '/api/products/1/drafts/preview'])
})

test('本机策划显示本机服务地址和零元说明，确认前不发出推理请求', async ({ page }, info) => {
  const { draft } = await setup(page, '本地推理 · 松页笔记 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书')
  const confirmations: unknown[] = []
  await page.route('**/plan?revision=*', r => r.fulfill({ json: { enabled: true, plan: null, provider: local } }))
  await page.route('**/plan/preview', r => r.fulfill({ json: {
    provider: local, model: local.model, ticket: 'test-local', max_tokens: 1200, estimate_micro: 0, messages, budget,
  } }))
  await page.route('**/plan/confirm', route => {
    confirmations.push(route.request().postDataJSON())
    return route.fulfill({ json: {
      model: 'local:' + local.model, cost_micro: 0, input_tokens: null, output_tokens: null,
      pages: [{ heading: '本机策划', caption: '确认后调用', prompt: '窗前的纸质笔记本' }],
    } })
  })
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.setViewportSize({ width: 320, height: 850 })
  await page.goto(url)
  await button(page, 'AI 图文策划').click()
  await button(page, '预览 本地模型 策划请求').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText(local.destination)
  await expect(dialog).toContainText('本机推理 ¥0.00')
  await expect(dialog).not.toContainText('按量计费')
  expect(await dialog.evaluate(d => d.scrollWidth - d.clientWidth)).toBeLessThanOrEqual(0)
  const run = button(page, '确认本机策划')
  await expect(run).toBeDisabled()
  await dialog.getByRole('checkbox').check()
  expect(confirmations).toEqual([])
  await run.click()
  await expect(dialog.getByLabel('图上标题', { exact: true })).toHaveValue('本机策划')
  await expect(dialog).toContainText('本地模型 · ' + local.model)
  await expect(dialog).not.toContainText('用量待核对')
  expect(confirmations).toEqual([{ ticket: 'test-local', confirm_charge: true }])
})
