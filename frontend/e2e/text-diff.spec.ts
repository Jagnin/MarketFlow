import { expect, test } from '@playwright/test'
import { diffText } from '../src/features/review/textDiff'

function compare(before: string, after: string) {
  const parts = diffText(before, after)
  expect(parts.filter(p => p.kind !== 'add').map(p => p.text).join('')).toBe(before)
  expect(parts.filter(p => p.kind !== 'remove').map(p => p.text).join('')).toBe(after)
  expect(parts.every((p, i) => p.text.length > 0 && p.kind !== parts[i - 1]?.kind)).toBe(true)
  return parts
}

test('逐字标记中文修改，保留首尾及两处修改间的原文', () => {
  expect(compare('共 3 页，限周一试用。', '共 5 页，限周二试用。')).toEqual([
    { kind: 'same', text: '共 ' },
    { kind: 'remove', text: '3' },
    { kind: 'add', text: '5' },
    { kind: 'same', text: ' 页，限周' },
    { kind: 'remove', text: '一' },
    { kind: 'add', text: '二' },
    { kind: 'same', text: '试用。' },
  ])
  expect(compare('原稿', '新原稿。')).toEqual([
    { kind: 'add', text: '新' },
    { kind: 'same', text: '原稿' },
    { kind: 'add', text: '。' },
  ])
  compare('笔记笔记，笔记。', '笔记，笔记笔记。')
})

test('空标题、单边新增或移除及未改内容不产生空片段', () => {
  expect(compare('', '')).toEqual([])
  expect(compare(' ', ' ')).toEqual([{ kind: 'same', text: ' ' }])
  expect(compare('', '标题')).toEqual([{ kind: 'add', text: '标题' }])
  expect(compare('标题', '')).toEqual([{ kind: 'remove', text: '标题' }])
})

test('完整保留组合表情、重音和换行符，不归一化空白', () => {
  expect(compare(' 👩🏽‍💻e\u0301\r\n末尾\t', ' 👩🏻‍💻é\n末尾\t')).toEqual([
    { kind: 'same', text: ' ' },
    { kind: 'remove', text: '👩🏽‍💻e\u0301\r\n' },
    { kind: 'add', text: '👩🏻‍💻é\n' },
    { kind: 'same', text: '末尾\t' },
  ])
})

test('两万字稿件保留未改段落，大幅重写时限制片段数量', () => {
  const shared = '注意设备限制。'.repeat(2800)
  const parts = compare('前' + shared + '后', '序' + shared + '终')
  expect(parts).toContainEqual({ kind: 'same', text: shared })
  const passage = '这段关于离线使用限制的操作说明需要保留。'
  const rewrite = compare('旧'.repeat(9000) + passage + '稿'.repeat(9000),
    '新'.repeat(7000) + passage + '文'.repeat(8000))
  expect(rewrite).toContainEqual({ kind: 'same', text: passage })
  expect(compare('甲乙'.repeat(10000), '丙乙'.repeat(10000)).length).toBeLessThan(300)
})
