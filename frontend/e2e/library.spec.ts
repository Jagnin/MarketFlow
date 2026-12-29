import { expect, test, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

async function selectFile(page: Page, name: string, data: string | Buffer) {
  await page.locator('input[type=file]').setInputFiles({
    name, mimeType: 'text/markdown', buffer: Buffer.from(data),
  })
}

test('同名文件按项目隔离，历史版本和搜索可用', async ({ page }) => {
  await page.goto('/#library')
  const article = page.getByRole('article')
  await expect(article).toContainText('Markdown 或纯文本')
  await page.getByLabel('资料版本').selectOption('1')
  await expect(article).not.toContainText('纯文本')
  await expect(article).toContainText('松页笔记使用说明')
  await button(page, '原文').click()
  await expect(page.locator('pre.raw')).toContainText('## 离线记录')
  await button(page, '查看最新 v2').click()
  await expect(article).toContainText('纯文本')
  await page.getByRole('searchbox').fill('常见问题')
  await expect(article).toContainText('断网时还能写笔记吗')
  await page.getByRole('searchbox').fill('不存在')
  await expect(article).toHaveCount(0)
  await button(page, '清空搜索').click()
  await button(page, '版本记录').click()
  await page.locator('.history-row').filter({ hasText: 'guide.md' }).click()
  await expect(page.getByLabel('资料版本')).toHaveValue('1')
  await button(page, '晴格清单').click()
  await expect(article).toContainText('每周回顾')
  await expect(article).not.toContainText('松页笔记')
  await page.reload()
  await expect(article).toContainText('晴格清单使用说明')
})

test('创建、上传、重复阻止、添加版本和回读，不触发远程加载', async ({ page, baseURL }) => {
  const external: string[] = []
  const errors: string[] = []
  page.on('pageerror', err => errors.push(err.message))
  await page.route('**/*', route => {
    const url = route.request().url()
    if (new URL(url).origin === baseURL) return route.continue()
    external.push(url)
    return route.abort()
  })
  await page.goto('/#library')
  await button(page, '新建项目').click()
  await page.getByLabel('项目名称').fill('白鹭手册')
  await button(page, '创建项目').click()
  await expect(page.getByText('还没有资料')).toBeVisible()
  const content = '# 白鹭\n\n![图](https://example.invalid/image.png)\n<img src="https://example.invalid/test"><script>throw Error()</script>'
  await button(page, '导入资料').click()
  await selectFile(page, 'guide.md', content)
  await page.getByLabel(/来源说明/).fill('虚构资料 v1')
  await button(page, '确认导入').click()
  const article = page.getByRole('article')
  await expect(article).toContainText('<script>')
  await expect(article.locator('img,script,a,iframe')).toHaveCount(0)
  await expect(page.getByText('虚构资料 v1')).toBeVisible()
  await button(page, '导入资料').click()
  await selectFile(page, 'copy.md', content)
  await button(page, '确认导入').click()
  await expect(page.getByRole('alert')).toContainText('内容已存在')
  await selectFile(page, 'guide.md', '# 修订版')
  await button(page, '确认导入').click()
  await expect(page.getByRole('alert')).toContainText('同名文件')
  await button(page, '取消').click()
  await button(page, '添加版本').click()
  await selectFile(page, '更新.md', '# 新版白鹭\n\n## 示例小节\n示例正文')
  await button(page, '保存新版本').click()
  await expect(article).toContainText('示例正文')
  await expect(page.getByText('更新.md', { exact: true })).toBeVisible()
  await page.reload()
  await page.getByLabel('资料版本').selectOption('1')
  await expect(article).toContainText('example.invalid')
  expect(external).toEqual([])
  expect(errors).toEqual([])
})

test('无效上传给出清晰错误，取消后不留下资料', async ({ page }) => {
  await page.goto('/#library')
  await expect(page.locator('.file-row')).toHaveCount(3)
  await button(page, '导入资料').click()
  await selectFile(page, 'empty.md', '')
  await expect(page.getByRole('alert')).toContainText('文件为空')
  await selectFile(page, 'bad.md', Buffer.from([255, 254, 252]))
  await button(page, '确认导入').click()
  await expect(page.getByRole('alert')).toContainText('UTF-8')
  await selectFile(page, 'oversize.md', Buffer.alloc(1024 * 1024 + 1))
  await expect(page.getByRole('alert')).toContainText('1 MiB')
  await expect(button(page, '确认导入')).toBeDisabled()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.reload()
  await expect(page.locator('.file-row')).toHaveCount(3)
})

test('明暗模式和窄屏导航', async ({ page }) => {
  await startWithLightTheme(page)
  await page.goto('/#library')
  await button(page, '深色模式').click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  for (const width of [1440, 1024, 960, 768, 540, 390, 320]) {
    await page.setViewportSize({width, height: 820})
    await expect(page.getByRole('article')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  await button(page, '展开导航').click()
  await button(page, '晴格清单').click()
  await expect(page.getByRole('article')).toContainText('晴格清单')
})
