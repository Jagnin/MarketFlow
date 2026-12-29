import { expect, test, type Page } from '@playwright/test'
import type { Job } from '../src/features/jobs/api'

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

test('批量模板写稿后离开写稿页，任务、日志和稿件按项目保留', async ({ page }) => {
  const topic = '断网时如何记录两门课的笔记？'
  await page.goto('/#write')
  await page.getByLabel('写作主题').fill(topic)
  await button(page, '小红书短帖 + 公众号短文').click()
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  const accepted = page.waitForResponse('**/api/products/1/drafts/batch/template')
  await button(page, '生成 2 份模板草稿').click()
  const response = await accepted
  expect(response.status()).toBe(202)
  const { id }: Job = await response.json()
  await button(page, '任务中心').click()
  await expect(page).toHaveURL(/#jobs$/)
  const row = page.getByRole('region', { name: '任务 #' + id, exact: true })
  await expect(row.getByText('已完成', { exact: true })).toBeVisible()
  await expect(row.getByRole('progressbar')).toHaveAttribute('value', '2')
  await expect(row.getByRole('progressbar')).toHaveAttribute('max', '2')
  const drafts = row.getByRole('button', { name: /^打开稿件 #/ })
  await expect(drafts).toHaveCount(2)
  await expect(row).toContainText(topic)
  await expect(drafts.first()).toContainText('小红书 · 短帖')
  await expect(drafts.last()).toContainText('微信公众号 · 短文')
  await page.mouse.move(0, 0)
  await page.screenshot({ path: test.info().outputPath('jobs.png'), fullPage: true, animations: 'disabled' })
  await page.reload()
  await expect(row.getByRole('heading')).toHaveText('本机模板写稿')
  await row.getByRole('button', { name: '任务日志' }).click()
  const log = page.getByRole('dialog', { name: '任务日志 #' + id })
  await expect(log.getByRole('listitem').first()).toContainText('已保存 2 份草稿')
  await expect(log.getByRole('listitem').last()).toContainText('队列')
  await log.getByRole('button', { name: '查看相关运行日志' }).click()
  await expect(page.getByLabel('搜索日志')).toHaveValue('#' + id)
  const related = page.getByRole('list', { name: '日志记录' })
  await expect(related.getByRole('listitem')).toHaveCount(2)
  await expect(related).toContainText('job_completed')
  await expect(related).toContainText('job_started')
  await expect(related).toContainText(response.headers()['x-marketflow-trace'])
  await expect(related).not.toContainText(topic)
  await button(page, '任务中心').click()

  await button(page, '晴格清单').click()
  await expect(page.getByRole('region', { name: '任务列表' })).toBeVisible()
  await expect(row).toHaveCount(0)
  await button(page, '松页笔记').click()
  await expect(drafts).toHaveCount(2)
  for (const width of [1024, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 840 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await drafts.last().click()
  await expect(page).toHaveURL(/#review\/1\/\d+$/)
  await expect(page.locator('.manuscript')).toContainText(topic)
  await expect(page.locator('.manuscript')).toContainText('微信公众号')
})

test('模拟写稿任务，取消前提示费用，确认后只提交一次', async ({ page }) => {
  const time = '2026-12-26T10:00:00+08:00'
  const job: Job = {
    id: 45, product_id: 1, kind: 'writing', status: 'running', completed: 0, total: 2,
    message: '正在请求第一份文稿。', draft_ids: [], run_id: null, revision: null,
    created_at: time, started_at: time, finished_at: null, result_available: false, retryable: false,
  }
  let cancellations = 0
  await page.route('**/api/products/1/jobs', route => route.fulfill({ json: { jobs: [job] } }))
  await page.route('**/api/products/1/jobs/45/cancel', async route => {
    expect(route.request().method()).toBe('POST')
    expect(route.request().postDataJSON()).toEqual({})
    cancellations++
    await route.fulfill({ json: { ...job, status: 'cancelling', message: '正在取消。' } })
    job.status = 'cancelled'
    job.finished_at = time
    job.message = '已停止后续写稿。'
  })
  await page.goto('/#jobs')
  const row = page.getByRole('region', { name: '任务 #45' })
  await button(page, '进行中 1').click()
  await row.getByRole('button', { name: '取消任务' }).click()
  const dialog = page.getByRole('dialog', { name: '取消任务 #45' })
  await expect(dialog).toContainText('仍可能产生费用')
  await button(page, '返回').click()
  expect(cancellations).toBe(0)
  await row.getByRole('button', { name: '取消任务' }).click()
  await button(page, '确认取消').click()
  await expect(row.getByText('已取消', { exact: true })).toBeVisible()
  await expect(row.getByRole('button', { name: /取消任务|重试/ })).toHaveCount(0)
  expect(cancellations).toBe(1)
})
