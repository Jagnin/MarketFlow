import { expect, test, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'
import { readFile } from 'node:fs/promises'

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

test('配图先预览再采用，批准才解锁下载，移除后要重审', async ({ page, baseURL }, info) => {
  await startWithLightTheme(page)
  const external: string[] = []
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.message))
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL) return route.continue()
    external.push(url.origin)
    return route.abort()
  })
  await page.goto('/#write')
  await page.getByLabel('写作主题').fill('从纸笔到电子笔记')
  await page.getByLabel('目标平台').selectOption('小红书')
  await page.locator('.excerpt').first().click()
  await button(page, '生成模板草稿').click()
  await button(page, '打开当前稿件').click()
  await button(page, '添加配图').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('本机绘图已关闭')
  await button(page, '导入图片').click()
  const pick = page.locator('input[type=file]')
  await pick.setInputFiles({ name: 'invalid.png', mimeType: 'image/png', buffer: Buffer.from('oops') })
  await expect(dialog.getByRole('alert')).toContainText('无法读取图片')
  await expect(button(page, '采用配图')).toBeDisabled()
  await button(page, '取消').click()
  // The local AI response is mocked with pixels from this isolated browser test.
  const png = await page.locator('.brand img').screenshot()
  let generated = 0
  let finish = () => {}
  const waiting = new Promise<void>(resolve => { finish = resolve })
  await page.route('**/cover/status', route => route.fulfill({ json: { installed: true, enabled: true } }))
  await page.route('**/cover/generate', async route => {
    const payload = route.request().postDataJSON()
    expect(payload.prompt).not.toContain('从纸笔到电子笔记')
    expect(payload.prompt).toContain('干净留白')
    expect(payload.shape).toBe('portrait')
    expect(payload.revision).toBe(1)
    generated++
    await waiting
    return route.fulfill({ contentType: 'image/png', body: png })
  })
  await button(page, '添加配图').click()
  await expect(dialog.getByLabel('画面描述')).toHaveValue(/纸.*笔.*笔记/)
  await page.screenshot({ path: info.outputPath('art.png'), fullPage: true })
  await button(page, '生成预览').click()
  await button(page, '后台继续').click()
  await button(page, '工作台').click()
  await expect(page.locator('.topbar')).toContainText('绘图中')
  finish()
  await page.getByRole('button', { name: /配图已生成/ }).click()
  await button(page, '查看生成结果').click()
  await expect(dialog.getByLabel('封面文字')).toHaveValue(/从纸笔到电子笔记/)
  await button(page, '返回底图').click()
  await expect(dialog.getByAltText('待采用的配图预览')).toBeVisible()
  expect(generated).toBe(1)
  await button(page, '采用配图').click()
  const current = page.getByAltText('当前稿件配图')
  await expect(current).toBeVisible()
  await expect(button(page, '导出配图')).toHaveCount(0)
  await button(page, '提交审核').click()
  await button(page, '批准').click()
  await expect(dialog.getByAltText('待批准的配图')).toBeVisible()
  await button(page, '确认批准').click()
  const download = page.waitForEvent('download')
  await button(page, '导出配图').click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/-v2\.png$/)
  expect(await readFile(await file.path())).toEqual(png)
  await page.reload()
  await button(page, '更换配图').click()
  await button(page, '导入图片').click()
  const other = await dialog.locator('.segmented').screenshot()
  await pick.setInputFiles({ name: 'example.png', mimeType: 'image/png', buffer: other })
  await button(page, '采用配图').click()
  await expect(page.locator('.badge')).toHaveText('草稿')
  await expect(button(page, '导出配图')).toHaveCount(0)
  await button(page, '移除').click()
  await button(page, '确认移除').click()
  await expect(current).toHaveCount(0)
  await page.getByLabel('稿件历史版本').selectOption('1')
  await expect(page.getByAltText('历史版本配图')).toBeVisible()
  await button(page, '深色模式').click()
  await button(page, '添加配图').click()
  await expect(dialog.getByLabel('画面比例')).toBeVisible()
  for (const width of [1024, 736, 390, 320]) {
    await page.setViewportSize({ width, height: 750 })
    expect(await dialog.evaluate(d => d.scrollWidth - d.clientWidth), String(width)).toBeLessThanOrEqual(0)
  }
  expect(errors).toEqual([])
  expect(external).toEqual([])
})
