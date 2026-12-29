import { useCallback, useState } from 'react'
import { BookOpenCheck, Check } from 'lucide-react'
import { api, limitation, type Block, type DocumentInfo } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import type { Reference } from '../review/api'

type Props = {
  docs: DocumentInfo[]
  product: number
  data: Reference
  change: (next: Partial<Reference>) => void
}

export function SourcePicker({ docs, product, data, change }: Props) {
  const { document_id, number, blocks } = data
  const doc = docs.find(d => d.id === document_id)!
  const version = doc.versions.find(v => v.number === number)!
  const load = useCallback((signal: AbortSignal) =>
    api.snapshot(product, document_id, number, signal), [product, document_id, number])

  return <section className="panel source-picker" aria-label="写稿依据">
    <div className="writing-row">
      <h2><BookOpenCheck />资料选段</h2><span className="pill">已选 {blocks.length} / 5</span>
    </div>
    <div className="source-selects">
      <select aria-label="依据文件" value={document_id} onChange={e => {
        const next = docs.find(d => d.id === Number(e.target.value))!
        change({ document_id: next.id, number: next.versions[0].number, blocks: [] })
      }}>
        {docs.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
      </select>
      <select aria-label="依据版本" value={number}
        onChange={e => change({ number: Number(e.target.value), blocks: [] })}>
        {doc.versions.map(v => <option value={v.number} key={v.number}>
          v{v.number}{v.number === doc.versions[0].number ? ' 最新' : ' 历史'}
        </option>)}
      </select>
    </div>
    <p className="muted">{version.title} · {version.source || '未填写来源'}</p>
    <AsyncView key={document_id + '-' + number} load={load}>{snapshot =>
      <BlockPicker items={snapshot.blocks} selected={blocks} set={next => change({ blocks: next })} />
    }</AsyncView>
  </section>
}

const batch = 40

function BlockPicker({ items, selected, set }: {
  items: Block[]
  selected: number[]
  set: (blocks: number[]) => void
}) {
  const [count, setCount] = useState(batch)
  const total = selected.reduce((n, index) => n + Array.from(items[index].text).length, 0)
  const missing = items.find((item, i) => !selected.includes(i) && limitation(item.text))
  return <>
    {missing && <div className="source-change">未选的限制说明 · 第 {missing.line} 行<br />{missing.text.slice(0, 120)}</div>}
    <div className="writing-row limit">
      <small>选中要引用的原文</small><small aria-live="polite">共 {total.toLocaleString()} / 4,000 字</small>
    </div>
    <div className="segments">
      {items.slice(0, count).map((block, index) => {
        const active = selected.includes(index)
        const length = Array.from(block.text).length
        const reason = active ? '' : length > 4000 ? '单段过长，请先拆分资料'
          : total + length > 4000 ? '超过总字数限制' : selected.length >= 5 ? '已选满 5 段' : ''
        return <button key={index} className={'excerpt ' + (block.kind.startsWith('h') ? 'heading' : '')}
          type="button" aria-pressed={active} disabled={!!reason}
          onClick={() => set(active ? selected.filter(i => i !== index) : [...selected, index])}>
          <span className="tick">{active && <Check />}</span>
          <span>{length > 4000 ? Array.from(block.text).slice(0, 120).join('') + '…' : block.text}
            {reason && <small> · {reason}</small>}
          </span>
          <small>行 {block.line}</small>
        </button>
      })}
      {items.length > count && <button type="button" className="button small" onClick={() => setCount(count + batch)}>
        查看更多段落
      </button>}
    </div>
  </>
}
