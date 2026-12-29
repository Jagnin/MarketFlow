import { useCallback, useState } from 'react'
import { BookOpen, CalendarDays, ChevronDown, CodeXml, FileText, GitBranch, PenLine, Plus, Tag } from 'lucide-react'
import { api, dateText, fileSize, type Block, type DocumentInfo, type Version } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'

function Paragraph({ block }: { block: Block }) {
  // Render only text children. Embedded links, images and HTML stay inert.
  const { kind, line, text } = block
  if (kind === 'h1') return <h2 data-line={line}>{text}</h2>
  if (kind.startsWith('h')) return <h3 data-line={line}>{text}</h3>
  if (kind === 'code') return <pre data-line={line}>{text}</pre>
  return <p data-line={line}>{text}</p>
}

type Props = {
  product: number
  doc: DocumentInfo
  version: Version
  choose: (version: number) => void
  addVersion: () => void
  write: () => void
}

export function Reader({ product, doc, version: v, choose, addVersion, write }: Props) {
  const [raw, setRaw] = useState(false)
  const latest = doc.versions[0].number
  const load = useCallback((signal: AbortSignal) =>
    api.snapshot(product, doc.id, v.number, signal), [product, doc.id, v.number])

  return <section className="panel reader" aria-label="资料详情">
    <div className="tools">
      <div className="segmented">
        <button aria-pressed={!raw} onClick={() => setRaw(false)}><BookOpen />阅读</button>
        <button aria-pressed={raw} onClick={() => setRaw(true)}><CodeXml />原文</button>
      </div>
      <div className="tools-end">
        <label className="version-select">
          <GitBranch />
          <select aria-label="资料版本" value={v.number} onChange={e => choose(Number(e.target.value))}>
            {doc.versions.map(item => <option key={item.number} value={item.number}>
              v{item.number}{item.number === latest ? ' 最新' : ' 历史'}
            </option>)}
          </select>
          <ChevronDown />
        </label>
        <button className="button small" onClick={addVersion}><Plus />添加版本</button>
      </div>
    </div>
    {latest !== v.number && <div className="older">
      正在查看历史版本 v{v.number}
      <button onClick={() => choose(latest)}>查看最新 v{latest}</button>
    </div>}
    <AsyncView load={load}>{snapshot => <div className="paper">
      <div className="metadata">
        <span><FileText />{v.filename}</span>
        <span><CalendarDays />{dateText(v.created_at)}</span>
        {v.source && <span><Tag />{v.source}</span>}
      </div>
      {raw ? <pre className="raw">{snapshot.markdown}</pre> :
        <article>
          {snapshot.blocks[0]?.kind !== 'h1' && <h2>{v.title}</h2>}
          {snapshot.blocks.map((block, i) => <Paragraph key={i} block={block} />)}
        </article>}
      <footer className="reader-footer">
        <span>Markdown</span><span>{fileSize(v.size)}</span><span>{v.sections} 个小节</span>
        <button className="button small write-from" onClick={write}><PenLine />用这版写稿</button>
      </footer>
    </div>}</AsyncView>
  </section>
}
