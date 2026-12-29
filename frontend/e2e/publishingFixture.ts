import { expect, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

export const headers = { 'X-MarketFlow': '1' }
export const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
export const title = '校园里的离线笔记'
export const body = '教室里信号不好，也能把这节课记完。打开松页笔记，先写下课名和日期。\n\n笔记只保存在本机。换电脑前，记得导出一份 Markdown 文件。\n\n#校园生活  #离线笔记  #学习方法'

export async function setup(page: Page, name: string) {
  const products = '/api/products'
  const created = await page.request.post(products, { headers, data: { name } })
  expect(created.ok()).toBeTruthy()
  const product = (await created.json()).id
  const root = products + '/' + product
  const imported = await page.request.post(root + '/documents', { headers, multipart: {
    file: { name: 'notes.md', mimeType: 'text/markdown', buffer: Buffer.from('# 松页笔记\n\n离线编辑，单篇导出。') },
  } })
  expect(imported.ok()).toBeTruthy()
  const source = await imported.json()
  async function draft(topic: string, channel: string, approve = false) {
    const fields = { channel, kind: channel === '微信公众号' ? '短文' : '短帖', audience: '学生' }
    const response = await page.request.post(root + '/drafts/template', { headers, data: {
      ...fields, ...source, blocks: [1], topic,
    } })
    expect(response.ok()).toBeTruthy()
    const id = (await response.json()).id
    const url = root + '/review/' + id
    const edited = await page.request.post(url + '/edit', { headers, data: {
      ...fields, title: topic, body: topic === title ? body : '可以把单篇笔记导出到本机。', revision: 1, event_id: 0,
    } })
    expect(edited.ok()).toBeTruthy()
    if (approve) {
      let card = (await edited.json()).card
      for (const action of ['submit', 'approve']) {
        const saved = await page.request.post(url + '/decision', { headers, data: {
          action, revision: card.revision, event_id: card.event_id,
        } })
        expect(saved.ok()).toBeTruthy()
        card = (await saved.json()).card
      }
    }
    return '/#review/' + product + '/' + id
  }
  return { root, draft }
}

export async function approveWithCover(page: Page) {
  const image = process.env.MF_POSTER_FIXTURE ? await readFile(process.env.MF_POSTER_FIXTURE)
    : await page.locator('.brand img').screenshot()
  await button(page, '添加配图').click()
  await button(page, '导入图片').click()
  await page.locator('input[type=file]').setInputFiles({ name: 'demo.png', mimeType: 'image/png', buffer: image })
  await button(page, '采用配图').click()
  await button(page, '提交审核').click()
  await button(page, '批准').click()
  await button(page, '确认批准').click()
  await button(page, '前往发布中心').click()
  return image
}
