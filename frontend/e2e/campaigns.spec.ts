import { expect, test, type Page } from '@playwright/test'
import { approveWithCover, button, headers, setup, title } from './publishingFixture'
import { shiftDay } from '../src/features/calendar/entries'

const click = (page: Page, name: string) => button(page, name).click()
const dialog = (page: Page) => page.getByRole('dialog')
const name = '校园阅读周'
const audience = '准备期末复习的大学生'
const signal = '断网课堂里的记录习惯'

async function prepare(page: Page, project: string) {
  const { root, draft } = await setup(page, project)
  const post = async (path: string, data: object) => {
    const result = await page.request.post(root + path, { headers, data })
    expect(result.ok(), await result.text()).toBeTruthy()
    return result.json()
  }
  const desk = async () => (await page.request.get(root + '/campaigns')).json()
  const today = (await desk()).now.slice(0, 10)
  await page.addInitScript(id => localStorage.setItem('mf.product', id), root.split('/').pop()!)
  const brief = {
    name, audience, goal: '让更多同学学会在离线环境整理课堂笔记', channels: ['小红书', '微信公众号'],
    budget_fen: 50000, target_posts: 5, target_views: 10000, signal_ids: [],
    start_on: shiftDay(today, -2), end_on: shiftDay(today, 5),
  }
  return { root, post, desk, draft, today, brief }
}

test.beforeEach(async ({ page, baseURL }) => {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL && !/\/(preview|confirm|generate|simulate|manual)$/.test(url.pathname)) return route.continue()
    await route.abort()
    throw new Error('出现计划外请求 ' + url.pathname)
  })
})

test('活动从情报建档、调整状态、选题排期，写稿后沿用原计划并跟踪审核', async ({ page }) => {
  const { post, today, desk } = await prepare(page, '阅读周策划')
  const { signals } = await post('/intelligence/signals', {
    title: signal, category: '用户需求', observed_on: today, source: 'https://notes.example/demo', summary: '希望在离线时记笔记。',
  })
  await post('/intelligence/template', {
    signal_ids: [signals[0].id], audience, channel: '小红书', kind: '短帖',
  })
  await page.goto('/')
  await click(page, '营销活动')
  await click(page, '新建活动')
  const form = dialog(page)
  await form.getByLabel('活动名称').fill(name)
  await form.getByLabel('推广目标').fill('介绍离线笔记的用法')
  await form.getByLabel('目标受众').fill(audience)
  await form.getByRole('button', { name: '小红书' }).click()
  await form.locator('summary').click()
  await expect(form.getByRole('checkbox')).not.toBeChecked()
  await form.getByRole('checkbox').check()
  await form.getByRole('button', { name: '创建活动' }).click()
  await click(page, '关联情报')
  await expect(page.getByRole('region', { name: '关联情报' })).toContainText(signal)
  await click(page, '调整活动状态')
  await form.getByLabel('活动状态').selectOption('active')
  await click(page, '保存状态')
  await expect(button(page, '调整活动状态')).toHaveText('进行中')
  await click(page, '推广计划')
  await click(page, '添加推广计划')
  await click(page, '选题库')
  await form.getByLabel('选择选题库').selectOption({ index: 1 })
  await form.getByLabel('计划日期').fill(shiftDay(today, 1))
  await click(page, '保存计划')
  await click(page, '去写稿')
  const { progress } = (await desk()).campaigns[0]
  await expect(page.getByLabel('写作主题')).toHaveValue(progress.items[0].topic)
  await expect(page.getByLabel('目标读者')).toHaveValue(audience)
  await page.locator('.excerpt').filter({ hasText: '离线编辑' }).click()
  await click(page, '生成模板草稿')
  await click(page, '关联到原排期')
  await expect(form.getByLabel('计划日期')).toHaveValue(shiftDay(today, 1))
  await click(page, '保存修改')
  await expect(form).toHaveCount(0)
  await click(page, '营销活动')
  await expect(page.locator('.cp-plan')).toContainText('草稿')
  await click(page, '查看稿件')
  await click(page, '提交审核')
  await click(page, '营销活动')
  await expect(page.locator('.cp-plan')).toContainText('待审核')
  expect((await desk()).campaigns[0].progress.items[0].plan_id).toBe(progress.items[0].plan_id)
})

test('预算精确到分，旧窗口无法覆盖新版本，已完成与已归档状态限制修改', async ({ page }) => {
  const { post, brief, desk } = await prepare(page, '费用登记演练')
  const { campaigns: [campaign] } = await post('/campaigns', brief)
  await page.goto('/#campaigns')
  await click(page, '编辑活动')
  await post('/campaigns/' + campaign.id + '/state', { version: campaign.version, state: 'active' })
  await click(page, '保存修改')
  await expect(dialog(page).getByRole('alert')).toContainText('刷新')
  await click(page, '取消')
  await click(page, '刷新活动')
  await expect(button(page, '调整活动状态')).toHaveText('进行中')
  await click(page, '编辑活动')
  await dialog(page).getByLabel('预算（元）').fill('12.29')
  await click(page, '保存修改')
  await click(page, '预算与费用')
  await click(page, '登记费用')
  await dialog(page).getByLabel('金额（元）').fill('12.30')
  await dialog(page).getByLabel('用途').fill('读书会海报')
  await expect(dialog(page)).toContainText('超出预算 ¥0.01')
  await click(page, '确认登记')
  await expect(page.locator('.cp-cost')).toContainText('¥12.30')
  await click(page, '撤销费用')
  await click(page, '确认撤销费用')
  await expect(page.locator('.cp-cost')).toContainText('已撤销')
  await click(page, '调整活动状态')
  await dialog(page).getByLabel('活动状态').selectOption('completed')
  await click(page, '保存状态')
  await expect(button(page, '登记费用')).toHaveCount(0)
  await click(page, '归档活动')
  await click(page, '确认归档活动')
  await expect(button(page, '调整活动状态')).toBeDisabled()
  await click(page, '恢复活动')
  await click(page, '确认恢复活动')
  await expect(button(page, '调整活动状态')).toBeEnabled()
  expect((await desk()).campaigns[0]).toMatchObject({ budget_fen: 1229, spent_fen: 0, archived: false, state: 'completed' })
})

test('推广清单关联稿件、日历与独立记录，分开统计手动登记与模拟发布，适配窄屏', async ({ page }, info) => {
  await page.setViewportSize({ width: 1440, height: 960 })
  const { post, brief, draft, desk, today, root } = await prepare(page, '松页笔记 · 活动演练')
  const { accounts: [account] } = await post('/accounts', { name: '校园手帐演练号', channel: '小红书' })
  await page.goto(await draft(title, '小红书'))
  await approveWithCover(page)
  async function publish(manual: boolean) {
    const [{ id, revision, event_id }] = (await (await page.request.get(root + '/publishing')).json()).queue
    const out = await post('/publishing/' + id + (manual ? '/manual' : '/simulate'), {
      account_id: account.id, account_name: account.name, revision, event_id, previous_id: null,
      ...(manual ? { checked: true, note_url: 'https://www.xiaohongshu.com/explore/' + '1'.repeat(24) } : {}),
    })
    const { record } = out.records.find((r: { id: number }) => r.id === id)
    await post('/publishing/records/' + record.id + '/metrics', {
      version: record.version, metrics: { views: manual ? 1860 : 5000, likes: 0, saves: 18, comments: null },
    })
    return record.id
  }
  const manual = await publish(true)
  await draft('宿舍里的期末复习清单', '小红书', true)
  const simulated = await publish(false)
  await draft('期末复习前，如何整理一学期的课堂记录', '微信公众号', true)
  await post('/calendar', {
    planned_at: shiftDay(today, 2) + 'T17:00', note: '', target: { channel: '小红书', kind: '短帖', topic: '读书会分享前的三步准备' },
  })
  await post('/campaigns', { ...brief, name: '新学期笔记挑战' })
  await post('/campaigns', { ...brief, name: '期末自习室征集' })
  const { campaigns: [c] } = await post('/campaigns', brief)
  const path = '/campaigns/' + c.id
  const active = await post(path + '/state', { version: c.version, state: 'active' })
  await post(path + '/expenses', { amount_fen: 12850, note: '阅读周物料', spent_on: today, version: active.campaigns[0].version })
  await page.goto('/#campaigns')
  const form = dialog(page)
  for (const id of [manual, simulated]) {
    await click(page, '添加推广计划')
    await click(page, '发布记录')
    await form.getByLabel('选择发布记录').selectOption(String(id))
    await click(page, '确认关联')
    await expect(form).toHaveCount(0)
  }
  await click(page, '添加推广计划')
  await click(page, '已有排期')
  await form.getByLabel('选择已有排期').selectOption({ index: 1 })
  await click(page, '确认关联')
  await expect(form).toHaveCount(0)
  await click(page, '添加推广计划')
  await click(page, '已有稿件')
  await form.getByLabel('选择已有稿件').selectOption({ index: 1 })
  await form.getByLabel('计划日期').fill(shiftDay(today, 1))
  await form.getByLabel('计划时间').fill('11:30')
  await click(page, '保存计划')
  await expect(form).toHaveCount(0)
  await click(page, '添加推广计划')
  await form.getByLabel('写作主题').fill('一键导出读书笔记，复习更方便')
  await form.getByLabel('计划日期').fill(shiftDay(today, 3))
  await click(page, '保存计划')
  await expect(page.locator('.cp-plan')).toHaveCount(5)
  await page.reload()
  await expect(page.locator('.cp-stats')).toContainText('1,860')
  await page.screenshot({ path: info.outputPath('campaigns.png'), animations: 'disabled' })
  await click(page, '去发布中心')
  await expect(page).toHaveURL(/#publish$/)
  await click(page, '营销活动')
  await click(page, '成效分析')
  await expect(page.locator('.cp-table tbody tr').last().locator('td')).toHaveText(['3', '1', '1', '1 / 1', '1,860', '0', '18', '—'])
  await click(page, '推广计划')
  await click(page, '解除关联 读书会分享前的三步准备')
  await click(page, '确认解除关联')
  await expect(page.locator('.cp-plan')).toHaveCount(4)
  expect((await desk()).plans).toHaveLength(1)
  if (await button(page, '浅色模式').isVisible()) await click(page, '浅色模式')
  await page.setViewportSize({ width: 320, height: 700 })
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await expect(page.locator('.cp-plan')).toHaveCount(4)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.screenshot({ path: info.outputPath('campaigns-mobile.png'), animations: 'disabled', fullPage: true })
  await click(page, '编辑活动')
  expect(await form.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
})
