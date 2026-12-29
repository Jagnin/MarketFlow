import { test, expect } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'
import { readFile } from 'node:fs/promises'

import { approveWithCover, headers, button, title, body, setup } from './publishingFixture'

test('发布队列、配图、确认模拟、回填与撤销按项目和版本隔离', async ({ page, baseURL }, info) => {
  await startWithLightTheme(page)
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL) return route.continue()
    errors.push(url.origin)
    return route.abort()
  })
  await page.setViewportSize({ width: 1320, height: 940 })
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', { value: {
      writeText: async (text: string) => { document.documentElement.dataset.copied = text },
    } })
  })
  const { draft, root } = await setup(page, '松页笔记体验版')
  const reviewUrl = await draft(title, '小红书')
  await page.goto(reviewUrl)
  await button(page, '发布中心').click()
  await expect(page.locator('.pub-empty')).toContainText('暂无待发布稿件')
  await draft('如何导出一篇笔记', 'B站', true)
  await draft('给课堂笔记留三个位置', '微信公众号', true)
  await page.goto(reviewUrl)
  const image = await approveWithCover(page)
  const queue = page.locator('.pub-item')
  await expect(queue).toHaveCount(3)
  await expect(button(page, '模拟发布')).toBeDisabled()
  const dialog = page.getByRole('dialog')
  for (const name of ['松页自习室', '松页笔记校园号']) {
    await button(page, '添加发布账号').click()
    await expect(dialog.getByLabel('所属平台')).toBeDisabled()
    await dialog.getByLabel('账号名称').fill(name)
    await button(page, '确认添加').click()
    await expect(dialog).toHaveCount(0)
  }
  const account = page.getByLabel('发布账号', { exact: true })
  await account.selectOption({ label: '松页自习室' })
  await account.selectOption({ label: '松页笔记校园号' })
  await expect(page.locator('.pub-copy')).toContainText(title)
  await button(page, '关闭提示').click()
  await button(page, '查看封面大图').click()
  await expect(page.getByAltText('发布配图大图')).toBeVisible()
  await button(page, '关闭').click()
  await page.screenshot({ path: info.outputPath('publishing.png'), fullPage: true })
  await button(page, '复制文案').click()
  await expect(page.locator('html')).toHaveAttribute('data-copied', title + '\n\n' + body)
  for (const [name, bytes] of [['下载配图', image], ['导出文案', Buffer.from(title + '\n\n' + body)]] as const) {
    const download = page.waitForEvent('download')
    await button(page, name).click()
    const file = await download
    expect((await readFile(await file.path())).equals(bytes)).toBeTruthy()
  }
  const simulate = button(page, '模拟发布')
  await simulate.click()
  await button(page, '取消').click()
  await simulate.click()
  await expect(page.locator('.pub-destination')).toContainText('松页笔记校园号')
  await button(page, '确认模拟发布').click()
  await expect(page.locator('.pub-summary')).toContainText('模拟发布于')
  await button(page, '保存数据').click()
  await expect(page.getByRole('alert')).toContainText('至少填一项')
  await page.getByLabel('浏览', { exact: true }).fill('320')
  await page.getByLabel('点赞', { exact: true }).fill('0')
  await page.getByLabel('收藏', { exact: true }).fill('18')
  await button(page, '查看内容').click()
  await button(page, '返回记录').click()
  await expect(page.getByLabel('点赞', { exact: true })).toHaveValue('0')
  await button(page, '保存数据').click()
  await expect(page.locator('.pub-numbers strong')).toHaveText(['320', '0', '18', '—'])
  await page.reload()
  await page.getByRole('button', { name: /发布记录 1/ }).click()
  await expect(page.locator('.pub-numbers strong')).toHaveText(['320', '0', '18', '—'])
  await button(page, '修改数据').click()
  await page.getByLabel('评论', { exact: true }).fill('7')
  await button(page, '保存数据').click()
  await expect(page.locator('.pub-numbers strong')).toHaveText(['320', '0', '18', '7'])
  await button(page, '关闭提示').click()
  await button(page, '深色模式').click()
  await page.locator('.publishing').evaluate(async root => {
    await Promise.all(root.getAnimations({ subtree: true }).map(a => a.finished.catch(() => {})))
  })
  await page.screenshot({ path: info.outputPath('post-metrics.png'), fullPage: true })
  const accounts = (await (await page.request.get(root + '/accounts')).json()).accounts
  expect(accounts.every((a: { entries: unknown[] }) => !a.entries.length)).toBeTruthy()
  await button(page, '撤销模拟').click()
  await button(page, '移回队列').click()
  await expect(queue).toHaveCount(3)
  for (const width of [1024, 750, 390, 320]) {
    await page.setViewportSize({ width, height: 860 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), String(width)).toBeLessThanOrEqual(0)
    if (width === 390) await page.screenshot({ path: info.outputPath('publish-mobile.png'), fullPage: true })
  }
  await page.getByLabel('切换稿件').selectOption({ index: 1 })
  await expect(simulate).toBeDisabled()
  await page.getByLabel('切换稿件').selectOption({ index: 0 })
  await simulate.click()
  await button(page, '确认模拟发布').click()
  await expect(page.getByLabel('浏览', { exact: true })).toHaveValue('')
  await page.setViewportSize({ width: 1280, height: 800 })
  const reviewPath = root + '/review/' + reviewUrl.split('/').at(-1)
  const current = (await (await page.request.get(reviewPath)).json()).card
  const revised = await page.request.post(reviewPath + '/edit', { headers, data: {
    revision: current.revision, event_id: current.event_id, channel: current.channel,
    kind: current.kind, audience: current.audience, title: '新版待审核', body: '这是未审的新版本。',
  } })
  expect(revised.ok()).toBeTruthy()
  await button(page, '刷新发布中心').click()
  await expect(page.locator('.pub-approved')).toContainText('历史批准版')
  await expect(button(page, '撤销模拟')).toHaveCount(0)
  await button(page, '查看内容').click()
  await expect(page.locator('.pub-copy')).toContainText(title)
  await expect(button(page, '复制文案')).toHaveCount(0)
  await expect(button(page, '下载配图')).toHaveCount(0)
  await button(page, '晴格清单').click()
  await expect(page.locator('.pub-empty')).toBeVisible()
  expect(errors).toEqual([])
})

test('通用稿跳转编辑，已打开的待发布稿在别处改版后拒绝确认', async ({ page }) => {
  const { draft, root } = await setup(page, '发布并发示例')
  const review = await draft('通用练习', '通用', true)
  await page.goto(review)
  await button(page, '前往发布中心').click()
  await expect(button(page, '模拟发布')).toBeDisabled()
  await button(page, '去编辑稿件').click()
  await expect(button(page, '编辑')).toBeVisible()
  const target = await draft('选题甲', '小红书', true)
  await page.request.post(root + '/accounts', { headers, data: { channel: '小红书', name: '模拟账号' } })
  await page.goto(target)
  await button(page, '前往发布中心').click()
  await button(page, '模拟发布').click()
  const url = root + '/review/' + target.split('/').at(-1)
  const { card } = await (await page.request.get(url)).json()
  const edited = await page.request.post(url + '/edit', { headers, data: {
    title: '另一个版本', body: '新的草稿', kind: card.kind, audience: card.audience, channel: card.channel,
    revision: card.revision, event_id: card.event_id,
  } })
  expect(edited.ok()).toBeTruthy()
  await button(page, '确认模拟发布').click()
  await expect(page.getByRole('alert')).toContainText('已变化')
  await button(page, '刷新发布中心').click()
  await expect(page.locator('.pub-stale')).toContainText('重新核对')
  await expect(page.locator('.pub-item')).toHaveCount(1)
  await expect(page.locator('.pub-item')).toContainText('通用练习')
})
