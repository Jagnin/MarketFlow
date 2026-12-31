import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { button, headers, setup } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

async function workspace(page: Page, name: string) {
  const { root } = await setup(page, name)
  await page.addInitScript(id => localStorage.setItem('mf.product', id), root.split('/').pop()!)
  const desk = root + '/intelligence'
  const daily = desk + '/briefings'
  const { today } = await (await page.request.get(daily)).json()
  async function observe(category: string, title: string, summary: string, observed_on = today) {
    const response = await page.request.post(desk + '/signals', { headers, data: {
      category, title, summary, observed_on, source: '校园观察 · 虚构访谈',
    } })
    expect(response.ok()).toBe(true)
    return (await response.json()).signals[0].id
  }
  async function collect() {
    const feeds = desk + '/feeds'
    const added = await page.request.post(feeds, { headers, data: {
      name: '松页更新日志', category: '产品更新', interval_hours: 0, confirmed: true,
      url: 'https://updates.example.org/feed.xml',
    } })
    expect(added.ok()).toBe(true)
    const [source] = (await (await page.request.get(feeds)).json()).feeds
    const synced = await page.request.post(feeds + '/' + source.id + '/sync', { headers, data: { version: 1 } })
    expect(synced.ok()).toBe(true)
  }
  return { root, desk, daily, today, observe, collect }
}

const click = (page: Page, name: string) => button(page, name).click()

test('每日简报按项目定位整理线索，核对出处后加入候选，保留原勾选', async ({ page }, info) => {
  const name = '松页笔记 · 简报演练'
  const { root, desk, daily, observe, collect } = await workspace(page, name)
  const profile = await (await page.request.get(root + '/profile')).json()
  const updated = await page.request.put(root + '/profile', { headers, data: {
    ...profile, scene: '软件与互联网产品', audience: '大学新生', goal: '帮助新生用离线笔记整理课程资料',
    channels: ['微信公众号'],
  } })
  expect(updated.ok()).toBe(true)
  await collect()
  const title = '断网后如何保留课堂笔记'
  await observe('行业动态', '期末复习资料按章节整理', '校园学习小组尝试用章节目录汇总课程资料。')
  await observe('产品更新', '松页笔记更新导出指南', '新增按课程归档的示例，展示如何管理多门课程的笔记。')
  await observe('用户需求', '复习时查找往期课堂案例', '受访同学需要按课程检索案例，减少在多个文件夹之间切换。')
  await observe('用户需求', title, '部分大学新生希望离线记录要点，下课后统一导出。')
  await page.setViewportSize({ width: 1440, height: 1024 })
  await page.goto('/#intelligence')
  const selection = page.getByRole('checkbox', { name: title })
  await selection.check()
  await click(page, '每日简报')
  await expect(page.locator('.brief-topic')).toHaveCount(3)
  await expect(page.locator('.brief-metrics dd')).toHaveText(['2', '2', '4'])
  await expect(page.locator('.brief-focus')).toContainText('大学新生')
  await expect(button(page, '预览 AI 简报')).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('briefing.png'), animations: 'disabled' })
  const lead = page.locator('.brief-topic').first()
  const topic = await lead.locator('h3').innerText()
  await lead.locator('summary').click()
  await expect(lead).toContainText('校园观察 · 虚构访谈')
  await lead.getByRole('button', { name: '加入选题库' }).click()
  await expect(lead).toContainText('已加入选题库')
  await expect(button(page, '本版已保存')).toBeDisabled()
  await click(page, '刷新简报')
  await expect(lead).toContainText('已加入选题库')
  await click(page, '返回情报库')
  await expect(selection).toBeChecked()
  await expect(page.locator('.intel-idea h3')).toHaveText(topic)
  const [saved] = (await (await page.request.get(daily)).json()).history
  const [idea] = (await (await page.request.get(desk)).json()).ideas
  expect(saved.idea_ids[0]).toBe(idea.id)
  expect(idea).toMatchObject({ topic, audience: '大学新生', channel: '微信公众号', kind: '短文' })
})

test('窄屏切换日期、导出内部 Markdown，查看归档后的历史版本并阻止采用', async ({ page }, info) => {
  await startWithLightTheme(page)
  await page.setViewportSize({ width: 320, height: 800 })
  const { desk, today, observe } = await workspace(page, '简报日期与版本')
  const prior = new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10)
  const markup = '<img src="https://images.example.org/image">\n\n![远程图片](https://images.example.org/b)'
  const id = await observe('用户需求', '核对线索', markup, prior)
  await page.goto('/#intelligence')
  await click(page, '每日简报')
  await expect(button(page, '后一天')).toBeDisabled()
  await expect(button(page, '导出 Markdown')).toBeDisabled()
  await click(page, '前一天')
  await expect(page.getByLabel('简报日期')).toHaveValue(prior)
  await click(page, '保存本地简报')
  await expect(button(page, '本版已保存')).toBeDisabled()
  const received = page.waitForEvent('download')
  await click(page, '导出 Markdown')
  const file = await received
  expect(file.suggestedFilename()).toContain(prior)
  const text = await readFile(await file.path(), 'utf8')
  expect(text).toContain('    <img src=')
  expect(text).toContain('    ![远程图片]')
  expect(text).not.toMatch(/^ {0,3}(?:<img|!\[)/m)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  const changed = await page.request.post(desk + '/signals/' + id + '/archive', { headers, data: { archived: true } })
  expect(changed.ok()).toBe(true)
  await click(page, '刷新简报')
  await click(page, '查看最近保存的版本')
  await expect(page.getByText(/项目定位或分析线索已变化/)).toBeVisible()
  await expect(page.locator('.brief-topic')).toContainText('引用已归档')
  await expect(button(page, '加入选题库')).toHaveCount(0)
  await page.locator('.brief-focus summary').click()
  await expect(page.locator('.brief-focus img, .brief-focus a')).toHaveCount(0)
  await expect(page.locator('.brief-focus')).toContainText('已归档')
  await page.screenshot({ path: info.outputPath('briefing-mobile.png'), animations: 'disabled', fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await click(page, '今天')
  await expect(page.getByLabel('简报日期')).toHaveValue(today)
  await expect(page.getByText('当天暂无可分析的情报')).toBeVisible()
})

test('未筛选的订阅只计数，进入收件箱加入情报后返回更新简报', async ({ page }) => {
  const { collect } = await workspace(page, '简报收件箱演练')
  await collect()
  await page.goto('/#intelligence')
  await click(page, '每日简报')
  await expect(page.locator('.brief-metrics dd')).toHaveText(['2', '2', '0'])
  await expect(button(page, '加入选题库')).toHaveCount(0)
  await click(page, 'RSS 收件箱')
  const title = await page.locator('.feed-entry h3').first().innerText()
  await button(page, '加入情报库').first().click()
  await expect(page.locator('.feed-entry')).toHaveCount(1)
  await click(page, '返回每日简报')
  await expect(page.locator('.brief-metrics dd')).toHaveText(['2', '1', '1'])
  await expect(page.locator('.brief-analysis')).toContainText(title)
})

test('AI 简报取消不发送，确认后只展示已保存版本，重复预览改为直接查看', async ({ page }) => {
  const { daily, observe } = await workspace(page, '简报预览与确认')
  await observe('产品更新', '演练更新', '简报确认演练')
  const data = await (await page.request.get(daily)).json()
  const provider = { name: '模拟模型', model: 'fixture', local: false, destination: 'https://model.example', input_rate: 1, output_rate: 2 }
  const calls: string[] = []
  await page.route('**' + daily, route => route.fulfill({ json: { ...data, provider } }))
  await page.route('**' + daily + '/preview', route => {
    calls.push('preview')
    expect(route.request().postDataJSON()).toEqual({ day: data.day, fingerprint: data.local.fingerprint })
    return route.fulfill({ json: {
      provider, model: 'fixture', ticket: 'test-only',
      messages: [{ role: 'system', content: '模拟简报要求' }, { role: 'user', content: '简报确认演练' }],
      max_tokens: 300, estimate_micro: 10, budget: { daily_limit: 1000, monthly_limit: 2000, today: 0, month: 0, held: 0 },
    } })
  })
  await page.route('**' + daily + '/confirm', route => {
    calls.push('confirm')
    expect(route.request().postDataJSON()).toEqual({ ticket: 'test-only', confirm_charge: true })
    return route.fulfill({ json: { ...data.local, id: 911, model: 'fixture' } })
  })
  await page.goto('/#intelligence')
  await click(page, '每日简报')
  await click(page, '预览 AI 简报')
  await expect(page.getByRole('dialog')).toContainText('简报确认演练')
  await expect(button(page, '确认付费生成简报')).toBeDisabled()
  await click(page, '取消')
  expect(calls).toEqual(['preview'])
  await click(page, '预览 AI 简报')
  await page.getByRole('dialog').getByRole('checkbox').check()
  await click(page, '确认付费生成简报')
  await expect(page.getByLabel('简报版本')).toHaveValue('911')
  await click(page, '返回实时整理')
  await expect(button(page, '预览 AI 简报')).toHaveCount(0)
  await click(page, '查看 AI 简报')
  await expect(page.locator('.brief-action')).toContainText('AI · fixture')
  expect(calls).toEqual(['preview', 'preview', 'confirm'])
})
