import { expect, test, type Page } from '@playwright/test'
import { body, button, headers, setup, title } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

async function fixture(page: Page, name: string) {
  const { root, draft } = await setup(page, name)
  const link = await draft(title, '小红书', true)
  const url = root + '/review/' + link.split('/').pop()
  const read = async () => (await page.request.get(url, { headers })).json()
  const last = await read()
  const updated = await page.request.post(root + '/documents/' + last.history[0].document_id + '/versions',
    { headers, multipart: {
      file: { name: 'notes.md', mimeType: 'text/markdown',
        buffer: Buffer.from('# 松页笔记\n\n离线编辑，单篇导出。\n\n换电脑前请先导出，不支持自动同步。') },
      source: '虚构使用指南 · 第二版',
    } })
  expect(updated.ok()).toBe(true)
  const newBody = body.replace('信号不好', '连不上网').replace('只保存在本机。', '仅保存在本机，不会自动同步。')
  const change = await page.request.post(url + '/edit', { headers, data: {
    title: '校园里的离线笔记指南', body: newBody, audience: '大学新生', kind: '短文', channel: '微信公众号',
    revision: 2, event_id: last.card.event_id, reference: { ...await updated.json(), blocks: [1, 2] },
  } })
  expect(change.ok()).toBe(true)
  await page.goto(link)
  await expect(page.locator('.copy-body')).toHaveText(newBody)
  return { read, newBody }
}

test('对比正文、目标和资料，选择任意旧版，退出不修改稿件', async ({ page, baseURL }, info) => {
  const { read, newBody } = await fixture(page, '版本对比 · 资料与文案')
  const before = await read()
  const requests: string[] = []
  page.on('request', req => {
    if (new URL(req.url()).origin !== baseURL || req.method() !== 'GET') requests.push(req.url())
  })
  await button(page, '对比版本').click()
  const dialog = page.getByRole('dialog', { name: '版本对比' })
  await expect(dialog.getByLabel('选择对比版本')).toHaveValue('2')
  await expect(dialog.getByRole('option', { name: /v2/ })).toHaveText(/已批准/)
  await expect(dialog.locator('.compare-prose')).toHaveText([body, newBody], { useInnerText: false })
  expect(await dialog.locator('.compare-prose').allTextContents()).toEqual([body, newBody])
  await expect(dialog.locator('del').first()).toBeVisible()
  await expect(dialog.locator('ins').first()).toBeVisible()
  await expect(dialog.locator('.compare-meta .compare-new')).toHaveText(['微信公众号', '短文', '读者 · 大学新生'])
  await page.screenshot({ path: info.outputPath('comparison.png') })
  await button(page, '写稿依据').click()
  await expect(dialog).toContainText('虚构使用指南 · 第二版')
  await expect(dialog.locator('.compare-quote.compare-new')).toContainText('换电脑前请先导出')
  await expect(dialog.locator('.compare-file')).toHaveCount(2)
  await button(page, '配图').click()
  await expect(dialog).toContainText('两版都没有配图')
  await dialog.getByLabel('选择对比版本').selectOption('1')
  await expect(dialog.getByRole('button', { name: '文案', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(dialog.locator('.compare-prose').first()).toHaveText(before.history[2].body)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  expect(requests).toEqual([])
  expect(await read()).toEqual(before)
})

test('载入旧文案可取消，保存时保留当前元数据和依据，批准不会继承', async ({ page }, info) => {
  await startWithLightTheme(page)
  const { read, newBody } = await fixture(page, '版本对比 · 编辑与审核')
  const click = (name: string) => button(page, name).click()
  await click('提交审核')
  await click('批准')
  await click('确认批准')
  await expect(button(page, '导出 Markdown')).toBeVisible()
  const approved = await read()
  await page.getByLabel('稿件历史版本').selectOption('1')
  await click('与当前版对比')
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('选择对比版本')).toHaveValue('2')
  for (const width of [968, 740, 540, 390, 320]) {
    await page.setViewportSize({ width, height: 740 })
    expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
    expect(await dialog.locator('.compare-scroll').evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
    await expect(button(page, '载入 v2 文案编辑')).toBeInViewport()
  }
  await page.screenshot({ path: info.outputPath('comparison-mobile.png') })
  await click('载入 v2 文案编辑')
  await expect(page.getByLabel('标题（选填', { exact: false })).toHaveValue(title)
  await expect(page.getByRole('textbox', { name: '正文', exact: true })).toHaveValue(body)
  await expect(page.getByLabel('目标平台')).toHaveValue('微信公众号')
  await expect(page.getByLabel('目标读者')).toHaveValue('大学新生')
  await expect(button(page, '与当前版对比')).toHaveCount(0)
  await expect(button(page, '对比版本')).toHaveCount(0)
  await click('取消编辑')
  await expect(page.locator('.copy-body')).toHaveText(newBody)
  expect(await read()).toEqual(approved)
  await click('对比版本')
  await click('载入 v2 文案编辑')
  await click('保存新版本')
  await expect(page.locator('.review-path .badge')).toHaveText('草稿')
  await expect(button(page, '导出 Markdown')).toHaveCount(0)
  const saved = await read()
  expect(saved.history[0]).toMatchObject({
    revision: 4, title, body, events: [], document_id: approved.history[0].document_id,
    number: 2, excerpts: approved.history[0].excerpts, channel: '微信公众号', audience: '大学新生', kind: '短文',
  })
  expect(saved.history.slice(1)).toEqual(approved.history)
})

test('折叠长文保留改动上下文，其他窗口改稿后不会覆盖新版', async ({ page }) => {
  const { root, draft } = await setup(page, '版本对比 · 长文与并发')
  const link = await draft(title, '小红书')
  const url = root + '/review/' + link.split('/').pop()
  const copy = { title, kind: '短帖', channel: '小红书', audience: '学生' }
  async function edit(revision: number, text: string) {
    const response = await page.request.post(url + '/edit', { headers, data: {
      ...copy, body: text, revision, event_id: 0,
    } })
    expect(response.ok()).toBe(true)
  }
  const context = '课后整理离线笔记，每次保留一份导出文件。👩🏽‍💻\n'.repeat(100)
  const previous = context + '每周导出 2 次。' + context
  const current = context + '每周导出 3 次。' + context
  await edit(2, previous)
  await edit(3, current)
  await page.goto(link)
  await button(page, '对比版本').click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('折叠相同长段').check()
  await expect(dialog.locator('.compare-fold')).toHaveCount(4)
  await expect(dialog.locator('del')).toHaveText('2')
  await expect(dialog.locator('ins')).toHaveText('3')
  await dialog.getByLabel('折叠相同长段').uncheck()
  expect(await dialog.locator('.compare-prose').allTextContents()).toEqual([previous, current])
  await button(page, '载入 v3 文案编辑').click()
  await edit(4, '另一个窗口刚保存的新版。')
  await button(page, '保存新版本').click()
  await expect(page.locator('.review-actions [role=alert]')).toBeVisible()
  await expect(page.getByRole('textbox', { name: '正文', exact: true })).toHaveValue(previous)
  const saved = await (await page.request.get(url, { headers })).json()
  expect(saved.history[0]).toMatchObject({ revision: 5, body: '另一个窗口刚保存的新版。' })
})
