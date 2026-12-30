import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

const url = 'https://updates.example.org/feed.xml'
const classroom = 'https://classroom.example.org/atom.xml'

async function workspace(page: Page, name: string) {
  const { root } = await setup(page, name)
  await page.addInitScript(id => localStorage.setItem('mf.product', id), root.split('/').pop()!)
  return root + '/intelligence/feeds'
}

async function open(page: Page) {
  await page.goto('/#intelligence')
  await button(page, 'RSS 订阅').click()
}

async function subscribe(page: Page, name: string, url: string, hours = '0') {
  await button(page, '添加订阅').click()
  const save = button(page, '保存订阅')
  await page.getByLabel('订阅名称').fill(name)
  await page.getByLabel('订阅地址').fill(url)
  await expect(page.getByLabel('采集频率')).toHaveValue('0')
  await page.getByLabel('采集频率').selectOption(hours)
  await expect(save).toBeDisabled()
  await page.getByRole('dialog').getByRole('checkbox').check()
  await save.click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
}

test('订阅需确认，保存不立即采集，可调整计划、暂停、恢复或确认删除', async ({ page }) => {
  const root = await workspace(page, '订阅演练 · 设备')
  await startWithLightTheme(page)
  await page.setViewportSize({ width: 320, height: 800 })
  const requests: string[] = []
  await page.route('**' + root + '/*/sync', route => {
    requests.push(route.request().url())
    return route.abort()
  })
  await open(page)
  await subscribe(page, '松页更新日志', url)
  await expect(page.getByText('未采集')).toBeVisible()
  await button(page, '编辑订阅').click()
  await page.getByLabel('默认分类').selectOption('产品更新')
  await page.getByLabel('采集频率').selectOption('6')
  await expect(button(page, '保存订阅')).toBeDisabled()
  await page.getByRole('dialog').getByRole('checkbox').check()
  await button(page, '保存订阅').click()
  await expect(page.getByText(/下次计划/)).toBeVisible()
  const [feed] = (await (await page.request.get(root)).json()).feeds
  expect(feed).toMatchObject({ name: '松页更新日志', url, category: '产品更新',
    interval_hours: 6, last_checked_at: null, paused: false })
  await button(page, '暂停订阅').click()
  await expect(page.getByText('已暂停', { exact: true })).toBeVisible()
  await expect(button(page, '立即采集')).toBeDisabled()
  await page.reload()
  await button(page, 'RSS 订阅').click()
  await button(page, '恢复订阅').click()
  await expect(button(page, '立即采集')).toBeEnabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  page.once('dialog', dialog => dialog.dismiss())
  await button(page, '删除订阅').click()
  await expect(page.getByText('松页更新日志', { exact: true }).first()).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await button(page, '删除订阅').click()
  await expect(page.getByText('还没有订阅源')).toBeVisible()
  expect(requests).toEqual([])
})

test('收件箱最后一页清空后跳回有效页，链接与 HTML 只显示为文本', async ({ page }) => {
  const root = await workspace(page, '订阅演练 · 窄屏')
  await page.setViewportSize({ width: 320, height: 800 })
  const address = 'https://news.example.org/entry/' + 'a'.repeat(180)
  const external: string[] = []
  await page.route('https://news.example.org/**', route => {
    external.push(route.request().url())
    return route.abort()
  })
  const feed = { id: 9, name: '虚构的校园观察通讯', url: classroom, category: '行业动态', interval_hours: 0,
    version: 1, paused: false, last_success_at: null, last_checked_at: null, last_error: null,
    next_at: null, added: 0, skipped: 0, fetching: false }
  const items = Array.from({ length: 21 }, (_, i) => ({
    id: i + 1, feed_id: feed.id, title: '公开条目 ' + (i + 1), link: address,
    summary: '<img src="' + address + '">', published_on: null, collected_at: '2025-05-06T10:00:00',
    category: feed.category, state: 'pending', signal_id: null,
  }))
  await page.route('**' + root + '?**', route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'))
    return route.fulfill({ json: {
      feeds: [feed], total: items.length, items: items.slice(offset, offset + 20),
      counts: { pending: items.length, dismissed: 21 - items.length, saved: 0 },
    } })
  })
  await page.route('**' + root + '/items/21/state', route => {
    expect(route.request().postDataJSON()).toEqual({ state: 'dismissed', category: '行业动态' })
    items.pop()
    return route.fulfill({ json: { ok: true } })
  })
  await open(page)
  await button(page, '下一页').click()
  const articles = page.locator('.feed-entry')
  await expect(articles).toHaveCount(1)
  await articles.locator('summary').click()
  await expect(articles).toContainText('<img src=')
  await expect(articles.locator('a, img')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await button(page, '忽略').click()
  await expect(articles).toHaveCount(20)
  await expect(button(page, '下一页')).toHaveCount(0)
  expect(external).toEqual([])
})

test('手动采集、按来源筛选、忽略恢复及调整分类后入库，返回时保留原选择', async ({ page }, info) => {
  const root = await workspace(page, '松页笔记 · 订阅演练')
  const signalPath = root.replace('/feeds', '/signals')
  const previous = '课堂断网后还能导出笔记吗'
  const title = '课堂笔记新增按章节导出的选项'
  const series = [
    { name: '松页更新日志', url, category: '产品更新', interval_hours: 6 },
    { name: '校园观察周刊', url: classroom, category: '用户需求', interval_hours: 24 },
  ]
  await page.request.post(signalPath, { headers, data: {
    title: previous, source: '虚构访谈', category: '用户需求', observed_on: '2020-05-01', summary: '希望在校内离线编辑。',
  } })
  for (const source of series) {
    const added = await page.request.post(root, { headers, data: { ...source, confirmed: true } })
    expect(added.ok()).toBe(true)
  }
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.goto('/#intelligence')
  const chosen = page.getByRole('checkbox', { name: previous })
  await chosen.check()
  await button(page, 'RSS 订阅').click()
  for (const { name } of series) {
    const source = page.getByRole('article', { name })
    await source.getByRole('button', { name: '立即采集' }).click()
    await expect(source).toContainText('采集成功')
  }
  const entries = page.locator('.feed-entry')
  await expect(entries).toHaveCount(1)
  await page.getByLabel('筛选订阅源').selectOption('')
  await expect(entries).toHaveCount(3)
  await page.screenshot({ path: info.outputPath('feeds.png'), animations: 'disabled' })
  const target = entries.filter({ hasText: title })
  await target.locator('summary').click()
  await expect(target).toContainText('https://updates.example.org/articles/export')
  await target.getByRole('button', { name: '忽略' }).click()
  await expect(target).toHaveCount(0)
  await button(page, '已忽略').click()
  await button(page, '恢复到待筛选').click()
  await expect(target).toHaveCount(0)
  await button(page, '待筛选').click()
  await target.getByLabel('入库分类 ' + title).selectOption('竞品观察')
  await target.getByRole('button', { name: '加入情报库' }).click()
  await button(page, '已入库').click()
  await expect(target).toContainText('竞品观察')
  await button(page, '返回情报库').click()
  await expect(chosen).toBeChecked()
  await expect(page.locator('.intel-signal').filter({ hasText: title })).toContainText('竞品观察')
})

test('采集失败后显示错误，刷新仍可核对状态', async ({ page }) => {
  await workspace(page, '订阅演练 · 离线')
  await open(page)
  await subscribe(page, '虚构通讯', 'https://news.example.org/missing.xml')
  await button(page, '立即采集').click()
  await expect(page.getByRole('alert')).toBeVisible()
  await button(page, '刷新订阅与收件箱').click()
  await expect(page.getByText('采集失败', { exact: true })).toBeVisible()
  await expect(page.getByRole('article', { name: '虚构通讯' })).toContainText('测试订阅源不可用')
  await expect(button(page, '立即采集')).toBeEnabled()
})
