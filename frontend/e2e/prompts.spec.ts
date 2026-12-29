import { expect, test, type Page } from '@playwright/test'
import { button, headers, setup } from './publishingFixture'
import { startWithLightTheme } from './themeFixture'

async function enter(page: Page, product: string) {
  const { root, draft } = await setup(page, product)
  await page.goto(await draft('提示词体验', '小红书'))
  await button(page, '提示词管理').click()
  await expect(page.getByLabel('补充提示词')).toBeVisible()
  return root + '/prompts'
}

async function save(page: Page, name: string, content: string, number: number) {
  await page.getByLabel('版本名称').fill(name)
  await page.getByLabel('补充提示词').fill(content)
  await button(page, '保存并启用').click()
  await expect(page.getByText('已保存并启用 v' + number)).toBeVisible()
}

test('编辑不同用途的提示词，离线预览、跨版对比、切换和恢复内置规则', async ({ page }) => {
  const path = await enter(page, '编辑提示词的产品')
  const modelCalls: string[] = []
  page.on('request', req => {
    if (/\/(drafts|plan)\/(batch\/)?(confirm|preview|template)$/.test(req.url())) modelCalls.push(req.url())
  })
  await button(page, '填入示例').click()
  await button(page, '离线预览').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('pre')).toContainText('读者日常')
  await dialog.getByLabel('示例平台').selectOption('X')
  await expect(dialog.locator('pre')).toContainText('"目标平台": "X"')
  await button(page, '关闭').click()
  expect((await (await page.request.get(path)).json())[0].active).toBe(0)
  await save(page, '轻松', '用口语开篇。', 1)
  await save(page, '简洁', '先说结论。', 2)
  await page.reload()
  await button(page, '查看 v1 轻松').click()
  await expect(dialog).toContainText('先说结论。')
  await expect(dialog).toContainText('用口语开篇。')
  await button(page, '启用 v1').click()
  await expect(page.getByLabel('补充提示词')).toHaveValue('用口语开篇。')
  await button(page, '平台偏好').click()
  await save(page, '轻量排版', '每段只讲一个要点。', 1)
  await button(page, '离线预览').click()
  await expect(dialog.locator('pre')).toContainText('用口语开篇。')
  await expect(dialog.locator('pre')).toContainText('每段只讲一个要点。')
  await button(page, '关闭').click()
  await page.getByLabel('适用平台').selectOption('抖音')
  await expect(page.getByLabel('补充提示词')).toHaveValue('')
  await button(page, '图文策划').click()
  await save(page, '画面构图', '平视特写。', 1)
  await button(page, '离线预览').click()
  await expect(dialog.locator('pre')).toContainText('平视特写。')
  await expect(dialog.locator('pre')).not.toContainText('用口语开篇。')
  await button(page, '关闭').click()
  await button(page, '写作风格').click()
  await button(page, '查看内置规则').click()
  await button(page, '恢复内置规则').click()
  await expect(page.getByLabel('补充提示词')).toHaveValue('')
  await expect(button(page, '查看 v2 简洁')).toBeVisible()
  await button(page, '松页笔记').click()
  await expect(button(page, '查看 v2 简洁')).toHaveCount(0)
  await expect(page.getByLabel('补充提示词')).toHaveValue('')
  expect(modelCalls).toEqual([])
})

test('提示词并发冲突保留输入，保护未保存的编辑并适配窄屏', async ({ page }) => {
  await startWithLightTheme(page)
  const path = await enter(page, '并发修改提示词')
  await page.setViewportSize({ width: 320, height: 720 })
  await page.getByLabel('版本名称').fill('本页编辑')
  await page.getByLabel('补充提示词').fill('用问题开场。')
  page.once('dialog', d => d.dismiss())
  await button(page, '平台偏好').click()
  await expect(page.getByLabel('补充提示词')).toHaveValue('用问题开场。')
  const res = await page.request.post(path, { headers, data: {
    scope: 'writing', channel: null, revision: 0, name: '另一窗口', content: '使用短句。',
  } })
  expect(res.status()).toBe(201)
  await button(page, '保存并启用').click()
  await expect(page.getByRole('alert')).toContainText('提示词已变化')
  await button(page, '读取最新版本').click()
  await expect(page.getByLabel('补充提示词')).toHaveValue('用问题开场。')
  await expect(button(page, '查看 v1 另一窗口')).toBeVisible()
  await button(page, '保存并启用').click()
  await expect(page.getByText('已保存并启用 v2')).toBeVisible()
  await button(page, '查看 v1 另一窗口').click()
  await expect(page.getByRole('dialog')).toContainText('使用短句。')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await button(page, '返回').click()
  await button(page, '离线预览').click()
  await expect(page.getByRole('dialog').locator('pre')).toContainText('用问题开场。')
  expect(await page.getByRole('dialog').evaluate(n => n.scrollWidth - n.clientWidth)).toBeLessThanOrEqual(1)
})
