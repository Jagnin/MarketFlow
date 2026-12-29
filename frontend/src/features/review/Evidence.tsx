import { imageText } from './brand'
import { useCallback, useState } from 'react'
import { BookOpen, GitBranch, GitCompareArrows, History } from 'lucide-react'
import { api, dateText, limitation } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { SourcePicker } from '../writing/SourcePicker'
import { actions, type Reference, type Snapshot } from './api'
import { ImageStrip, imageName } from './ImageStrip'
import { coverUrl } from './coverApi'

export function Evidence({ product, item, change }: {
  product: number; item: Snapshot; change?: () => void
}) {
  const load = useCallback((signal: AbortSignal) =>
    api.snapshot(product, item.document_id, item.number, signal), [product, item.document_id, item.number])
  return <section className="panel evidence" aria-label="原文核对">
    <div className="writing-row">
      <h2><BookOpen />写稿依据</h2>
      {change && <button className="button small" onClick={change}><GitBranch />更换依据</button>}
    </div>
    <div>
      <strong>{item.filename} · v{item.number}</strong>
      <p className="muted">{item.source || '未填写来源'}</p>
    </div>
    {item.number !== item.latest && <p className="source-change">
      最新资料为 v{item.latest}。当前仍引用 v{item.number}，请核对是否适用。
    </p>}
    {item.excerpts.map((part, i) => <div className="quote" key={i}>
      <small>行 {part.line}</small><span>{part.text}</span>
    </div>)}
    <AsyncView key={item.document_id + '-' + item.number} load={load}>{source => {
      const warnings = source.blocks.filter(block => limitation(block.text) &&
        !item.excerpts.some(e => e.line === block.line && e.text === block.text))
      return <>
        {warnings.length > 0 && <div className="source-change">
          <strong>未引用的限制说明 · {warnings.length} 处</strong>
          {warnings.slice(0, 3).map((part, index) => <p key={index}>行 {part.line}　{part.text.slice(0, 200)}</p>)}
          <small>按关键词提示，请人工核对完整原文。</small>
        </div>}
        <details>
          <summary>查看完整原文 v{item.number}</summary>
          <pre className="review-source">{source.markdown}</pre>
        </details>
      </>
    }}</AsyncView>
  </section>
}

export function ChangeSource({ product, reference, set, cancel }: {
  product: number; reference: Reference; set: (next: Reference) => void; cancel: () => void
}) {
  const load = useCallback((signal: AbortSignal) => api.documents(product, signal), [product])
  return <div className="replace-source">
    <p className="source-change">重新勾选依据后保存新稿。正文需手动修改，旧版记录会保留。</p>
    <AsyncView load={load}>{docs => <SourcePicker docs={docs} product={product}
      data={reference} change={patch => set({ ...reference, ...patch })} />}</AsyncView>
    <button className="button small" onClick={cancel}>保留原依据</button>
  </div>
}

export function Timeline({ history, product, id, compare }: {
  history: Snapshot[]; product: number; id: number; compare?: (previous: Snapshot) => void
}) {
  const [selected, setSelected] = useState(0)
  const item = history[selected] ?? history[0]
  return <section className="panel timeline-log">
    <div className="writing-row">
      <h2><History />版本与审核记录</h2>
      <select aria-label="稿件历史版本" value={selected} onChange={e => setSelected(Number(e.target.value))}>
        {history.map((v, i) => <option key={v.revision} value={i}>v{v.revision} {i ? '历史' : '当前'}</option>)}
      </select>
    </div>
    <ol>
      <li><strong>{item.revision === 1 ? '生成原稿' : '保存新版'} v{item.revision}</strong><small>{dateText(item.created_at)}</small></li>
      {item.events.map((event, i) => <li key={i}>
        <strong>{actions[event.action]}{event.checked_images && ' · 已逐张确认 ' + event.checked_images.length + ' 张配图'}</strong><small>{dateText(event.created_at)}</small>
        {event.reason && <p className="return-note">{event.reason}</p>}
      </li>)}
    </ol>
    {selected > 0 && compare && <button className="button small" onClick={() => compare(item)}>
      <GitCompareArrows />与当前版对比
    </button>}
    {selected > 0 && <div className="old-copy">
      <small>只读 · {item.channel} · {item.kind} · {item.audience}</small>
      <h3>{item.title}</h3><p>{item.body}</p>
      {item.cover && <PastImages key={item.revision} item={item} product={product} id={id} />}
      <small>{item.filename} · v{item.number} · {item.source}</small>
      {item.excerpts.map((part, i) => <p key={i}>行 {part.line}　{part.text}</p>)}
    </div>}
  </section>
}

function PastImages({ item, product, id }: { item: Snapshot; product: number; id: number }) {
  const [position, choose] = useState(1)
  const layout = item.images[position - 1].layout
  return <>
    <img className="approval-cover" key={position} src={coverUrl(product, id, item.revision, position)} alt="历史版本配图" />
    {item.images.length > 1 && <ImageStrip product={product} id={id} revision={item.revision} count={item.images.length}
      selected={position} choose={choose} />}
    {layout && <p className="caption-text">{imageName(position)}文字 · {imageText(layout)}</p>}
  </>
}
