import { expect, test, type Page } from '@playwright/test'
import { startWithLightTheme } from './themeFixture'
import { readFile } from 'node:fs/promises'

function button(page: Page, name: string) {
  return page.getByRole('button', { name, exact: true })
}

async function compose(page: Page, topic: string) {
  await page.goto('/')
  await button(page, '新建文稿').click()
  await page.getByLabel('写作主题').fill(topic)
  await button(page, '小红书短帖 + 公众号短文').click()
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  await expect(page.locator('.source-change')).toContainText('暂不支持跨设备同步')
  await button(page, '生成 2 份模板草稿').click()
  await expect(page.locator('.draft-reader')).toContainText(topic)
  await button(page, '打开当前稿件').click()
  await expect(page.locator('.manuscript')).toContainText('小红书')
}

test('同一主题分别审批，退回重写、旧版本和成稿导出', async ({ page, baseURL }, info) => {
  const errors: string[] = []
  const external: string[] = []
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin === baseURL) return route.continue()
    external.push(url.origin)
    return route.abort()
  })
  page.on('pageerror', e => errors.push(e.message))
  const topic = '课堂断网，笔记怎么记？'
  await compose(page, topic)
  await expect(page.locator('.evidence')).toContainText('暂不支持跨设备同步')
  await expect(button(page, '批准')).toHaveCount(0)
  await expect(button(page, '复制')).toHaveCount(0)
  await button(page, '提交审核').click()
  await button(page, '退回').click()
  await expect(button(page, '确认退回')).toBeDisabled()
  await page.getByLabel('退回原因').fill('说明设备限制')
  await button(page, '确认退回').click()
  await expect(page.locator('.manuscript .return-note')).toContainText('说明设备限制')
  await button(page, '编辑').click()
  await page.getByRole('textbox', { name: '正文', exact: true }).fill('离线可记笔记，暂不支持跨设备同步。')
  await button(page, '更换依据').click()
  await page.locator('.excerpt').filter({ hasText: '断网时可以新建' }).click()
  await page.locator('.excerpt').filter({ hasText: '暂不支持跨设备同步' }).click()
  await button(page, '保存新版本').click()
  await expect(page.locator('.quote')).toHaveCount(2)
  await button(page, '提交审核').click()
  await expect(page.locator('.badge')).toHaveText('待审核')
  await page.screenshot({ path: info.outputPath('review.png'), fullPage: true })
  await button(page, '批准').click()
  await button(page, '取消').click()
  await expect(button(page, '复制')).toHaveCount(0)
  await button(page, '批准').click()
  await button(page, '确认批准').click()
  const download = page.waitForEvent('download')
  await button(page, '导出 TXT').click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/-v2\.txt$/)
  expect(await readFile(await file.path(), 'utf8')).toBe('离线可记笔记，暂不支持跨设备同步。')
  await page.reload()
  await expect(page.locator('.badge')).toHaveText('已批准')
  await page.getByLabel('稿件历史版本').selectOption('1')
  await expect(page.locator('.timeline-log')).toContainText('说明设备限制')
  await page.locator('.siblings button').filter({ hasText: '微信公众号' }).click()
  await expect(page.locator('.badge')).toHaveText('草稿')
  await button(page, '提交审核').click()
  await expect(page.locator('.badge')).toHaveText('待审核')
  await button(page, '工作台').click()
  await expect(page.locator('.lane.pending .ticket').filter({ hasText: topic })).toContainText('微信公众号')
  await expect(page.locator('.lane.approved .ticket').filter({ hasText: topic })).toContainText('小红书')
  await page.getByLabel('筛选平台').selectOption('微信公众号')
  await expect(page.locator('.lane.approved .ticket')).toHaveCount(0)
  await page.getByLabel('搜索稿件').fill('不存在的选题')
  await expect(page.locator('.ticket')).toHaveCount(0)
  await button(page, '审核中心').click()
  await page.locator('.queue-entry').filter({ hasText: topic }).filter({ hasText: '小红书' }).click()
  await button(page, '编辑').click()
  await page.getByLabel('目标读者').fill('大一学生')
  await button(page, '保存新版本').click()
  await expect(page.locator('.badge')).toHaveText('草稿')
  await expect(button(page, '导出 TXT')).toHaveCount(0)
  expect(errors).toEqual([])
  expect(external).toEqual([])
})

test('工作台、队列和审稿适配窄屏，跨项目隔离', async ({ page }, info) => {
  await startWithLightTheme(page)
  const topic = '周末回顾怎么整理？'
  await compose(page, topic)
  await button(page, '工作台').click()
  await button(page, '晴格清单').click()
  await expect(page.locator('.board')).not.toContainText(topic)
  await button(page, '松页笔记').click()
  await expect(page.locator('.ticket').filter({ hasText: topic })).toHaveCount(2)
  await page.setViewportSize({ width: 1366, height: 850 })
  await page.screenshot({ path: info.outputPath('board.png'), fullPage: true })
  await button(page, '深色模式').click()
  const id = (await page.locator('.ticket').filter({ hasText: topic }).first().locator('.ticket-bottom').innerText()).match(/#(\d+)/)![1]
  for (const [hash, area] of [['', '.board'], ['#review', '.review-list'], ['#review/' + id, '.evidence']]) {
    await page.goto('/' + hash)
    await expect(page.locator(area)).toBeVisible()
    for (const width of [1366, 1024, 961, 800, 736, 540, 390, 320]) {
      await page.setViewportSize({ width, height: 800 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth), area + ' at ' + width).toBeLessThanOrEqual(width)
    }
  }
  await page.screenshot({ path: info.outputPath('narrow.png'), fullPage: true })
})

test('审核链接定位项目和稿件，未知项目不会回退到其他资料库', async ({ page }) => {
  const topic = '课间记笔记'
  await compose(page, topic)
  const link = page.url()
  expect(link).toMatch(/#review\/1\/\d+$/)
  await button(page, '工作台').click()
  await button(page, '晴格清单').click()
  await expect(page.locator('.board')).not.toContainText(topic)
  await page.goto(link)
  await expect(page.locator('.manuscript')).toContainText(topic)
  await expect(page.locator('.topbar')).toContainText('松页笔记')
  await page.goto(link.replace('#review/1/', '#review/99999/'))
  await expect(page.getByText('找不到稿件所属的项目')).toBeVisible()
  await expect(page.locator('.manuscript')).toHaveCount(0)
})

test('多目标清单可取消，模拟付费只发送一次确认并展示部分成功', async ({ page }) => {
  let confirmations = 0
  const ticket = 'fake'.repeat(10)
  const draft = {
    id: 24, topic: '周末整理', audience: '大学生', channel: '小红书', kind: '短帖',
    created_at: '2026-12-26T09:00:00+08:00', model: 'deepseek-flash',
    body: '第一份已生成，周末整理课堂笔记。', number: 2, latest: 2,
    filename: 'guide-update.md', source: '虚构示例', excerpts: [],
    cost_micro: 740, input_tokens: 170, output_tokens: 50,
  }
  const budget = { daily_limit: 1000000, monthly_limit: 20000000, today: 0, month: 0, held: 0 }
  await page.route('**/api/products/1/drafts**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/drafts')) {
      return route.fulfill({ json: { enabled: true, budget, drafts: confirmations ? [draft] : [] } })
    }
    if (path.endsWith('/batch/preview')) {
      const targets = route.request().postDataJSON().targets
      expect(targets).toHaveLength(2)
      const prompts = targets.map((target: object) => [
        { role: 'system', content: '写作要求' }, { role: 'user', content: JSON.stringify(target) },
      ])
      return route.fulfill({ json: {
        ticket, budget, estimate_micro: 24000, model: 'deepseek-flash',
        max_tokens: 1200, messages: prompts[0], additional: prompts.slice(1),
      } })
    }
    if (path.endsWith('/batch/confirm')) {
      expect(route.request().postDataJSON()).toEqual({ ticket, confirm_charge: true })
      confirmations++
      return route.fulfill({ json: { drafts: [draft], skipped: 0, error: '微信公众号生成失败' } })
    }
    expect(path).toMatch(/\/drafts\/24$/)
    return route.fulfill({ json: draft })
  })
  await page.goto('/#write')
  await page.getByLabel('写作主题').fill('周末整理')
  await button(page, '小红书短帖 + 公众号短文').click()
  await page.locator('.excerpt').first().click()
  await button(page, '预览内容与费用').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('小红书')
  await expect(dialog).toContainText('微信公众号')
  await expect(dialog).toContainText('¥0.024')
  await expect(button(page, '确认付费生成 2 份')).toBeDisabled()
  await button(page, '取消').click()
  expect(confirmations).toBe(0)
  await button(page, '预览内容与费用').click()
  await dialog.getByRole('checkbox').check()
  await button(page, '确认付费生成 2 份').click()
  await expect(page.getByRole('alert')).toContainText('已保存 1 份，跳过 0 份。微信公众号生成失败')
  await expect(page.locator('.draft-body')).toHaveText(draft.body)
  expect(confirmations).toBe(1)
})
