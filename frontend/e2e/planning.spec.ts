import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { body, button, setup, title } from './publishingFixture'

const sample = [
  ['校园里的离线笔记', '没有网络，也能记完一堂课', '一只松绿色纸鹤停在翻开的空白笔记本上，窗边的木课桌洒满晨光，背景是虚化的教室'],
  ['教室里信号不好', '先把这节课的要点记下来', '清晨的木课桌上摆着绿色笔记本、铅笔和小纸鹤'],
  ['从课名和日期开始', '给今天的笔记留个清晰的开头', '俯拍摊开的纸质笔记本，三种颜色的便利贴并排摆放'],
  ['换电脑前，记得导出', '把单篇笔记保存为 Markdown 文件', '课桌上的电脑、绿色纸鹤和一个绿色的优盘，傍晚阳光'],
].map(([heading, caption, prompt]) => ({ heading, caption, prompt }))

async function sources(page: Page) {
  const images: Buffer[] = []
  for (const [i, color] of ['#aec8b1', '#b19a82', '#668872', '#b0bccc'].entries()) {
    if (process.env.MF_PLAN_FIXTURE) {
      images.push(await readFile(join(process.env.MF_PLAN_FIXTURE, 'raw-' + (i + 1) + '.png')))
    } else {
      await page.setContent('<div style="width:768px;height:1024px;background:' + color + '"></div>')
      images.push(await page.locator('div').screenshot())
    }
  }
  return images
}

test.beforeEach(async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1320, height: 930 })
  await page.context().route('**/*', route => {
    const url = new URL(route.request().url())
    return url.origin === baseURL || url.protocol === 'blob:' ? route.continue() : route.abort()
  })
})

test('方案可单独保存，本地续画与排版后整组采用，逐图重审并明确替换', async ({ page }, info) => {
  test.setTimeout(45000)
  const errors: string[] = []
  page.on('pageerror', err => errors.push(err.message))
  const pictures = await sources(page)
  const { draft } = await setup(page, '松页笔记 · 图文策划 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书', true)
  const calls: string[] = []
  let finishCover!: () => void
  const cover = new Promise<void>(resolve => { finishCover = resolve })
  await page.route('**/cover/status', route => route.fulfill({ json: { installed: true, enabled: true } }))
  await page.route('**/cover/generate', async route => {
    const prompt: string = route.request().postDataJSON().prompt
    calls.push(prompt)
    if (calls.length === 1) await cover
    if (calls.length === 2) return route.fulfill({ status: 503, json: { detail: '模拟中断' } })
    const index = sample.findIndex(row => prompt.includes(row.prompt))
    return route.fulfill({ contentType: 'image/png', body: pictures[index] })
  })
  await page.goto(url)
  const dialog = page.getByRole('dialog')
  const click = (name: string) => button(page, name).click()
  const field = (name: string) => dialog.getByLabel(name, { exact: true })
  const select = (n: number) => click('编辑第 ' + n + ' 张')
  const revision = page.locator('.review-path').first()
  await click('AI 图文策划')
  await expect(field('图片总数')).toHaveValue('4')
  await expect(button(page, '预览 DeepSeek 策划请求')).toBeDisabled()
  await field('图上短句').fill('【待补充】')
  await expect(button(page, '本机生成整组配图')).toBeDisabled()
  for (const [i, p] of sample.entries()) {
    await select(i + 1)
    await field('图上标题').fill(p.heading)
    await field('图上短句').fill(p.caption)
    await field('画面描述').fill(p.prompt)
  }
  await click('保存方案')
  await expect(dialog).toContainText('方案已保存')
  await click('关闭')
  await expect(revision).toContainText('v2')
  await expect(revision).toContainText('已批准')
  await page.reload()
  await click('AI 图文策划')
  await expect(field('图上短句')).toHaveValue(sample[0].caption)
  await click('本机生成整组配图')
  await click('本张完成后停止')
  finishCover()
  await expect(button(page, '继续生成配图')).toBeEnabled()
  expect(calls).toHaveLength(1)
  await click('继续生成配图')
  await expect(dialog.getByRole('alert')).toContainText('模拟中断')
  await expect(dialog).toContainText('已完成 1 / 4 张')
  await click('继续生成配图')
  await expect(button(page, '采用整组配图')).toBeEnabled()
  expect(calls).toHaveLength(5)
  expect(calls[1]).toBe(calls[2])
  expect(calls[0]).not.toContain(sample[0].caption)
  await select(2)
  await field('画面描述').fill(sample[1].prompt + '，窗台放着书')
  await click('继续生成配图')
  await expect(button(page, '采用整组配图')).toBeEnabled()
  expect(calls).toHaveLength(6)
  expect(calls[5]).toContain('窗台放着书')
  await select(1)
  const caption = '没网也能记完一堂课'
  await field('图上短句').fill(caption)
  await expect(button(page, '采用整组配图')).toHaveCount(0)
  await click('更新文字排版')
  await expect(button(page, '采用整组配图')).toBeEnabled()
  expect(calls).toHaveLength(6)
  const preview = page.getByAltText('第 1 张排版预览')
  await expect(preview).toBeVisible()
  expect(await preview.evaluate((el: HTMLImageElement) => el.naturalHeight)).toBe(1024)
  await page.screenshot({ path: info.outputPath('plan-studio.png') })
  for (const width of [990, 750, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    expect(await dialog.evaluate(d => d.scrollWidth - d.clientWidth), String(width)).toBe(0)
  }
  await page.setViewportSize({ width: 1320, height: 930 })
  await click('采用整组配图')
  await expect(revision).toContainText('v3')
  await expect(revision).toContainText('草稿')
  await expect(page.locator('.cover-panel')).toContainText(caption)
  await expect(page.locator('.copy-body')).toHaveText(body)
  await click('提交审核')
  await click('批准')
  for (let i = 1; i <= 4; i++) {
    await expect(button(page, '确认批准')).toBeDisabled()
    await click('确认第 ' + i + ' 张')
  }
  await click('确认批准')
  await expect(page.locator('.timeline-log')).toContainText('已逐张确认 4 张配图')
  await click('AI 图文策划')
  await expect(field('图上短句')).toHaveValue(caption)
  page.once('dialog', d => d.accept())
  await field('图片总数').selectOption('1')
  await click('本机生成整组配图')
  await expect(button(page, '采用整组配图')).toBeDisabled()
  await dialog.getByRole('checkbox').check()
  await field('图上标题').fill('校园自习时，离线也能记笔记')
  await click('更新文字排版')
  await expect(dialog.getByRole('checkbox')).not.toBeChecked()
  await dialog.getByRole('checkbox').check()
  await click('采用整组配图')
  await expect(revision).toContainText('v4')
  await expect(page.locator('.cover-panel')).toContainText('1 / 9')
  await page.getByLabel('稿件历史版本').selectOption({ label: 'v3 历史' })
  await expect(page.locator('.timeline-log')).toContainText('已逐张确认 4 张配图')
  await expect(page.locator('.old-copy .caption-text')).toContainText(caption)
  await page.locator('.old-copy').getByRole('button', { name: '选择第 4 张' }).click()
  await expect(page.locator('.old-copy .caption-text')).toContainText(sample[3].caption)
  await expect(page.getByAltText('历史版本配图')).toHaveJSProperty('naturalHeight', 1024)
  expect(errors).toEqual([])
})

test('DeepSeek 策划须单独确认，取消保留编辑，返回建议仍需手动保存', async ({ page }, info) => {
  const { draft } = await setup(page, '松页笔记 · 策划确认 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书')
  const confirmations: unknown[] = []
  const previews: unknown[] = []
  await page.route('**/plan?revision=*', r => r.fulfill({ json: { enabled: true, plan: null } }))
  await page.route('**/plan/preview', r => {
    previews.push(r.request().postDataJSON())
    return r.fulfill({ json: {
      ticket: 'test' + previews.length, model: '测试模型', max_tokens: 2304, estimate_micro: 20000,
      messages: [{ role: 'system', content: '仅供演练' }, { role: 'user', content: body }],
      budget: { daily_limit: 50000, monthly_limit: 700000, held: 0, month: 0, today: 0 },
    } })
  })
  await page.route('**/plan/confirm', r => {
    confirmations.push(r.request().postDataJSON())
    return r.fulfill({ json: { pages: sample, model: '测试模型', cost_micro: 700, input_tokens: 30, output_tokens: 80 } })
  })
  await page.goto(url)
  const dialog = page.getByRole('dialog')
  const click = (name: string) => button(page, name).click()
  await click('AI 图文策划')
  const heading = dialog.getByLabel('图上标题', { exact: true })
  await heading.fill('手改封面')
  await click('预览 DeepSeek 策划请求')
  await expect(dialog).toContainText('本次预留 ¥0.02')
  await expect(button(page, '确认付费策划')).toBeDisabled()
  await expect(dialog).toContainText(body)
  await click('取消')
  await expect(heading).toHaveValue('手改封面')
  expect(confirmations).toHaveLength(0)
  await click('预览 DeepSeek 策划请求')
  await dialog.getByRole('checkbox').check()
  await click('确认付费策划')
  await expect(heading).toHaveValue(sample[0].heading)
  await expect(dialog).toContainText('方案未保存')
  await expect(dialog).toContainText('本次估算 ¥0.0007')
  expect(Object.keys(previews[0] as object).sort()).toEqual(['count', 'event_id', 'revision', 'style'])
  expect(confirmations).toEqual([{ ticket: 'test2', confirm_charge: true }])
  await click('保存方案')
  await expect(dialog).toContainText('方案已保存')
  await click('关闭')
  await expect(page.locator('.review-path').first()).toContainText('v2')
})

test('从原稿提炼方案、补齐要点、跨窗口冲突和保存画幅', async ({ page }, info) => {
  const { draft } = await setup(page, '松页笔记 · 方案版本 ' + info.repeatEachIndex)
  const other = await page.context().newPage()
  await page.goto(await draft(title, '微信公众号'))
  await expect(button(page, '添加配图')).toBeVisible()
  await expect(button(page, 'AI 图文策划')).toHaveCount(0)
  const url = await draft(title, '小红书')
  for (const tab of [page, other]) {
    await tab.goto(url)
    await button(tab, 'AI 图文策划').click()
    await expect(tab.getByLabel('图上标题', { exact: true })).toHaveValue(title)
    await expect(button(tab, '保存方案')).toBeEnabled()
  }
  const dialog = page.getByRole('dialog')
  await dialog.getByText('对照原稿').click()
  await expect(dialog).toContainText(body)
  await dialog.getByLabel('画幅').selectOption('square')
  await dialog.getByLabel('图上标题', { exact: true }).fill('课间笔记')
  await dialog.getByLabel('图片总数').selectOption('5')
  await expect(button(page, '保存方案')).toBeDisabled()
  await expect(dialog.getByLabel('图上短句', { exact: true })).toHaveValue(/待补充/)
  await dialog.getByLabel('图上短句', { exact: true }).fill('换电脑前导出备份')
  await dialog.getByLabel('画面描述', { exact: true }).fill('书桌上的移动硬盘')
  await button(page, '保存方案').click()
  await expect(dialog).toContainText('方案已保存')
  await button(other, '保存方案').click()
  await expect(other.getByRole('alert')).toContainText('策划草案已变化')
  await other.close()
  await button(page, '关闭').click()
  await button(page, 'AI 图文策划').click()
  await expect(dialog.getByLabel('画幅')).toHaveValue('square')
  await expect(dialog.getByLabel('图片总数')).toHaveValue('5')
  await expect(dialog.getByLabel('图上标题', { exact: true })).toHaveValue('课间笔记')
})

test('浏览器延迟返回 PNG 时复用同一底图，整组只采用一次', async ({ page }, info) => {
  const { draft } = await setup(page, '松页笔记 · 延迟编码 ' + info.repeatEachIndex)
  const [cover] = await sources(page)
  let drawn = 0
  let adopted = 0
  await page.route('**/cover/status', route => route.fulfill({ json: { installed: true, enabled: true } }))
  await page.route('**/cover/generate', route => {
    drawn++
    return route.fulfill({ contentType: 'image/png', body: cover })
  })
  page.on('request', request => { if (request.url().endsWith('/cover/series')) adopted++ })
  await page.goto(await draft(title, '小红书'))
  await button(page, 'AI 图文策划').click()
  page.once('dialog', d => d.accept())
  await page.getByLabel('图片总数').selectOption('1')
  await page.evaluate(() => {
    const encode = HTMLCanvasElement.prototype.toBlob
    HTMLCanvasElement.prototype.toBlob = function (callback, type) {
      encode.call(this, blob => window.addEventListener('late-png', () => callback(blob), { once: true }), type)
    }
  })
  await button(page, '本机生成整组配图').click()
  await button(page, '采用整组配图').click()
  await expect(page.locator('.review-path').first()).toContainText('v3')
  await page.evaluate(() => window.dispatchEvent(new Event('late-png')))
  await expect(page.locator('.cover-panel .caption-text')).toContainText(title)
  expect(drawn).toBe(1)
  expect(adopted).toBe(1)
})
