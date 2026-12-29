import { test, expect, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'
import { readFile } from 'node:fs/promises'
import { button, headers, setup, title } from './publishingFixture'

// Local, legible test cards for the preview. Never call a real model or platform.
async function sheets(page: Page) {
  const images: Buffer[] = []
  for (const [index, heading, text] of [
    ['00', title, '松页笔记 · 使用示例'],
    ['01', '从课名和日期开始', '离线也可以记录课堂笔记'],
    ['02', '换电脑前，记得导出', '把笔记保存为 Markdown 文件'],
  ]) {
    if (index === '00' && process.env.MF_POSTER_FIXTURE) {
      images.push(await readFile(process.env.MF_POSTER_FIXTURE))
      continue
    }
    await page.setContent('<style>body{margin:0}</style><article></article>')
    const card = page.locator('article')
    await card.evaluate((el, [i, name, detail]) => {
      const dark = i === '02'
      el.style.cssText = 'box-sizing:border-box;width:768px;height:768px;padding:72px;display:grid;align-content:space-between;' +
        'font:600 30px Microsoft YaHei;color:' + (dark ? '#fff4d9;background:#16493f' : '#16493f;background:#fff6e3')
      el.innerHTML = '<header>松页笔记　 /　 校园学习</header><div style="border-top:3px solid;padding-top:28px">' +
        '<strong style="font-size:146px;color:#c18f4a"></strong><h1 style="font:700 60px SimSun;margin:24px 0"></h1>' +
        '<p style="font-weight:400"></p></div><footer style="font:22px Microsoft YaHei">虚构示例 · 仅供本机测试</footer>'
      el.querySelector('strong')!.textContent = i
      el.querySelector('h1')!.textContent = name
      el.querySelector('p')!.textContent = detail
    }, [index, heading, text])
    images.push(await card.screenshot())
  }
  return images
}

function uploads(images: Buffer[]) {
  return images.map((buffer, index) => ({ name: 'demo-' + index + '.png', mimeType: 'image/png', buffer }))
}

async function fitDialog(page: Page) {
  const dialog = page.getByRole('dialog')
  for (const width of [750, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    expect(await dialog.evaluate(d => d.scrollWidth - d.clientWidth), String(width)).toBe(0)
  }
  await page.setViewportSize({ width: 1320, height: 930 })
}

test.beforeEach(async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 1320, height: 930 })
  await page.context().route('**/*', route => {
    const url = new URL(route.request().url())
    return url.origin === baseURL || url.protocol === 'blob:' ? route.continue() : route.abort()
  })
})

test('整组导入、排序、逐张核对、按序导出与历史批准版本', async ({ page }, info) => {
  const errors: string[] = []
  page.on('pageerror', err => errors.push(err.message))
  const images = await sheets(page)
  const { draft, root } = await setup(page, '松页笔记 · 多图演练 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书')
  const account = await page.request.post(root + '/accounts', { headers, data: { channel: '小红书', name: '松页自习室' } })
  expect(account.ok()).toBeTruthy()
  await page.goto(url)
  const dialog = page.getByRole('dialog')
  const click = (name: string) => button(page, name).click()
  await click('批量制图')
  await click('批量导入')
  const picker = dialog.locator('input[type=file][multiple]')
  await picker.setInputFiles(uploads(Array(10).fill(images[0])))
  await expect(dialog.getByRole('alert')).toContainText('还可选择 9 张')
  await picker.setInputFiles(uploads([images[1], images[0], images[2]]))
  await expect(dialog).toContainText('本组 3 张就绪')
  await click('预览第 2 张')
  await fitDialog(page)
  await page.screenshot({ path: info.outputPath('gallery-import.png') })
  await click('采用整组配图')
  const panel = page.locator('.cover-panel')
  await expect(panel).toContainText('3 / 9')
  await expect(page.locator('.review-path').first()).toContainText('v3')
  await click('选择第 2 张')
  await click('调整顺序')
  await expect(button(page, '保存顺序')).toBeDisabled()
  await click('设为封面')
  await fitDialog(page)
  await page.screenshot({ path: info.outputPath('gallery-order.png') })
  await click('保存顺序')
  await expect(page.locator('.review-path').first()).toContainText('v4')
  await expect(panel.getByRole('button', { name: '选择第 1 张' })).toHaveAttribute('aria-pressed', 'true')
  await click('提交审核')
  await click('批准')
  const approve = button(page, '确认批准')
  await expect(approve).toBeDisabled()
  const confirm = (n: number) => click('确认第 ' + n + ' 张')
  await confirm(1)
  await expect(dialog).toContainText('已确认 1 / 3 张')
  await dialog.getByRole('button', { name: '选择第 1 张' }).click()
  await click('撤销第 1 张确认')
  await expect(dialog).toContainText('已确认 0 / 3 张')
  await confirm(1)
  await click('这张有问题，退回稿件')
  await dialog.getByLabel('退回原因', { exact: false }).fill('核对这张的文字')
  await click('确认退回')
  await expect(page.locator('.manuscript .return-note')).toContainText('第 2 张配图 · 核对这张的文字')
  await click('提交审核')
  await click('批准')
  await expect(dialog).toContainText('已确认 0 / 3 张')
  await fitDialog(page)
  await click('放大预览')
  await click('缩小预览')
  await expect(dialog.locator('.proof-zoom img')).toBeVisible()
  await page.screenshot({ path: info.outputPath('gallery-review.png') })
  await confirm(1)
  await confirm(2)
  await expect(approve).toBeDisabled()
  await confirm(3)
  await expect(dialog).toContainText('已确认 3 / 3 张')
  await approve.click()
  await expect(page.locator('.timeline-log')).toContainText('已逐张确认 3 张配图')
  await click('前往发布中心')
  await click('小红书发布助手')
  await expect(dialog).toContainText('素材包内共 3 张配图')
  await fitDialog(page)
  await page.screenshot({ path: info.outputPath('gallery-publish.png') })
  await dialog.getByRole('button', { name: '查看第 2 张配图' }).click()
  await dialog.getByRole('button', { name: '查看第 2 张大图' }).click()
  await page.keyboard.press('ArrowRight')
  await expect(dialog).toContainText('3 / 3')
  await click('关闭')
  const photo = page.waitForEvent('download')
  await dialog.getByRole('button', { name: '下载第 3 张' }).click()
  const file = await photo
  expect(file.suggestedFilename()).toMatch(/-v4-03\.png$/)
  expect((await readFile(await file.path())).equals(images[2])).toBeTruthy()
  const pack = page.waitForEvent('download')
  await click('下载素材包')
  await (await pack).saveAs(info.outputPath('gallery-demo.zip'))
  await click('登记笔记链接')
  await expect(dialog).toContainText('共 3 张配图')
  await click('关闭')
  await click('模拟发布')
  await click('确认模拟发布')
  await expect(page.locator('.pub-summary')).toContainText('模拟发布于')
  await expect(page.locator('.pub-summary')).toContainText('3 张配图')
  await click('审核中心')
  await page.locator('.queue-entry').filter({ hasText: title }).click()
  await click('选择第 2 张')
  await click('调整顺序')
  await click('后移')
  await click('保存顺序')
  await expect(page.locator('.badge')).toHaveText('草稿')
  await expect(button(page, '导出这张')).toHaveCount(0)
  await page.getByLabel('稿件历史版本').selectOption('1')
  await page.locator('.old-copy').getByRole('button', { name: '选择第 2 张' }).click()
  const previous = await page.getByAltText('历史版本配图').getAttribute('src')
  expect((await (await page.request.get(previous!)).body()).equals(images[1])).toBeTruthy()
  await click('发布中心')
  await page.getByRole('button', { name: /发布记录 1/ }).click()
  await click('查看内容')
  await click('查看第 2 张配图')
  await expect(page.getByAltText('发布配图')).toHaveAttribute('src', previous!)
  await expect(button(page, '下载第 2 张')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('整组生成可中止与续画，校正、恢复、移除只作用于选中图片', async ({ page }, info) => {
  await startWithLightTheme(page)
  const images = await sheets(page)
  const { draft, root } = await setup(page, '松页笔记 · 绘图重试 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书')
  const api = root + '/review/' + url.split('/').at(-1)
  const version = async () => (await (await page.request.get(api)).json()).card.revision
  const calls: string[] = []
  let release = () => {}
  const wait = new Promise<void>(resolve => { release = resolve })
  await page.route('**/cover/status', route => route.fulfill({ json: { installed: true, enabled: true } }))
  await page.route('**/cover/scan', route => route.fulfill({ json: { available: false, regions: [] } }))
  await page.route('**/cover/generate', async route => {
    const data = route.request().postDataJSON()
    calls.push(data.prompt)
    if (calls.length === 1) await wait
    if (calls.length === 2) return route.fulfill({ status: 503, json: { detail: '测试中断' } })
    const photo = calls.length === 1 ? 0 : calls.length === 4 ? 2 : 1
    return route.fulfill({ contentType: 'image/png', body: images[photo] })
  })
  await page.goto(url)
  const click = (name: string) => button(page, name).click()
  const dialog = page.getByRole('dialog')
  await click('批量制图')
  await expect(dialog.getByLabel('生成张数')).toHaveValue('3')
  await expect(dialog.getByLabel('画面比例')).toHaveValue('portrait')
  await fitDialog(page)
  await click('生成整组预览')
  await expect.poll(() => calls.length).toBe(1)
  await click('本张完成后停止')
  release()
  await expect(button(page, '继续生成')).toBeVisible()
  expect(calls).toHaveLength(1)
  await click('继续生成')
  await expect(dialog.getByRole('alert')).toContainText('第 2 张生成失败')
  await expect(button(page, '采用整组配图')).toBeDisabled()
  await click('继续生成')
  await expect(button(page, '采用整组配图')).toBeEnabled()
  expect(calls).toHaveLength(4)
  expect(calls[1]).toBe(calls[2])
  expect(new Set(calls).size).toBe(3)
  expect(await version()).toBe(2)
  await click('预览第 2 张')
  await click('重新生成此图')
  await expect(button(page, '采用整组配图')).toBeEnabled()
  expect(calls).toHaveLength(5)
  expect(calls[4]).toBe(calls[1])
  await click('预览第 1 张')
  await page.screenshot({ path: info.outputPath('gallery-batch-test.png') })
  await click('采用整组配图')
  await expect(dialog).toHaveCount(0)
  expect(await version()).toBe(3)
  await click('选择第 2 张')
  await click('校正文字')
  await expect(dialog.getByLabel('第 2 张文字')).toHaveValue('')
  await dialog.getByLabel('第 2 张文字').fill('先写课名和日期')
  await click('采用排版')
  await expect(page.locator('.cover-panel .caption-text')).toContainText('先写课名和日期')
  await click('选择第 1 张')
  await expect(page.locator('.cover-panel .caption-text')).toHaveCount(0)
  await click('选择第 2 张')
  await click('恢复底图')
  await click('确认恢复')
  await expect(dialog).toHaveCount(0)
  expect((await (await page.request.get(api + '/versions/5/cover?position=2')).body()).equals(images[1])).toBeTruthy()
  await click('移除')
  await click('确认移除')
  await expect(page.locator('.cover-panel')).toContainText('2 / 9')
  await click('追加配图')
  await click('导入图片')
  await dialog.locator('input[type=file]').setInputFiles(uploads([images[1]]))
  await click('采用配图')
  await expect(page.locator('.cover-panel')).toContainText('3 / 9')
  await expect(button(page, '选择第 3 张')).toHaveAttribute('aria-pressed', 'true')
  expect((await (await page.request.get(api + '/versions/7/cover?position=3')).body()).equals(images[1])).toBeTruthy()
  expect((await (await page.request.get(api + '/versions/7/cover')).body()).equals(images[0])).toBeTruthy()
  await click('编辑')
  await expect(page.getByLabel('目标平台')).toBeDisabled()
  await click('取消编辑')
  await click('深色模式')
  await click('调整顺序')
  const slots = dialog.locator('.order-grid button')
  await slots.nth(2).dragTo(slots.first())
  await expect(button(page, '保存顺序')).toBeEnabled()
  await click('取消')
  expect(await version()).toBe(7)
})
