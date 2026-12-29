import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'
import type { DashboardData } from '../src/features/dashboard/api'

async function observe(page: Page, baseURL?: string) {
  const failures: string[] = []
  page.on('pageerror', error => failures.push(error.message))
  await page.route('**/*', route => {
    const request = route.request()
    if (new URL(request.url()).origin === baseURL && request.method() === 'GET') return route.continue()
    failures.push(request.method() + ' ' + request.url())
    return route.abort()
  })
  return failures
}

test('运营概览按产品和周期分别汇总每日记录、单篇回填与稿件状态', async ({ page, baseURL }) => {
  const product = '仪表盘统计演练'
  const { root, draft } = await setup(page, product)
  const { root: other } = await setup(page, '空白仪表盘演练')
  const post = async (url: string, data: object) => {
    const result = await page.request.post(root + url, { data, headers })
    expect(result.ok()).toBeTruthy()
    return result.json()
  }
  await draft('每日记录与单篇数据分开计算', '小红书', true)
  const { today, accounts: [account] } = await post('/accounts', { channel: '小红书', name: '松页演示一号' })
  const { accounts: [, second] } = await post('/accounts', { channel: '小红书', name: '松页演示二号' })
  const date = (n: number) => new Date(Date.parse(today) - n * 86400000).toISOString().slice(0, 10)
  for (const [id, days, followers, views] of [
    [account.id, 12, 100, 500], [account.id, 4, 120, 0], [account.id, 0, 140, 1250], [second.id, 0, 60, 150],
  ]) {
    await post('/accounts/' + id + '/entries', {
      day: date(days), followers, views, likes: views ? 3 : 0, comments: 0, shares: views ? 1 : 0, previous: null,
    })
  }
  const [{ id, revision, event_id }] = (await (await page.request.get(root + '/publishing')).json()).queue
  const response = await post('/publishing/' + id + '/simulate', {
    account_id: account.id, account_name: account.name, revision, event_id, previous_id: null,
  })
  const { record } = response.records[0]
  const metrics = { views: 5000, likes: 0, comments: null, saves: 120 }
  await post('/publishing/records/' + record.id + '/metrics', { version: record.version, metrics })

  const failures = await observe(page, baseURL)
  await page.goto('/')
  await button(page, product).click()
  await button(page, '运营概览').click()
  await expect(page).toHaveURL(/#dashboard$/)
  const values = page.locator('.dashboard .stat strong')
  await expect(values).toHaveText(['1,400', '8', '1', '—'])
  const accountRows = page.getByRole('region', { name: '账号对比表' }).locator('tbody tr')
  await expect(accountRows).toHaveCount(1)
  await expect(accountRows.locator('td')).toHaveText(['2 / 2', '3 / 14', '200', '1,400', '8'])
  const publications = page.getByRole('region', { name: '单篇回填汇总' })
  await expect(publications.locator('tbody td')).toHaveText(['模拟发布', '1 / 1', '1 篇', '5,000', '0', '—', '120'])
  await expect(page.locator('.dash-activity')).toContainText('已批准 1 份')
  await button(page, date(4) + ' 浏览量 0 次').focus()
  await expect(page.locator('.dash-readout strong')).toHaveText('0 次')
  await button(page, date(3) + ' 浏览量 未录入').click()
  await expect(page.locator('.dash-readout strong')).toHaveText('未录入')
  await button(page, '互动量').click()
  await button(page, '按账号').click()
  await expect(accountRows).toHaveCount(2)
  await button(page, '近 30 天').click()
  await expect(values).toHaveText(['1,900', '12', '1', '—'])
  await expect(page.locator('.dash-plot button')).toHaveCount(30)
  await expect(button(page, '互动量')).toHaveAttribute('aria-pressed', 'true')
  await expect(accountRows).toHaveCount(2)
  await button(page, '刷新运营概览').click()
  await expect(accountRows.first()).toContainText('松页演示一号')
  await button(page, '空白仪表盘演练').click()
  await expect(page.locator('.dashboard .dash-empty').first()).toBeVisible()
  await expect(values).toHaveText(['—', '—', '0', '—'])
  await expect(page.locator('.dashboard')).not.toContainText('松页演示')
  await expect(button(page, '近 30 天')).toHaveAttribute('aria-pressed', 'true')
  await expect(page).toHaveURL(/#dashboard$/)
  await button(page, '前往账号中心').click()
  await expect(page).toHaveURL(/#accounts$/)
  await expect(page.locator('.account-setup')).toBeVisible()
  expect(other).not.toBe(root)
  expect(failures).toEqual([])
})

test('窄屏和明暗主题下显示预留、失败任务、大额统计与两类发布，原样保留缺失项', async ({ page, baseURL }) => {
  const failures = await observe(page, baseURL)
  await page.route('**/dashboard?*', async route => {
    const response = await route.fetch()
    const data: DashboardData = await response.json()
    data.operations.costs = [
      { kind: 'writing', estimated_micro: 12345, held_micro: 75000 },
      { kind: 'plan', estimated_micro: 1155, held_micro: 0 },
    ]
    data.operations.jobs = { ...data.operations.jobs, failed: 1, partial: 2, queued: 2, running: 1 }
    const entry = { day: data.end, views: Number.MAX_SAFE_INTEGER, followers: 1, likes: 9, comments: 1, shares: 2 }
    data.channels.accounts = [1, 2].map(id => ({
      id, name: '松页笔记'.repeat(14) + id, channel: '小红书', entries: [entry],
    }))
    const counts = { posts: 1, measured: 1, view_posts: 1, likes: '0', comments: null, saves: null }
    data.channels.publications = [
      { ...counts, channel: '小红书', kind: 'manual', views: '9007199254740999' },
      { ...counts, channel: '小红书', kind: 'simulation', views: '200' },
    ]
    await route.fulfill({ response, json: data })
  })
  await page.goto('/#dashboard')
  await expect(page.locator('.dashboard .stat strong').first()).toHaveText('18,014,398,509,481,982')
  await expect(page.locator('.dashboard .stat.cost')).toContainText('¥0.0135')
  await expect(page.locator('.dashboard .stat.cost')).toContainText('待核对预留 ¥0.075')
  await expect(page.locator('.dash-activity summary')).toContainText('需关注 3 个')
  await page.locator('.dash-activity summary').click()
  await expect(page.locator('.dash-activity details')).toContainText('部分完成 2')
  await expect(page.locator('.dash-charges')).toContainText('图文策划')
  const records = page.getByRole('region', { name: '单篇回填汇总' })
  await expect(records.getByRole('row').filter({ hasText: '人工登记' })).toContainText('9,007,199,254,740,999')
  await expect(records.getByRole('row').filter({ hasText: '模拟发布' })).toContainText('200')
  await button(page, '浅色模式').click()
  await button(page, '更换背景').click()
  await button(page, '极光').click()
  await button(page, '保存背景').click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await button(page, '按账号').click()
  for (const width of [1280, 961, 820, 375, 320]) {
    await page.setViewportSize({ width, height: 815 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth), String(width)).toBeLessThanOrEqual(width)
  }
  await page.getByRole('button', { name: /^活动任务/ }).click()
  await expect(page).toHaveURL(/#jobs$/)
  expect(failures).toEqual([])
})

test('概览读取失败可重试，慢请求不会覆盖其他周期', async ({ page }) => {
  let fail = true
  let release!: () => void
  const slow = new Promise<void>(resolve => { release = resolve })
  await page.route('**/dashboard?*', async route => {
    if (fail) {
      fail = false
      return route.fulfill({ status: 503, json: { detail: '统计暂不可用' } })
    }
    if (route.request().url().endsWith('days=30')) await slow
    return route.continue()
  })
  await page.goto('/#dashboard')
  await expect(page.getByRole('alert')).toContainText('统计暂不可用')
  await button(page, '重试').click()
  await expect(page.locator('.dash-window')).toBeVisible()
  const first = await page.locator('.dash-window time').innerText()
  const waiting = page.waitForRequest('**/dashboard?days=30')
  await button(page, '近 30 天').click()
  await waiting
  await expect(page.locator('.dash-window')).toHaveCount(0)
  await button(page, '近 7 天').click()
  await expect(page.locator('.dash-window time')).toHaveText(first)
  release()
  await expect(button(page, '近 7 天')).toHaveAttribute('aria-pressed', 'true')
  await page.locator('.dash-activity button').first().click()
  await expect(page).toHaveURL(/#review$/)
})
