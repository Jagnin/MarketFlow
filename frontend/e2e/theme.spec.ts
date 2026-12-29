import { expect, test, type Page } from '@playwright/test'
import { button, setup, title } from './publishingFixture'

// Appearance changes may load local assets, but must never upload images or preferences.
async function openWorkspace(page: Page, baseURL?: string) {
  const unexpected: string[] = []
  page.on('pageerror', error => unexpected.push(error.message))
  await page.route('**/*', route => {
    const request = route.request()
    const url = new URL(request.url())
    if (url.protocol === 'blob:' || url.protocol === 'data:') return route.continue()
    if (url.origin === baseURL && ['GET', 'HEAD'].includes(request.method())) return route.continue()
    unexpected.push(request.method() + ' ' + url.origin + url.pathname)
    return route.abort()
  })
  await page.goto('/')
  await expect(page.locator('.board')).toBeVisible()
  return unexpected
}

test('系统浅色时首次仍为深色，手动选择在刷新和系统主题变化后保留', async ({ page, baseURL }) => {
  await page.emulateMedia({ colorScheme: 'light' })
  const unexpected = await openWorkspace(page, baseURL)
  const html = page.locator('html')
  await expect(html).toHaveAttribute('data-theme', 'dark')
  await expect(html).toHaveCSS('color-scheme', 'dark')
  await button(page, '浅色模式').click()
  await expect(html).toHaveAttribute('data-theme', 'light')
  await expect(html).toHaveCSS('color-scheme', 'light')
  expect(await page.evaluate(() => localStorage.getItem('mf.theme'))).toBe('light')
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.reload()
  await expect(html).toHaveAttribute('data-theme', 'light')
  await button(page, '深色模式').click()
  await expect(html).toHaveAttribute('data-theme', 'dark')
  expect(await page.evaluate(() => localStorage.getItem('mf.theme'))).toBe('dark')
  await page.reload()
  await expect(button(page, '浅色模式')).toBeVisible()
  expect(unexpected).toEqual([])
})

test('工作台卡片与导航适配桌面和窄屏，抽屉可用键盘关闭', async ({ page, baseURL }, info) => {
  const product = '松页笔记 · 主题演练 ' + info.repeatEachIndex
  const { draft } = await setup(page, product)
  await draft(title, '小红书')
  const unexpected = await openWorkspace(page, baseURL)
  const sidebar = page.locator('.sidebar')
  const menu = button(page, '展开导航')
  await sidebar.getByRole('button', { name: product }).click()
  await expect(page.locator('.topbar')).toContainText(product)
  await expect(page.locator('.board .lane')).toHaveCount(3)
  await expect(page.locator('.ticket')).toContainText(title)
  for (const width of [1440, 1024, 961, 960, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 840 })
    await expect(sidebar).toBeVisible({ visible: width > 960 })
    await expect(menu).toBeVisible({ visible: width <= 960 })
    await expect(page.locator('.topbar')).toBeVisible()
    await expect(page.locator('.metrics')).toBeVisible()
    await expect(page.locator('.ticket')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth), String(width)).toBeLessThanOrEqual(width)
  }
  await menu.click()
  await expect(button(page, '工作台')).toHaveAttribute('aria-current', 'page')
  await button(page, '收起导航').press('Escape')
  await expect(sidebar).toBeHidden()
  await menu.click()
  await button(page, '审核中心').click()
  await expect(sidebar).toBeHidden()
  await expect(page.locator('.review-list')).toBeVisible()
  expect(unexpected).toEqual([])
})

test('窄屏预览四种背景，取消和 Esc 回滚到上次保存的背景', async ({ page, baseURL }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  const unexpected = await openWorkspace(page, baseURL)
  const workspace = page.locator('.workspace')
  const open = button(page, '更换背景')
  const dialog = page.getByRole('dialog', { name: '更换背景' })
  await expect(workspace).toHaveAttribute('data-background', 'ocean')
  await open.click()
  await expect(dialog).toBeVisible()
  expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
  for (const [name, key] of [['极光', 'aurora'], ['深海蓝', 'ocean'], ['石墨', 'graphite'], ['星云', 'nebula']]) {
    await button(page, name).click()
    await expect(workspace).toHaveAttribute('data-background', key)
  }
  await button(page, '取消').click()
  await expect(dialog).toBeHidden()
  await expect(workspace).toHaveAttribute('data-background', 'ocean')
  await open.click()
  await button(page, '极光').click()
  const strength = dialog.getByRole('slider', { name: /背景浓度/ })
  await strength.press('ArrowLeft')
  const savedStrength = await strength.inputValue()
  await expect(page.locator('.wallpaper')).toHaveCSS('opacity', String(Number(savedStrength) / 100))
  await button(page, '保存背景').click()
  await expect(dialog).toBeHidden()
  await page.reload()
  await expect(workspace).toHaveAttribute('data-background', 'aurora')
  await open.click()
  await expect(strength).toHaveValue(savedStrength)
  await button(page, '恢复默认').click()
  await expect(workspace).toHaveAttribute('data-background', 'ocean')
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(workspace).toHaveAttribute('data-background', 'aurora')
  expect(unexpected).toEqual([])
})

test('本机背景拒绝损坏文件，支持 PNG、JPEG、WebP，保存后可恢复默认', async ({ page, baseURL }) => {
  const unexpected = await openWorkspace(page, baseURL)
  const workspace = page.locator('.workspace')
  const open = button(page, '更换背景')
  const dialog = page.getByRole('dialog', { name: '更换背景' })
  const file = dialog.getByLabel('选择本机图片')
  await open.click()
  await file.setInputFiles({ name: 'unsupported.svg', mimeType: 'image/svg+xml', buffer: Buffer.from('<svg/>') })
  await expect(dialog.getByRole('alert')).toContainText('WebP')
  await file.evaluate(input => {
    const files = new DataTransfer()
    files.items.add(new File([new Uint8Array(10 * 1024 * 1024 + 1)], 'large.png', { type: 'image/png' }))
    ;(input as HTMLInputElement).files = files.files
    input.dispatchEvent(new Event('change', { bubbles: true }))
  })
  await expect(dialog.getByRole('alert')).toContainText('10 MiB')
  await file.setInputFiles({ name: 'broken.png', mimeType: 'image/png', buffer: Buffer.from('invalid') })
  await expect(dialog.getByRole('alert')).toContainText('无法读取')
  await expect(workspace).toHaveAttribute('data-background', 'ocean')
  for (const format of ['png', 'jpeg', 'webp']) {
    const mimeType = 'image/' + format
    const data = await page.evaluate(type => {
      const canvas = document.createElement('canvas')
      canvas.width = 960
      canvas.height = 540
      const ctx = canvas.getContext('2d')!
      ctx.fillStyle = '#295198'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      return canvas.toDataURL(type).split(',')[1]
    }, mimeType)
    const name = format === 'jpeg' ? 'demo.jpg' : 'demo.' + format
    await file.setInputFiles({ name, mimeType, buffer: Buffer.from(data, 'base64') })
    await expect(workspace).toHaveAttribute('data-background', 'custom')
    await expect(dialog.getByRole('alert')).toBeHidden()
    if (format !== 'webp') {
      await button(page, '取消').click()
      await expect(workspace).toHaveAttribute('data-background', 'ocean')
      await open.click()
    }
  }
  await button(page, '保存背景').click()
  await expect(dialog).toBeHidden()
  await page.reload()
  await expect(workspace).toHaveAttribute('data-background', 'custom')
  const photo = page.locator('.wallpaper img')
  await expect(photo).toHaveAttribute('src', /^blob:/)
  await expect(photo).toHaveJSProperty('naturalWidth', 960)
  await open.click()
  await button(page, '石墨').click()
  await button(page, '保存背景').click()
  await expect(dialog).toBeHidden()
  await page.reload()
  await expect(workspace).toHaveAttribute('data-background', 'graphite')
  await open.click()
  await button(page, '本机图片').click()
  await expect(photo).toHaveJSProperty('naturalWidth', 960)
  await button(page, '移除图片').click()
  await expect(photo).toHaveCount(0)
  await button(page, '取消').click()
  await open.click()
  await expect(button(page, '本机图片')).toBeVisible()
  await button(page, '恢复默认').click()
  await button(page, '保存背景').click()
  await expect(dialog).toBeHidden()
  await page.reload()
  await open.click()
  await expect(workspace).toHaveAttribute('data-background', 'ocean')
  await expect(photo).toHaveCount(0)
  await expect(button(page, '移除图片')).toHaveCount(0)
  expect(unexpected).toEqual([])
})

test('保存失败时保留预览并可取消，原有背景未被覆盖', async ({ page, baseURL }) => {
  const unexpected = await openWorkspace(page, baseURL)
  const workspace = page.locator('.workspace')
  const dialog = page.getByRole('dialog', { name: '更换背景' })
  await button(page, '更换背景').click()
  await button(page, '极光').click()
  await button(page, '保存背景').click()
  await expect(dialog).toBeHidden()
  await page.evaluate(() => {
    IDBObjectStore.prototype.put = () => { throw new DOMException('Storage full', 'QuotaExceededError') }
  })
  await button(page, '更换背景').click()
  await button(page, '星云').click()
  await button(page, '保存背景').click()
  await expect(dialog.getByRole('alert')).toContainText('未保存')
  await expect(workspace).toHaveAttribute('data-background', 'nebula')
  await button(page, '取消').click()
  await expect(workspace).toHaveAttribute('data-background', 'aurora')
  await page.reload()
  await expect(workspace).toHaveAttribute('data-background', 'aurora')
  expect(unexpected).toEqual([])
})
