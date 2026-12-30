import { expect, test, type Page } from '@playwright/test'
import type { Backup, BackupStatus } from '../src/features/settings/api'

const root = '/api/settings/backups'
const headers = { 'X-MarketFlow': '1' }
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const open = async (page: Page) => {
  await page.goto('/#settings')
  await button(page, '数据备份').click()
  await expect(button(page, '刷新列表')).toBeEnabled()
}
const status = async (page: Page): Promise<BackupStatus> => (await page.request.get(root + '/status')).json()

test('备份计划经确认后保存，刷新保留，关闭计划后保留历史', async ({ page }) => {
  const { enabled, hour, keep } = (await status(page)).schedule
  await open(page)
  const edit = button(page, '设置计划')
  const toggle = page.getByRole('switch', { name: '每日自动备份' })
  const time = page.getByLabel('时间（北京时间）')
  const limit = page.getByLabel('保留自动备份')
  await edit.click()
  await expect(toggle).not.toBeChecked()
  await toggle.click()
  await time.selectOption('9')
  await limit.selectOption('14')
  await page.keyboard.press('Escape')
  expect((await status(page)).schedule.enabled).toBe(false)
  try {
    await edit.click()
    await toggle.click()
    await time.selectOption('9')
    await limit.selectOption('14')
    const request = page.waitForRequest('**' + root + '/schedule')
    await button(page, '保存计划').click()
    expect((await request).postDataJSON()).toEqual({ confirmed: true, enabled: true, hour: 9, keep: 14 })
    await expect(page.getByText('自动备份计划已保存。')).toBeVisible()
    await page.reload()
    await button(page, '数据备份').click()
    await expect(page.getByText(/每天 09:00 · 保留最近 14 份/)).toBeVisible()
    await edit.click()
    await expect(toggle).toBeChecked()
    await toggle.click()
    await button(page, '保存计划').click()
    await expect(page.getByText(/已关闭自动备份/)).toBeVisible()
    expect((await status(page)).schedule.enabled).toBe(false)
  } finally {
    await page.request.post(root + '/schedule', { headers, data: { enabled, hour, keep, confirmed: true } })
  }
})

test('整库恢复需要明确确认，刷新不执行恢复，可撤销', async ({ page }, info) => {
  const response = await page.request.post(root, { headers, data: { confirmed: true } })
  expect(response.status()).toBe(201)
  const item: Backup = await response.json()
  await open(page)
  const entry = page.locator('.backup-log li').filter({ hasText: item.name })
  const restore = entry.getByRole('button', { name: '恢复' })
  await page.screenshot({ path: info.outputPath('backup-center.png'), animations: 'disabled' })
  await restore.click()
  const submit = button(page, '确认安排恢复')
  await expect(submit).toBeDisabled()
  await page.getByRole('checkbox', { name: /确认要恢复整个工作区/ }).check()
  await page.keyboard.press('Escape')
  expect((await status(page)).pending).toBeNull()
  try {
    await restore.click()
    await expect(submit).toBeDisabled()
    await page.getByRole('checkbox', { name: /确认要恢复整个工作区/ }).check()
    await submit.click()
    await expect(button(page, '取消恢复')).toBeVisible()
    expect((await status(page)).pending).toBe(item.name)
    await page.goto('/')
    await page.getByRole('link', { name: '查看数据备份' }).click()
    await expect(button(page, '取消恢复')).toBeVisible()
    await page.reload()
    await page.setViewportSize({ width: 320, height: 800 })
    await button(page, '数据备份').click()
    await expect(page.getByText('待重启恢复')).toBeVisible()
    await expect(restore).toBeDisabled()
    await expect(button(page, '设置计划')).toBeDisabled()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
    await page.screenshot({ path: info.outputPath('backup-mobile.png'), animations: 'disabled', fullPage: true })
    await button(page, '取消恢复').click()
    await button(page, '确认取消恢复').click()
    await expect(restore).toBeEnabled()
    expect((await status(page)).pending).toBeNull()
  } finally {
    if ((await status(page)).pending === item.name) {
      await page.request.post(root + '/cancel', { headers, data: { confirmed: true, name: item.name } })
    }
  }
})

test('按类型检索备份并翻页，校验失败展示原因', async ({ page }) => {
  const records = Array.from({ length: 21 }, (_, i) => ({
    name: 'marketflow-auto-20261229T080000Z-' + String(i).padStart(12, '0') + '.sqlite3',
    created_at: '2026-12-29T08:00:00Z', kind: 'auto', size_bytes: 1024,
  }))
  await page.route(url => url.pathname === root, route => {
    const params = new URL(route.request().url()).searchParams
    const index = Number(params.get('offset'))
    const items = records.filter(item => item.kind === params.get('kind'))
    return route.fulfill({ json: { total: items.length, items: items.slice(index, index + 20) } })
  })
  await page.route('**' + root + '/verify', route => route.fulfill({ status: 422, json: { detail: '备份校验未通过' } }))
  await open(page)
  const filter = page.getByLabel('备份类型')
  await filter.selectOption('auto')
  await expect(page.locator('.backup-log li')).toHaveCount(20)
  await button(page, '下一页').click()
  await expect(page.getByText(records[20].name)).toBeVisible()
  await expect(button(page, '下一页')).toBeDisabled()
  await button(page, '校验').click()
  await expect(page.getByRole('alert')).toHaveText('备份校验未通过')
  await filter.selectOption('pre-restore')
  await expect(page.getByText('当前筛选或页码下没有备份。')).toBeVisible()
  await filter.selectOption('auto')
  await expect(button(page, '上一页')).toBeDisabled()
  await expect(page.getByText(records[0].name)).toBeVisible()
})

test('重启恢复结果可确认，工作台不重复提示，备份中心仍能查看', async ({ page }) => {
  const original = await status(page)
  const result = { success: true, message: '已恢复本机测试工作区', at: '2026-12-30T02:00:00Z',
    name: 'marketflow-manual-20261229T080000Z-123456789abc.sqlite3' }
  await page.route('**' + root + '/status', route => route.fulfill({ json: { ...original, result } }))
  await page.goto('/')
  await expect(page.getByText(/已恢复本机测试工作区/)).toBeVisible()
  await button(page, '知道了').click()
  const loaded = page.waitForResponse('**' + root + '/status')
  await page.reload()
  await loaded
  await expect(page.getByText(/已恢复本机测试工作区/)).toHaveCount(0)
  await page.goto('/#settings/backups')
  await expect(page.getByText(result.message)).toBeVisible()
})
