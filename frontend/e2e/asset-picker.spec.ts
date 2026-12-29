import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'

const picker = (page: Page) => page.getByRole('dialog', { name: '从素材库选择' })

async function choose(page: Page, name: string) {
  await button(page, '从素材库选择').click()
  await button(page, '查看素材 ' + name).click()
  await expect(picker(page).getByAltText('待采用的素材预览')).toBeVisible()
  await expect(button(page, '确认采用')).toBeEnabled()
}

async function imageBytes(page: Page, selector = '.cover-zoom img') {
  const url = await page.locator(selector).getAttribute('src')
  const response = await page.request.get(url!)
  expect(response.ok()).toBeTruthy()
  return response.body()
}

test('在另一篇已批准稿件中复用配图，取消不改稿，确认后需重审且不重复上传', async ({ page }, info) => {
  const { draft, root } = await setup(page, '松页笔记 · 复用 ' + info.repeatEachIndex)
  const source = await draft('原配图演练', 'B站')
  const target = await draft('另一篇笔记', '小红书', true)
  const other = await setup(page, '新产品 · 独立图库 ' + info.repeatEachIndex)
  const isolated = await other.draft('跨产品检查', '小红书')
  const click = (name: string) => button(page, name).click()
  const current = page.getByAltText('当前稿件配图')
  const status = page.locator('.review-path .badge')

  await page.goto(source)
  const original = await page.locator('.brand img').screenshot()
  await click('添加配图')
  await click('导入图片')
  await page.getByRole('dialog').locator('input[type=file]').setInputFiles({
    name: 'demo.png', mimeType: 'image/png', buffer: original,
  })
  await click('采用配图')
  await expect(current).toBeVisible()
  const library = root + '/assets/images'
  const { items } = await (await page.request.get(library)).json()
  expect(items).toHaveLength(1)
  const [asset] = items

  await page.goto(target)
  await expect(status).toHaveText('已批准')
  const writes: string[] = []
  page.on('request', request => {
    if (request.method() === 'POST') writes.push(new URL(request.url()).pathname)
  })
  await choose(page, asset.name)
  await expect(picker(page)).toContainText('需要重新审核')
  await click('取消')
  await expect(status).toHaveText('已批准')
  await expect(current).toHaveCount(0)
  expect(writes).toEqual([])

  await choose(page, asset.name)
  const reuse = library + '/' + asset.id + '/reuse'
  const sending = page.waitForRequest(req => new URL(req.url()).pathname === reuse)
  await click('确认采用')
  const request = await sending
  expect(request.headers()['content-type']).toContain('application/json')
  expect(request.postDataJSON()).toEqual({
    run_id: Number(target.split('/').at(-1)), version: asset.version, revision: 2,
    position: 1, event_id: expect.any(Number),
  })
  await expect(status).toHaveText('草稿')
  await expect(button(page, '前往发布中心')).toHaveCount(0)
  await expect(button(page, '导出配图')).toHaveCount(0)
  await expect(current).toBeVisible()
  expect(await imageBytes(page)).toEqual(original)
  expect(writes).toEqual([reuse])
  await page.reload()
  await expect(status).toHaveText('草稿')
  await expect(page.locator('.review-path').first()).toContainText('v3')
  expect((await (await page.request.get(library)).json()).total).toBe(1)

  await page.goto(isolated)
  await expect(page.getByRole('heading', { name: '跨产品检查' }).first()).toBeVisible()
  const list = page.waitForResponse(r => new URL(r.url()).pathname === other.root + '/assets/images')
  await click('从素材库选择')
  expect((await (await list).json()).items).toEqual([])
  await expect(picker(page)).toContainText('素材库还没有图片')
  await expect(picker(page).locator('.asset-tile')).toHaveCount(0)
  await expect(button(page, '确认采用')).toHaveCount(0)
  await click('取消')
})

test('窄屏选择器可追加和替换选定图片，素材版本变化后禁止旧确认', async ({ page }, info) => {
  const { draft, root } = await setup(page, '松页笔记 · 配图位置 ' + info.repeatEachIndex)
  const target = await draft('按页选择图片', '小红书')
  const click = (name: string) => button(page, name).click()
  const assets = []
  const library = root + '/assets/images'
  for (const [name, color] of [['封面图', 'navy'], ['步骤图', 'green'], ['总结图', 'orange']]) {
    await page.setContent('<div style="width:120px;height:160px;background:' + color + '"></div>')
    const buffer = await page.locator('div').screenshot()
    const response = await page.request.post(library, { headers, multipart: {
      name, file: { name: 'sample.png', mimeType: 'image/png', buffer },
    } })
    expect(response.ok()).toBeTruthy()
    assets.push({ ...await response.json(), buffer })
  }

  await page.setViewportSize({ width: 320, height: 770 })
  await page.goto(target)
  await choose(page, '封面图')
  await click('确认采用')
  await expect(picker(page)).toBeHidden()
  await click('从素材库选择')
  await expect(picker(page).locator('.asset-tile')).toHaveCount(3)
  expect(await picker(page).evaluate(d => d.scrollWidth - d.clientWidth)).toBe(0)
  await click('查看素材 步骤图')
  await click('追加为第 2 张')
  expect(await picker(page).evaluate(d => d.scrollWidth - d.clientWidth)).toBe(0)
  await click('确认采用')
  await expect(button(page, '选择第 2 张')).toHaveAttribute('aria-pressed', 'true')
  expect(await imageBytes(page)).toEqual(assets[1].buffer)

  await choose(page, '总结图')
  await expect(button(page, '替换第 2 张')).toHaveAttribute('aria-pressed', 'true')
  const item = assets[2]
  const changed = await page.request.post(library + '/' + item.id + '/edit', {
    headers, data: { version: item.version, name: '新名称', category: '' },
  })
  expect(changed.ok()).toBeTruthy()
  await click('确认采用')
  await expect(picker(page).getByRole('alert')).toContainText('已变化')
  await click('返回素材列表')
  expect(await imageBytes(page)).toEqual(assets[1].buffer)

  await click('查看素材 新名称')
  await click('确认采用')
  await expect(picker(page)).toBeHidden()
  await expect(button(page, '选择第 2 张')).toHaveAttribute('aria-pressed', 'true')
  expect(await imageBytes(page)).toEqual(assets[2].buffer)
  await click('选择第 1 张')
  expect(await imageBytes(page)).toEqual(assets[0].buffer)
})
