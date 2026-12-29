import { expect, test } from '@playwright/test'
import { button, setup, title } from './publishingFixture'

test('刷新后仅可载入本版后台策划建议，确认替换后仍需手动保存', async ({ page }, info) => {
  const { root, draft } = await setup(page, '松页笔记 · 载入策划 ' + info.repeatEachIndex)
  const url = await draft(title, '小红书', true)
  const product = Number(root.split('/').at(-1))
  const run = Number(url.split('/').at(-1))
  const job = {
    product_id: product, run_id: run, revision: 2, kind: 'plan', status: 'succeeded', result_available: true,
    created_at: '2026-12-26T10:00:00+08:00', completed: 1, total: 1, message: '策划完成', draft_ids: [],
  }
  await page.route('**' + root + '/jobs', route => route.fulfill({ json: { jobs: [
    { ...job, id: 8, product_id: product + 1 }, { ...job, id: 7, run_id: run + 1 },
    { ...job, id: 6, revision: 1 }, { ...job, id: 5, result_available: false },
    { ...job, id: 4, status: 'failed' }, { ...job, id: 3, kind: 'image' },
    { ...job, id: 2 }, { ...job, id: 1 },
  ] } }))
  const reads: string[] = []
  const posts: string[] = []
  const heading = '载入的课堂笔记'
  await page.route('**' + root + '/jobs/*/result', route => {
    reads.push(new URL(route.request().url()).pathname)
    return route.fulfill({ json: {
      pages: [{ heading, caption: '课后记得导出', prompt: '教室窗边的松绿笔记本和钢笔' }],
      model: '模拟模型', cost_micro: 230, input_tokens: 32, output_tokens: 8,
    } })
  })
  page.on('request', request => {
    if (request.method() === 'POST') posts.push(new URL(request.url()).pathname)
  })

  await page.goto(url)
  await page.reload()
  const dialog = page.getByRole('dialog')
  const click = (name: string) => button(page, name).click()
  const field = (name: string) => dialog.getByLabel(name, { exact: true })
  await click('AI 图文策划')
  await expect(field('后台策划任务').locator('option')).toHaveCount(2)
  await field('后台策划任务').selectOption('1')
  await field('图上标题').fill('保留我的修改')
  const shape = dialog.getByRole('combobox', { name: '画幅' })
  await shape.selectOption('square')
  await field('整组画面风格').fill('清新水彩')
  await click('品牌设置')
  await field('品牌名称').fill('松页自习室')
  page.once('dialog', prompt => prompt.dismiss())
  await click('载入后台建议')
  await expect(field('图上标题')).toHaveValue('保留我的修改')
  expect(reads).toEqual([])
  page.once('dialog', prompt => prompt.accept())
  await click('载入后台建议')
  await expect(field('图上标题')).toHaveValue(heading)
  await expect(field('图片总数')).toHaveValue('1')
  await expect(shape).toHaveValue('square')
  await expect(field('整组画面风格')).toHaveValue('清新水彩')
  await expect(field('品牌名称')).toHaveValue('松页自习室')
  await expect(dialog).toContainText('方案未保存')
  expect(reads).toEqual([root + '/jobs/1/result'])
  expect(posts).toEqual([])
  await click('保存方案')
  await expect(dialog).toContainText('方案已保存')
  await click('关闭')
  await expect(page.locator('.review-path').first()).toContainText('已批准')
  await expect(page.locator('.review-path').first()).toContainText('v2')
  await click('AI 图文策划')
  await expect(field('图上标题')).toHaveValue(heading)
  expect(posts).toEqual([root + '/review/' + run + '/plan/save'])
})
