import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

async function workspace(page: Page, name: string) {
  const { root } = await setup(page, name)
  await page.addInitScript(id => localStorage.setItem('mf.product', id), root.split('/').pop()!)
  return root + '/intelligence'
}

const click = (page: Page, title: string) => button(page, title).click()
const sample = {
  title: '课堂断网时如何记笔记', category: '用户需求', observed_on: '2020-05-11',
  source: 'https://marketflow.example/notes', summary: '虚构访谈中，有同学希望断网时也能记笔记，下课后再导出。',
}

test('手动情报和项目资料生成本机选题，核对来源后收藏、排期并带入写稿', async ({ page }, info) => {
  const root = await workspace(page, '松页笔记 · 情报演练')
  const external: string[] = []
  await page.route('https://marketflow.example/**', route => {
    external.push(route.request().url())
    return route.abort()
  })
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.goto('/#intelligence')
  await expect(button(page, '本地模板生成')).toBeDisabled()
  await expect(button(page, '预览 AI 选题')).toHaveCount(0)
  await click(page, '录入情报')
  await page.getByLabel('情报分类').selectOption(sample.category)
  await page.getByLabel('情报标题').fill(sample.title)
  await page.getByLabel('来源', { exact: true }).fill(sample.source)
  await page.getByLabel('情报摘要').fill(sample.summary)
  await click(page, '保存情报')
  await expect(page.getByRole('checkbox', { name: sample.title })).toBeChecked()
  await click(page, '录入情报')
  await page.getByLabel('情报分类').selectOption('产品更新')
  await click(page, '从项目资料摘录')
  await page.getByRole('button', { name: /离线编辑，单篇导出/ }).click()
  await expect(page.getByLabel('来源', { exact: true })).toHaveValue(/notes\.md/)
  await page.getByLabel('情报标题').fill('离线编辑与单篇导出')
  await click(page, '保存情报')
  await expect(page.getByText('已选 2 / 5')).toBeVisible()
  await page.getByLabel('目标平台').selectOption('微信公众号')
  await page.getByLabel('目标读者').fill('大学新生')
  await click(page, '本地模板生成')
  const ideas = page.locator('.intel-idea')
  await expect(ideas).toHaveCount(3)
  await page.screenshot({ path: info.outputPath('intelligence.png'), animations: 'disabled' })
  const combined = ideas.filter({ hasText: '参考情报 · 2 条' })
  await combined.locator('summary').click()
  await expect(combined.locator('.intel-citation')).toHaveCount(2)
  await expect(combined).toContainText(sample.summary)
  const topic = await combined.locator('h3').innerText()
  await combined.getByRole('button', { name: '收藏' }).click()
  await expect(ideas).toHaveCount(2)
  await click(page, '已收藏')
  await click(page, '加入日历')
  const scheduled = await page.getByLabel('计划时间（北京时间）').inputValue()
  await click(page, '确认加入日历')
  await expect(page.getByText(/已加入内容日历/)).toBeVisible()
  const calendar = await (await page.request.get(root.replace('/intelligence', '/calendar'))).json()
  expect(calendar.plans).toHaveLength(1)
  expect(calendar.plans[0]).toMatchObject({ topic, planned_at: scheduled, kind: '短文', channel: '微信公众号' })
  await click(page, scheduled.replace('T', ' '))
  await expect(page).toHaveURL(/#calendar$/)
  await expect(page.getByText(topic, { exact: true }).first()).toBeVisible()
  await click(page, '市场情报')
  await click(page, '已收藏')
  await click(page, '去写稿')
  await expect(page.getByLabel('写作主题')).toHaveValue(topic)
  await expect(page.getByLabel('目标读者')).toHaveValue('大学新生')
  await expect(page.locator('.calendar-origin')).toContainText(scheduled.replace('T', ' '))
  expect(external).toEqual([])
})

test('在窄屏中搜索、归档、恢复线索，历史引用不随归档丢失', async ({ page }, info) => {
  const root = await workspace(page, '情报窄屏演练')
  await startWithLightTheme(page)
  await page.setViewportSize({ width: 320, height: 800 })
  await page.request.post(root + '/signals', { headers, data: sample })
  await page.goto('/#intelligence')
  await page.getByLabel('搜索情报').fill('不存在')
  await click(page, '清除筛选')
  await page.getByRole('checkbox', { name: sample.title }).check()
  await page.getByLabel('目标读者').fill('大学生')
  await click(page, '本地模板生成')
  const ideas = page.locator('.intel-idea')
  await expect(ideas).toHaveCount(3)
  await click(page, '归档情报 ' + sample.title)
  await expect(page.getByText('已选 0 / 5')).toBeVisible()
  await ideas.first().locator('summary').click()
  await expect(ideas.first().locator('.intel-citation')).toContainText('已归档')
  await click(page, '已归档')
  await click(page, '恢复情报 ' + sample.title)
  await click(page, '返回情报库')
  await expect(page.getByRole('checkbox', { name: sample.title })).toBeVisible()
  await button(page, '忽略').first().click()
  await expect(ideas).toHaveCount(2)
  await click(page, '已忽略')
  await click(page, '恢复候选')
  await expect(ideas).toHaveCount(0)
  await click(page, '候选')
  await expect(ideas).toHaveCount(3)
  await page.evaluate(() => window.scrollTo(0, 0))
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  expect(await page.locator('.intel-idea .button').evaluateAll(buttons =>
    buttons.every(b => b.scrollWidth <= b.clientWidth))).toBe(true)
  await page.screenshot({ path: info.outputPath('intelligence-mobile.png'), animations: 'disabled', fullPage: true })
})

test('AI 选题先预览费用与内容，取消不发送，确认过期后不自动重试', async ({ page }) => {
  const root = await workspace(page, '情报预览演练')
  const response = await page.request.post(root + '/signals', { headers, data: sample })
  const desk = await response.json()
  const provider = { name: '模拟服务', id: 'compatible', destination: 'https://provider.example', local: false,
    model: 'test', input_rate: 1, output_rate: 2 }
  const calls: string[] = []
  await page.route('**' + root, route => route.fulfill({ json: { ...desk, provider } }))
  await page.route('**' + root + '/preview', route => {
    calls.push('preview')
    expect(route.request().postDataJSON().signal_ids).toEqual([desk.signals[0].id])
    return route.fulfill({ json: { ticket: 'test-ticket', provider, model: '模拟模型',
      messages: [{ role: 'system', content: '要求' }, { role: 'user', content: sample.summary }],
      max_tokens: 200, estimate_micro: 100, budget: { daily_limit: 1000, monthly_limit: 2000, today: 0, month: 0, held: 0 } } })
  })
  await page.route('**' + root + '/confirm', route => {
    calls.push('confirm')
    expect(route.request().postDataJSON()).toEqual({ ticket: 'test-ticket', confirm_charge: true })
    return route.fulfill({ status: 409, json: { detail: '确认已失效' } })
  })
  await page.goto('/#intelligence')
  await page.getByRole('checkbox', { name: sample.title }).check()
  await page.getByLabel('目标读者').fill('大学生')
  await click(page, '预览 AI 选题')
  await expect(button(page, '确认付费生成选题')).toBeDisabled()
  await expect(page.getByRole('dialog')).toContainText(sample.summary)
  await click(page, '取消')
  expect(calls).toEqual(['preview'])
  await click(page, '预览 AI 选题')
  await page.getByRole('dialog').getByRole('checkbox').check()
  await click(page, '确认付费生成选题')
  await expect(page.getByRole('alert')).toContainText('确认已失效')
  expect(calls).toEqual(['preview', 'preview', 'confirm'])
})

test('近七天按北京时间分组，只统计本项目未归档情报并支持按类筛选', async ({ page }) => {
  const root = await workspace(page, '情报周统计')
  const { now } = await (await page.request.get(root)).json()
  for (const days of [0, 6, 7, 13, 14]) {
    const observed_on = new Date(Date.parse(now.slice(0, 10)) - days * 86400000).toISOString().slice(0, 10)
    const response = await page.request.post(root + '/signals', { headers,
      data: { ...sample, observed_on, title: days + ' 天前', category: days ? '用户需求' : '产品更新' } })
    expect(response.ok()).toBe(true)
  }
  await page.goto('/#intelligence')
  const weekly = page.getByRole('group', { name: '本项目近七天情报' })
  await expect(weekly).toContainText('近 7 天 · 2 条')
  await expect(weekly).toContainText('前 7 天 2 条')
  await click(page, '只看近 7 天')
  await expect(page.locator('.intel-signal')).toHaveCount(2)
  await weekly.getByRole('button', { name: /产品更新/ }).click()
  await expect(page.locator('.intel-signal')).toHaveCount(1)
  await click(page, '归档情报 0 天前')
  await expect(weekly).toContainText('近 7 天 · 1 条')
  await click(page, '清除筛选')
  await expect(page.locator('.intel-signal')).toHaveCount(4)
})
