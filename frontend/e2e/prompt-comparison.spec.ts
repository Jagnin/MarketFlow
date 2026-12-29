import { expect, test, type Page } from '@playwright/test'
import { button } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'
import type { Draft } from '../src/features/writing/api'

const created_at = '2026-12-25T10:30:00+08:00'
const original: Draft = {
  id: 3, topic: '课堂笔记', channel: '小红书', kind: '短帖', audience: '学生',
  model: 'local:fixture', created_at, filename: 'notes.md', source: '演示文档',
  excerpts: [{ line: 3, text: '离线可用。' }], number: 1, latest: 2,
  body: '先写下今天的课名。', input_tokens: null, output_tokens: null, cost_micro: 0,
  prompt_versions: { writing: 2, platform: 1 },
}
const legacy = { ...original, id: 6, prompt_versions: null }
const template = { ...original, id: 5, model: 'mock', prompt_versions: null }
const changed: Draft = {
  ...original, id: 4, topic: '课后整理', channel: 'B站', kind: '短文', audience: '教师',
  model: 'kimi:fixture', body: '课后整理示例', number: 2, excerpts: [{ line: 5, text: '仅限本机。' }],
  prompt_versions: { writing: 0, platform: 1 },
}
const earlier = {
  ...original, id: 2, body: '<img src="https://example.invalid/old.png"> 课堂速记',
  prompt_versions: { writing: 1, platform: 1 },
}

async function compare(page: Page, baseURL: string | undefined, drafts: Draft[]) {
  const blocked: string[] = []
  const reads = new Set<number>()
  const slots = [
    { scope: 'writing', channel: null, active: 2, revision: 2, versions: [
      { number: 2, name: '简练开场', content: '首句用动词。', created_at },
      { number: 1, name: '问题开场', content: '先问一个问题。', created_at },
    ] },
    { scope: 'planning', channel: null, active: 0, revision: 0, versions: [] },
    ...['小红书', 'B站', '抖音', '微信公众号', 'X', '通用'].map(channel => ({
      scope: 'platform', channel, active: 1, revision: 1,
      versions: [{ number: 1, name: channel + '用语', content: channel + '示例要求', created_at }],
    })),
  ]
  await page.route('**/*', route => {
    const req = route.request()
    const url = new URL(req.url())
    if (url.origin !== baseURL || req.method() !== 'GET') {
      blocked.push(req.method() + ' ' + url.pathname)
      return route.abort()
    }
    if (url.pathname === '/api/products/1/prompts') return route.fulfill({ json: slots })
    if (url.pathname === '/api/products/1/drafts') {
      const records = drafts.map(({ id, topic, channel, kind, model, created_at, prompt_versions }) =>
        ({ id, topic, channel, kind, model, created_at, prompt_versions }))
      return route.fulfill({ json: { enabled: false, drafts: records } })
    }
    const id = Number(url.pathname.match(/^\/api\/products\/1\/drafts\/(\d+)$/)?.[1])
    if (id) {
      reads.add(id)
      return route.fulfill({ json: drafts.find(d => d.id === id) })
    }
    return route.continue()
  })
  await page.goto('/#prompts')
  await button(page, '初稿对比').click()
  return { blocked, reads }
}

test('只读对照同主题历史初稿，提示词按版本和平台定位并提醒其他差异', async ({ page, baseURL }) => {
  const { blocked, reads } = await compare(page, baseURL, [legacy, template, changed, original, earlier])
  const a = page.getByRole('region', { name: '初稿 A 原文' })
  const b = page.getByRole('region', { name: '初稿 B 原文' })
  await expect(a).toContainText(original.body)
  await expect(b).toContainText(earlier.body)
  await expect(b.locator('img')).toHaveCount(0)
  expect(reads).toEqual(new Set([3, 2]))
  await expect(page.getByLabel('初稿 A', { exact: true }).locator('option')).toHaveCount(3)
  await expect(page.getByLabel('初稿 B', { exact: true }).locator('option[value="3"]')).toBeDisabled()
  await button(page, '提示词正文').click()
  await button(page, '资料选段').click()
  await expect(a).toContainText('首句用动词。')
  await expect(b).toContainText('问题开场')
  await expect(b).toContainText('先问一个问题。')
  await expect(b).toContainText('小红书示例要求')
  await expect(b).toContainText('第 3 行 · 离线可用。')
  await page.getByLabel('初稿 B', { exact: true }).selectOption('4')
  await expect(b).toContainText('B站示例要求')
  await expect(b).toContainText('内置规则')
  await expect(b).toContainText('第 5 行 · 仅限本机。')
  await expect(page.locator('.comparison-notice')).toContainText('主题、平台、稿型、受众、模型、资料版本或来源、资料选段不同')
  await page.setViewportSize({ width: 320, height: 720 })
  await expect(b).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  expect(blocked).toEqual([])
})

test('对比不推测旧稿和本地模板的提示词，单稿不请求详情', async ({ page, baseURL }) => {
  await startWithLightTheme(page)
  const { blocked, reads } = await compare(page, baseURL, [legacy, template, original])
  await expect(page.getByText('还需要 1 份可对比的初稿')).toBeVisible()
  await expect(page.getByText(/本地模板和未记录版本的旧稿/)).toBeVisible()
  expect(reads.size).toBe(0)
  expect(blocked).toEqual([])
})
