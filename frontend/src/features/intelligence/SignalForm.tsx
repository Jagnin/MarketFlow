import { useCallback, useState } from 'react'
import { BookOpen, LoaderCircle } from 'lucide-react'
import { api, type DocumentInfo } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { categories, type SignalInput } from './api'

type Props = {
  product: number
  today: string
  busy: boolean
  error: string
  save: (item: SignalInput) => void
  close: () => void
}

export function SignalForm({ product, today, busy, error, save, close }: Props) {
  const [initial] = useState<SignalInput>({
    title: '', summary: '', source: '', category: '行业动态', observed_on: today,
  })
  const [item, edit] = useState(initial)
  const [pick, toggle] = useState(false)
  const docs = useCallback((signal: AbortSignal) => api.documents(product, signal), [product])
  const dirty = (Object.keys(initial) as (keyof SignalInput)[]).some(key => initial[key] !== item[key])
  const valid = item.title.trim() && item.source.trim() && item.summary.trim() && item.observed_on
  const change = (fields: Partial<SignalInput>) => edit(prev => ({ ...prev, ...fields }))

  function dismiss() {
    if (!busy && (!dirty || window.confirm('情报尚未保存，确定放弃修改？'))) close()
  }

  function adopt(fields: Pick<SignalInput, 'title' | 'source' | 'summary'>) {
    if ((item.source || item.summary) && !window.confirm('用所选段落替换已填写的来源和摘要？')) return
    change({ ...fields, title: item.title || fields.title })
    toggle(false)
  }

  return <Dialog title="录入情报" close={dismiss} busy={busy}>
    <form className="intel-form" onSubmit={e => { e.preventDefault(); if (!busy && valid) save(item) }}>
      <div className="intel-pair">
        <label>情报分类
          <select disabled={busy} value={item.category}
            onChange={e => change({ category: e.target.value as SignalInput['category'] })}>
            {categories.map(c => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label>观察日期
          <input type="date" required disabled={busy} value={item.observed_on} min="2000-01-01" max={today}
            onChange={e => change({ observed_on: e.target.value })} />
        </label>
      </div>
      <label>情报标题
        <input data-focus required disabled={busy} maxLength={100} value={item.title}
          placeholder="一句话概括这条发现" onChange={e => change({ title: e.target.value })} />
      </label>
      <button type="button" className="intel-pick" aria-expanded={pick} disabled={busy} onClick={() => toggle(!pick)}>
        <BookOpen />{pick ? '收起项目资料' : '从项目资料摘录'}
      </button>
      {pick && <AsyncView load={docs}>{list => list.length
        ? <Excerpt product={product} list={list} adopt={adopt} />
        : <p className="muted">还没有项目资料。可以直接填写下方的来源和摘要。</p>}</AsyncView>}
      <label>来源
        <input required disabled={busy} maxLength={200} placeholder="公开出处、资料名称或网址，仅作记录"
          value={item.source} onChange={e => change({ source: e.target.value })} />
      </label>
      <label>情报摘要 <small>{Array.from(item.summary).length} / 1500</small>
        <textarea aria-label="情报摘要" required disabled={busy} rows={4} value={item.summary}
          placeholder="记录可核实的信息，不要填写客户身份或私人资料。" maxLength={1500}
          onChange={e => change({ summary: e.target.value })} />
      </label>
      <p className="muted">保存只写入本机，不访问来源网址。选用 AI 前可核对将要发送的内容。</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions">
        <button type="button" className="button" disabled={busy} onClick={dismiss}>取消</button>
        <button className="button primary" disabled={busy || !valid}>
          {busy && <LoaderCircle className="spin" />}保存情报
        </button>
      </div>
    </form>
  </Dialog>
}

function Excerpt({ product, list, adopt }: {
  product: number; list: DocumentInfo[]
  adopt: (fields: Pick<SignalInput, 'title' | 'source' | 'summary'>) => void
}) {
  const [doc, select] = useState(list[0])
  const version = doc.versions[0]
  const load = useCallback((signal: AbortSignal) =>
    api.snapshot(product, doc.id, version.number, signal), [product, doc.id, version.number])
  return <div className="intel-excerpt">
    <select aria-label="项目资料" value={doc.id} onChange={e => select(list.find(d => d.id === Number(e.target.value))!)}>
      {list.map(d => <option key={d.id} value={d.id}>{d.name} · v{d.versions[0].number}</option>)}
    </select>
    <AsyncView load={load} key={doc.id}>{data => <div className="intel-lines">
      {data.blocks.map(({ text, line }, i) => {
        const label = 'v' + version.number + ' · 第 ' + line + ' 行 · ' + doc.name
        const long = Array.from(text).length > 1500
        return <button type="button" key={i} onClick={() => adopt({
          title: Array.from(version.title || doc.name).slice(0, 100).join(''),
          source: Array.from(label).slice(0, 200).join(''),
          summary: Array.from(text).slice(0, 1500).join(''),
        })}>
          <small>第 {line} 行{long && ' · 仅摘录前 1500 字'}</small>
          <span>{text}</span>
        </button>
      })}
    </div>}</AsyncView>
  </div>
}
