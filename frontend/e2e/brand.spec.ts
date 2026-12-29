import { expect, test, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'
import { join } from 'node:path'
import { readFile, writeFile } from 'node:fs/promises'
import { button, headers, setup, title } from './publishingFixture'

const outline = [
  ['教室没网，笔记照样记', '断网也能新建和编辑本机笔记，先把这节课记下来。'],
  ['先建本机笔记', '在当前电脑新建笔记，用课名和日期作标题。'],
  ['一页分成三块记', '关键概念、老师举例、没弄懂的问题各占一块。'],
  ['换电脑先导出带走', '笔记只存当前设备，离开前导出 Markdown 或纯文本副本。'],
].map(([heading, caption], i) => ({ heading, caption, prompt: '校园书桌上的场景 ' + i }))

async function pictures(page: Page) {
  const result = []
  for (let i = 0; i < 4; i++) {
    const name = 'raw-' + (i + 1) + '.png'
    const folder = process.env.MF_PLAN_FIXTURE
    if (!folder) await page.setContent('<div style="width:768px;height:1024px;background:hsl(' + i * 48 + ',40%,85%)"></div>')
    const buffer = folder ? await readFile(join(folder, name)) : await page.locator('div').screenshot()
    result.push({ name, buffer, mimeType: 'image/png' })
  }
  return result
}

test('旧版底图智能编排，逐页校正，品牌默认与稿件快照独立', async ({ page, baseURL }, info) => {
  test.setTimeout(45000)
  page.setDefaultTimeout(6000)
  const blocked: string[] = []
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await page.context().route('**/*', r => {
    const url = new URL(r.request().url())
    if (url.origin === baseURL && !/\/(generate|preview|confirm)$/.test(url.pathname)) return r.continue()
    blocked.push(url.pathname)
    return r.abort()
  })
  await page.route('**/cover/scan', r => r.fulfill({ json: { available: false, regions: [] } }))
  await page.setViewportSize({ width: 1350, height: 990 })
  const photos = await pictures(page)
  const { root, draft } = await setup(page, '松页笔记 · 品牌 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书')
  const endpoint = root + '/review/' + url.split('/').at(-1)
  const dialog = page.getByRole('dialog')
  const click = (name: string) => button(page, name).click()
  const field = (name: string) => dialog.getByLabel(name, { exact: true })
  await page.goto(url)
  await click('批量制图')
  await click('批量导入')
  await dialog.locator('input[type=file][multiple]').setInputFiles(photos)
  await click('采用整组配图')
  await expect(dialog).toHaveCount(0)
  const save = await page.request.post(endpoint + '/plan/save', { headers, data: {
    revision: 3, event_id: 0, version: 0, style: '松绿与奶油白的立体纸雕插画', shape: 'portrait', pages: outline,
  } })
  expect(save.ok()).toBeTruthy()
  await click('AI 图文策划')
  await expect(field('本页版式')).toHaveValue('classic')
  await click('整组智能排版')
  await click('品牌设置')
  await field('品牌名称').fill('松页笔记')
  await field('主字体').selectOption('serif')
  await click('海湾')
  await expect(button(page, '海湾')).toHaveAttribute('aria-pressed', 'true')
  await click('松林')
  await click('设为项目默认')
  await expect(button(page, '已设为项目默认')).toBeDisabled()
  await click('编辑第 3 张')
  await expect(field('要点 1')).toHaveValue('关键概念')
  await expect(field('要点 3')).toHaveValue('没弄懂的问题')
  await field('要点 2').fill('关键概念')
  await expect(button(page, '沿用本版底图排版')).toBeDisabled()
  await field('要点 2').fill('老师举例')
  await field('要点 3').fill('课后问题')
  await field('图上短句').fill('下课后，先回看还没弄懂的问题。')
  await click('编辑第 4 张')
  await field('图上标题').fill('换电脑前，先导出单篇笔记')
  await field('图上短句').fill('暂不支持跨设备同步，可导出 Markdown 或纯文本。')
  await click('沿用本版底图排版')
  await expect(button(page, '采用整组配图')).toBeDisabled()
  await click('编辑第 3 张')
  await expect(page.getByAltText('第 3 张排版预览')).toBeVisible()
  await page.screenshot({ path: info.outputPath('brand-studio.png') })
  for (const width of [1024, 910, 750, 390, 320]) {
    await page.setViewportSize({ width, height: 850 })
    expect(await dialog.evaluate(d => d.scrollWidth - d.clientWidth), String(width)).toBe(0)
  }
  await page.setViewportSize({ width: 1350, height: 990 })
  await click('暮紫')
  await expect(button(page, '更新文字排版')).toBeEnabled()
  await click('更新文字排版')
  await expect(button(page, '采用整组配图')).toBeDisabled()
  await click('使用项目默认')
  await click('更新文字排版')
  await dialog.getByRole('checkbox').check()
  await click('采用整组配图')
  await expect(dialog).toHaveCount(0)
  const stored = async () => (await (await page.request.get(endpoint)).json()).history[0]
  const item = await stored()
  expect(item.revision).toBe(4)
  for (const [i, variant] of ['cover','step','knowledge','summary'].entries()) {
    const design = item.images[i].layout[0].design
    expect(design).toMatchObject({ index: i, total: 4, variant, brand: { name: '松页笔记', font: 'serif', palette: 'pine' } })
    const src = endpoint + '/versions/4/cover?position=' + (i+1)
    expect((await (await page.request.get(src + '&original=true')).body()).equals(photos[i].buffer)).toBeTruthy()
    await writeFile(info.outputPath('brand-page-' + (i+1) + '.png'), await (await page.request.get(src)).body())
  }
  await click('AI 图文策划')
  await click('品牌设置')
  await click('陶土')
  await click('设为项目默认')
  await expect(button(page, '已设为项目默认')).toBeDisabled()
  page.once('dialog', d => d.accept())
  await click('关闭')
  await click('AI 图文策划')
  await click('品牌设置')
  await expect(button(page, '松林')).toHaveAttribute('aria-pressed','true')
  await click('关闭')
  await click('选择第 3 张')
  await click('校正文字')
  await field('第 3 张文字').fill('三块笔记法')
  await click('采用排版')
  await expect(dialog).toHaveCount(0)
  const corrected = await stored()
  expect(corrected.images[2].layout[0].design).toEqual(item.images[2].layout[0].design)
  expect(corrected.images[2].layout[0].text).toBe('三块笔记法')
  await click('提交审核')
  await click('批准')
  await dialog.getByRole('button', { name: '选择第 3 张' }).click()
  await expect(dialog.locator('.caption-text')).toContainText('课后问题')
  await expect(button(page, '确认批准')).toBeDisabled()
  await click('关闭')
  expect(blocked).toEqual([])
  expect(errors).toEqual([])
})

test('项目之间隔离品牌设置，新方案可切换版式与隐藏名称', async ({ page }, info) => {
  await startWithLightTheme(page)
  const a = await setup(page, '松页笔记 · 设置 ' + info.repeatEachIndex)
  const b = await setup(page, '晴格清单 · 设置 ' + info.repeatEachIndex)
  const click = (name: string) => button(page,name).click()
  await page.goto(await a.draft(title,'小红书'))
  await click('深色模式')
  await click('AI 图文策划')
  await click('品牌设置')
  await page.getByLabel('品牌名称').fill('')
  await click('海湾')
  await click('设为项目默认')
  await expect(button(page, '已设为项目默认')).toBeDisabled()
  await page.getByLabel('本页版式').selectOption('summary')
  await expect(page.getByLabel('实时版式预览')).toBeVisible()
  await click('保存方案')
  await expect(page.getByRole('dialog')).toContainText('方案已保存')
  await click('关闭')
  await page.goto(await a.draft('离线课堂','小红书'))
  await click('AI 图文策划')
  await click('品牌设置')
  await expect(page.getByLabel('品牌名称')).toHaveValue('')
  await expect(button(page,'海湾')).toHaveAttribute('aria-pressed','true')
  await click('关闭')
  await page.goto(await b.draft(title,'小红书'))
  await click('AI 图文策划')
  await click('品牌设置')
  await expect(page.getByLabel('品牌名称')).toHaveValue(/晴格清单/)
  await expect(button(page,'松林')).toHaveAttribute('aria-pressed','true')
})
