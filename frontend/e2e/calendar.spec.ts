import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

const details = (page: Page) => page.getByRole('region', { name: '排期详情' })
const open = (page: Page, name: string) => button(page, name).click()

async function enter(page: Page, name: string, approve = false) {
  const { root, draft } = await setup(page, name)
  const url = await draft('整理读书笔记', '小红书', approve)
  await page.goto(url)
  await open(page, '内容日历')
  await expect(button(page, '新建计划')).toBeVisible()
  return { root, url }
}

test('日历选题去写稿，生成后核对关联到原有日期，改期和取消不改动稿件', async ({ page, baseURL }) => {
  const outside: string[] = []
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL && !/\/(preview|confirm|simulate|manual|generate)$/.test(url.pathname)) return route.continue()
    outside.push(url.pathname)
    return route.abort()
  })
  const { root } = await enter(page, '日历选题转稿')
  const overview = async () => (await page.request.get(root + '/calendar')).json()
  await open(page, '新建计划')
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('写作主题').fill('校园阅读周')
  await dialog.getByLabel('目标平台').selectOption('微信公众号')
  await dialog.getByLabel('稿件类型').selectOption('短文')
  await dialog.getByLabel('计划日期').fill('2032-02-29')
  await dialog.getByLabel('计划时间').fill('19:45')
  await dialog.getByLabel('备注').fill('先核对校园活动日期')
  await open(page, '保存计划')
  await expect(details(page)).toContainText('2月29日 周日')
  await expect(details(page)).toContainText('19:45')
  await open(page, '去写稿')
  await expect(page.getByLabel('写作主题')).toHaveValue('校园阅读周')
  await expect(page.getByLabel('目标平台')).toHaveValue('微信公众号')
  await expect(page.getByLabel('稿件类型')).toHaveValue('短文')
  await page.locator('.excerpt').filter({ hasText: '离线编辑' }).click()
  await open(page, '生成模板草稿')
  await open(page, '关联到原排期')
  await expect(dialog.getByLabel('选择稿件').locator('option:checked')).toContainText('校园阅读周')
  await expect(dialog.getByLabel('计划日期')).toHaveValue('2032-02-29')
  expect((await overview()).plans[0].run_id).toBeNull()
  await open(page, '保存修改')
  await expect(details(page)).toContainText('草稿')
  await expect(details(page)).toContainText('先核对校园活动日期')
  await expect(button(page, '去发布中心')).toHaveCount(0)
  await open(page, '编辑计划')
  await dialog.getByLabel('计划日期').fill('2032-03-01')
  await open(page, '保存修改')
  await expect(details(page)).toContainText('3月1日 周一')
  await open(page, '编辑计划')
  await open(page, '取消计划')
  await open(page, '返回编辑')
  await open(page, '取消计划')
  await open(page, '确认取消计划')
  await expect(details(page)).toContainText('当天暂无安排')
  const state = await overview()
  expect(state.plans).toEqual([])
  expect(state.drafts).toHaveLength(2)
  expect(state.records).toEqual([])
  expect(outside).toEqual([])
})

test('已批准稿件转入发布中心，模拟发布与撤销联动排期，避免重复统计', async ({ page }) => {
  const { root } = await enter(page, '日历与模拟记录', true)
  await page.getByRole('button', { name: /未排期 1/ }).click()
  await open(page, '安排时间')
  await page.getByLabel('计划日期').fill('2035-12-30')
  await open(page, '保存计划')
  await expect(details(page)).toContainText('已批准')
  expect((await page.request.post(root + '/accounts', { headers, data: {
    channel: '小红书', name: '读书社演示账号',
  } })).ok()).toBeTruthy()
  await open(page, '去发布中心')
  await expect(page.locator('.pub-copy')).toContainText('整理读书笔记')
  await open(page, '稿件排期')
  await expect(page.getByLabel('计划日期')).toHaveValue('2035-12-30')
  await open(page, '放弃')
  await open(page, '去发布中心')
  await open(page, '模拟发布')
  await open(page, '确认模拟发布')
  await open(page, '在日历查看')
  await expect(details(page)).toContainText('模拟发布')
  await expect(details(page)).toContainText('原计划 2035-12-30')
  await expect(details(page).getByRole('article')).toHaveCount(1)
  await expect(button(page, '编辑计划')).toHaveCount(0)
  await open(page, '查看发布记录')
  await open(page, '撤销模拟')
  await open(page, '移回队列')
  await open(page, '稿件排期')
  await expect(page.getByLabel('计划日期')).toHaveValue('2035-12-30')
  await open(page, '放弃')
  await expect(details(page)).toContainText('已批准')
  await expect(details(page)).not.toContainText('模拟发布')
})

test('稿件升版不沿用旧排期，须手动选择重新关联且新版等待审核', async ({ page }) => {
  const { url, root } = await enter(page, '日历旧版确认', true)
  await page.goto(url)
  await open(page, '稿件排期')
  const select = page.getByLabel('选择稿件')
  const id = await select.inputValue()
  await open(page, '保存计划')
  await expect(details(page)).toContainText('已批准')
  const path = root + '/review/' + id
  const { card } = await (await page.request.get(path)).json()
  const response = await page.request.post(path + '/edit', { headers, data: {
    revision: card.revision, event_id: card.event_id, channel: '抖音', kind: '短帖',
    title: '新标题', body: '新版本需要重新审核。', audience: '学生',
  } })
  expect(response.ok()).toBeTruthy()
  await open(page, '刷新日历')
  await expect(details(page)).toContainText('版本已变')
  await expect(button(page, '去发布中心')).toHaveCount(0)
  await open(page, '重新关联')
  await expect(select).toHaveValue('')
  await expect(button(page, '保存修改')).toBeDisabled()
  await select.selectOption(id)
  await open(page, '保存修改')
  await expect(details(page)).toContainText('新标题')
  await expect(details(page)).toContainText('草稿')
  await expect(details(page)).toContainText('抖音')
  await expect(button(page, '去发布中心')).toHaveCount(0)
  await open(page, '查看稿件')
  await open(page, '提交审核')
  await expect(page.getByText('已提交审核。')).toBeVisible()
  await open(page, '内容日历')
  await expect(details(page)).toContainText('待审核')
  await open(page, '去审核')
  await expect(button(page, '批准')).toBeVisible()
})

test('跨月、逾期、筛选和冲突提示只在本产品生效，手机布局无溢出', async ({ page }) => {
  await startWithLightTheme(page)
  const { root } = await enter(page, '日历边界与筛选')
  const path = root + '/calendar'
  const old = { target: { topic: '只应在本产品可见', channel: '小红书', kind: '短帖' },
    planned_at: '2020-12-31T23:59', note: '需要补齐资料' }
  expect((await page.request.post(path, { headers, data: old })).ok()).toBeTruthy()
  await open(page, '刷新日历')
  await page.getByRole('button', { name: /逾期 1/ }).click()
  await expect(details(page)).toContainText('只应在本产品可见')
  await open(page, '编辑计划')
  await expect(page.getByRole('dialog')).toContainText('计划时间已过')
  await page.getByLabel('备注').fill('我的本地修改')
  const state = await (await page.request.get(path)).json()
  const update = await page.request.put(path + '/' + state.plans[0].id, {
    headers, data: { ...old, version: 1, note: '其他窗口的修改' },
  })
  expect(update.ok()).toBeTruthy()
  await open(page, '保存修改')
  await expect(page.getByRole('alert')).toContainText('排期已变化')
  await expect(page.getByLabel('备注')).toHaveValue('我的本地修改')
  page.once('dialog', d => d.accept())
  await open(page, '放弃')
  await open(page, '刷新日历')
  await expect(details(page)).toContainText('其他窗口的修改')
  await open(page, '月历')
  await page.getByLabel('跳转月份').fill('2020-12')
  await page.locator('[data-day="2020-12-31"]').click()
  await open(page, '在选中日期添加计划')
  await page.getByLabel('计划时间').fill('23:59')
  await expect(page.getByRole('dialog')).toContainText('同一时间已有其他计划')
  await page.setViewportSize({ width: 320, height: 680 })
  expect(await page.getByRole('dialog').evaluate(n => n.scrollWidth - n.clientWidth)).toBeLessThanOrEqual(1)
  page.once('dialog', d => d.accept())
  await open(page, '放弃')
  await page.getByLabel('筛选平台').selectOption('X')
  await expect(details(page)).toContainText('没有符合筛选条件')
  await open(page, '清除日历筛选')
  await open(page, '下个月')
  await expect(page.getByLabel('跳转月份')).toHaveValue('2021-01')
  await open(page, '上个月')
  await open(page, '日程')
  await expect(details(page)).toContainText('只应在本产品可见')
  for (const view of ['日程', '月历']) {
    await open(page, view)
    for (const width of [320, 390, 750, 1024, 1366]) {
      await page.setViewportSize({ width, height: 860 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    }
  }
  await open(page, '松页笔记')
  await expect(page.getByRole('heading', { name: '内容日历' })).toBeVisible()
  await page.getByRole('button', { name: /^逾期/ }).click()
  await expect(details(page)).not.toContainText('只应在本产品可见')
})

test.describe('浏览器处在其他时区', () => {
  test.use({ timezoneId: 'America/Los_Angeles' })
  test('按北京时间跨年变更逾期状态，手动登记只出现在登记日，时钟不会发起写操作', async ({ page }) => {
    const writes: string[] = []
    const schedule = { channel: '小红书', kind: '短帖', version: 1, note: '', revision: null, run_id: null }
    await page.clock.install()
    await page.route('**/api/products/1/calendar', route => route.fulfill({ json: {
      now: '2031-12-31T23:59:45+08:00',
      drafts: [],
      plans: [
        { ...schedule, id: 1, topic: '待安排的选题', planned_at: '2031-12-31T23:59', record_id: null },
        { ...schedule, id: 2, topic: '元旦特辑', planned_at: '2031-12-30T20:00', record_id: 9, run_id: 4, revision: 1 },
      ],
      records: [{ id: 9, run_id: 4, revision: 1, title: '元旦特辑', topic: '元旦', channel: '小红书',
        kind: '短帖', account_name: '松页示例', manual: true, current: false, created_at: '2031-12-31T16:00:00Z' }],
    } }))
    page.on('request', r => { if (r.method() !== 'GET') writes.push(r.url()) })
    await page.goto('/#calendar')
    await expect(page.getByLabel('跳转月份')).toHaveValue('2031-12')
    await expect(details(page)).toContainText('待安排的选题')
    await expect(details(page)).not.toContainText('已逾期')
    await expect(page.locator('[data-day="2031-12-30"]')).not.toContainText('元旦特辑')
    await page.clock.fastForward(30000)
    await expect(details(page)).toContainText('已逾期')
    await open(page, '今天')
    await expect(page.getByLabel('跳转月份')).toHaveValue('2032-01')
    await expect(details(page)).toContainText('00:00')
    await expect(details(page)).toContainText('手动登记')
    await expect(details(page)).toContainText('原计划 2031-12-30 20:00')
    await expect(details(page)).toContainText('历史版本')
    await expect(button(page, '编辑计划')).toHaveCount(0)
    expect(writes).toEqual([])
  })
})
