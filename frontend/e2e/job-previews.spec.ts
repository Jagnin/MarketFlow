import { expect, test } from '@playwright/test'
import type { Job } from '../src/features/jobs/api'
import { button, setup, title } from './publishingFixture'

test('任务中心只读预览配图和策划，关闭后清除内容并处理临时结果失效', async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 320, height: 760 })
  await page.emulateMedia({ colorScheme: 'dark' })
  const time = '2026-12-26T10:00:00+08:00'
  const image: Job = {
    id: 51, product_id: 1, kind: 'image', status: 'succeeded', completed: 1, total: 1,
    message: '已生成临时配图。', draft_ids: [], run_id: 12, revision: 3,
    created_at: time, started_at: time, finished_at: time, result_available: true, retryable: false,
  }
  const plan: Job = { ...image, id: 52, kind: 'plan', message: '已生成策划建议。' }
  const unexpected: string[] = []
  const previews = new Set<string>()
  let png: Buffer
  page.on('download', () => unexpected.push('download'))
  await page.route('**/*', route => {
    const request = route.request()
    const { origin, pathname } = new URL(request.url())
    if (origin === baseURL && request.method() === 'GET') {
      if (!pathname.startsWith('/api/')) return route.continue()
      if (pathname === '/api/products') return route.fulfill({ json: [{ id: 1, name: '松页笔记', demo: true }] })
      if (pathname === '/api/products/1/jobs') return route.fulfill({ json: { jobs: [plan, image] } })
      if (pathname === '/api/products/1/jobs/51/result') {
        previews.add('image')
        if (!image.result_available) return route.fulfill({ status: 410, json: { detail: '临时预览已释放。' } })
        return route.fulfill({ contentType: 'image/png', body: png })
      }
      if (pathname === '/api/products/1/jobs/52/result') {
        previews.add('plan')
        return route.fulfill({ json: {
          model: '模拟模型', cost_micro: 800, input_tokens: 10, output_tokens: 20,
          pages: [{ heading: '复习时间表', caption: '<strong>只显示文字</strong>', prompt: '书桌与日历' }],
        } })
      }
    }
    unexpected.push(request.method() + ' ' + request.url())
    return route.abort()
  })

  await page.goto('/#jobs')
  const imageButton = page.getByRole('button', { name: '查看配图' })
  const dialog = page.getByRole('dialog')
  const overflow = () => dialog.evaluate(node => node.scrollWidth - node.clientWidth)
  await expect(imageButton).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  png = await page.screenshot()
  expect(previews.size).toBe(0)
  await imageButton.click()
  const preview = dialog.getByAltText('任务配图预览')
  await expect(preview).toHaveAttribute('src', /^blob:/)
  await expect.poll(() => preview.evaluate(node => (node as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  expect(await overflow()).toBeLessThanOrEqual(0)
  await dialog.getByRole('button', { name: '关闭' }).click()
  await expect(page.locator('.job-image')).toHaveCount(0)

  await page.getByRole('button', { name: '查看策划' }).click()
  await expect(dialog).toContainText('复习时间表')
  await expect(dialog).toContainText('<strong>只显示文字</strong>')
  await expect(dialog).toContainText('书桌与日历')
  await expect(dialog.getByRole('button')).toHaveCount(1)
  expect(await overflow()).toBeLessThanOrEqual(0)
  await page.keyboard.press('Escape')
  await expect(page.getByText('复习时间表', { exact: false })).toHaveCount(0)

  image.result_available = false
  await imageButton.click()
  await expect(dialog.getByRole('alert')).toContainText('临时预览已释放')
  await dialog.getByRole('button', { name: '关闭' }).click()
  await page.getByRole('button', { name: '刷新任务' }).click()
  await expect(page.getByText('临时预览已失效')).toBeVisible()
  await expect(imageButton).toHaveCount(0)
  expect(previews.size).toBe(2)
  expect(unexpected).toEqual([])
})

test('刷新后从已批准稿载入同版底图，只有采用后才退回草稿', async ({ page }) => {
  const { draft, root } = await setup(page, '回到原稿载入底图')
  const url = await draft(title, '小红书', true)
  const product = Number(root.split('/').at(-1))
  const run = Number(url.split('/').at(-1))
  const image: Job = {
    id: 80, product_id: product, run_id: run, revision: 2, kind: 'image', status: 'succeeded',
    completed: 1, total: 1, draft_ids: [], message: '临时底图', result_available: true,
    created_at: '2026-12-26T10:00:00+08:00', started_at: null, finished_at: null, retryable: false,
  }
  await page.route('**' + root + '/jobs', route => route.fulfill({ json: { jobs: [
    { ...image, id: 81, revision: 1 }, image, { ...image, id: 79, run_id: run + 1 },
  ] } }))
  await page.goto(url)
  const png = await page.locator('.brand img').screenshot()
  await page.route('**' + root + '/jobs/80/result', route => route.fulfill({ contentType: 'image/png', body: png }))
  await page.reload()
  const posts: string[] = []
  page.on('request', request => {
    if (request.method() === 'POST') posts.push(new URL(request.url()).pathname)
  })
  await button(page, '添加配图').click()
  await expect(page.getByLabel('后台配图任务').locator('option')).toHaveCount(1)
  await button(page, '载入后台配图').click()
  await expect(page.getByRole('dialog', { name: '中文排版' })).toBeVisible()
  await button(page, '返回底图').click()
  await expect(page.getByAltText('待采用的配图预览')).toBeVisible()
  await expect(page.locator('.badge')).toHaveText('已批准')
  expect(posts.filter(path => !path.endsWith('/cover/scan'))).toEqual([])
  await button(page, '采用配图').click()
  await expect(page.locator('.badge')).toHaveText('草稿')
  await expect(page.getByAltText('当前稿件配图')).toBeVisible()
  expect(posts).not.toContain(root + '/review/' + run + '/cover/generate')
})
