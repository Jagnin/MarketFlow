import { useCallback } from 'react'
import { BookOpen, FileText, PenLine } from 'lucide-react'
import { dateText } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { localModel, modelLabel } from '../providers/labels'
import { writing, yuan, type Draft, type DraftInfo } from './api'

type Props = {
  drafts: DraftInfo[]
  product: number
  current?: number
  choose: (id?: number) => void
  open: (id: number) => void
}

export function DraftShelf({ drafts, product, current, choose, open }: Props) {
  const id = current ?? drafts[0]?.id
  const load = useCallback((signal: AbortSignal) => writing.detail(product, id, signal), [product, id])
  if (!drafts.length) return <section className="empty panel">
    <FileText /><h2>还没有草稿</h2><p>选好原文后生成的初稿会保存在这里。</p>
    <button className="button" onClick={() => choose()}><PenLine />去写稿</button>
  </section>
  return <div className="panes">
    <section className="panel list-pane" aria-label="已存草稿">
      <div className="files">
        {drafts.map(d => <button key={d.id} className="file-row" aria-pressed={id === d.id}
          onClick={() => choose(d.id)}>
          <span className="file-info">
            <small>#{d.id} · {d.channel} · {d.kind}</small>
            <strong>{d.topic}</strong>
            <small>{dateText(d.created_at)}</small>
          </span>
        </button>)}
      </div>
    </section>
    <section className="panel">
      <AsyncView key={id} load={load}>{draft => <DraftReader draft={draft} open={() => open(id)} />}</AsyncView>
    </section>
  </div>
}

function DraftReader({ draft: d, open }: { draft: Draft; open: () => void }) {
  return <div className="draft-reader">
    <div className="writing-row">
      <span className="pill">生成时的原稿</span>
      <small>{d.model === 'mock' ? '本地模板 · 未调用 AI' : modelLabel(d.model)}</small>
      <button className="button primary small" onClick={open}>打开当前稿件</button>
    </div>
    <h2>{d.topic}</h2>
    <div className="metadata">{d.channel} · {d.kind} · 写给{d.audience}</div>
    {d.prompt_versions && <div className="metadata">
      写作风格 · {d.prompt_versions.writing ? 'v' + d.prompt_versions.writing : '内置'}
      {'　'}{d.channel}偏好 · {d.prompt_versions.platform ? 'v' + d.prompt_versions.platform : '内置'}
      {d.prompt_versions.project && '　项目偏好 · v' + d.prompt_versions.project}
    </div>}
    <div className="draft-body">{d.body}</div>
    {d.model !== 'mock' && <p className="muted">{d.input_tokens === null || d.output_tokens === null
      ? localModel(d.model) ? '本机推理 · 未返回用量' : '无用量回执，保留预算 ' + yuan(d.cost_micro)
      : '输入 ' + d.input_tokens + ' / 输出 ' + d.output_tokens + ' token · 费用估算 ' + yuan(d.cost_micro)}
    </p>}
    <div className="sources">
      <h3><BookOpen />写稿依据</h3>
      <p className="muted">{d.filename} · v{d.number} · {d.source || '未填写来源'}</p>
      {d.latest !== d.number && <p className="older">最新资料为 v{d.latest}，本稿仍引用 v{d.number}。</p>}
      {d.excerpts.map((part, index) => <div className="quote" key={index}>
        <small>行 {part.line}</small><span>{part.text}</span>
      </div>)}
    </div>
    <p className="muted">这里保留初始版本。请打开当前稿件查看后续修改和审核进度。</p>
  </div>
}
