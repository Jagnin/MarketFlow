import { useCallback, useEffect, useState } from 'react'
import { ArrowUpRight, CheckCircle2, FileText, FolderOpen, Search, Upload, X } from 'lucide-react'
import { api, dateText, type DocumentInfo, type Imported, type Product } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { ProjectSummary } from '../projects/ProjectSummary'
import { ImportForm } from './Forms'
import { Reader } from './Reader'

export type View = 'library' | 'history'
type Props = {
  product: Product
  view: View
  configure: () => void
  navigate: (view: View) => void
  writeFrom: (source: Imported) => void
}

export function Library({ product, view, navigate, writeFrom, configure }: Props) {
  const [reload, setReload] = useState(0)
  const [selected, setSelected] = useState<Imported>()
  const [dialog, setDialog] = useState<DocumentInfo | 'new'>()
  const [query, setQuery] = useState('')
  const [notice, setNotice] = useState('')
  const load = useCallback((signal: AbortSignal) => api.documents(product.id, signal), [product.id])

  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 3200)
    return () => clearTimeout(timer)
  }, [notice])

  function open(doc: DocumentInfo, number: number) {
    setSelected({ document_id: doc.id, number })
    if (view === 'history') setQuery('')
    navigate('library')
  }

  function onImported(result: Imported) {
    setSelected(result)
    setDialog(undefined)
    setQuery('')
    setReload(n => n + 1)
    setNotice(result.number === 1 ? '资料已导入' : '已保存新版本 v' + result.number)
    navigate('library')
  }

  return <div className="content">
    <AsyncView key={reload} load={load}>{docs => {
      const versions = docs.flatMap(doc => doc.versions.map(version => ({ doc, version })))
        .sort((a, b) => b.version.created_at.localeCompare(a.version.created_at))
      const term = query.trim().toLowerCase()
      const filtered = term ? docs.filter(d => [d.name, d.versions[0].title, d.versions[0].filename]
        .some(text => text.toLowerCase().includes(term))) : docs
      const doc = filtered.find(d => d.id === selected?.document_id) ?? filtered[0]
      const version = doc?.versions.find(v => doc.id === selected?.document_id && v.number === selected.number)
        ?? doc?.versions[0]

      return <>
        <div className="page-heading">
          <div>
            <h1>{view === 'history' ? '版本记录' : '项目资料'}</h1>
            <p>{docs.length} 份资料<span className="separator">·</span>{versions.length} 个版本</p>
          </div>
          <button className="button primary" onClick={() => setDialog('new')}><Upload />导入资料</button>
        </div>
        {view === 'library' && <ProjectSummary product={product} configure={configure} />}
        {!docs.length ? <section className="empty panel">
          <FolderOpen /><h2>还没有资料</h2><p>导入第一份 Markdown 文件，开始为这个项目积累资料。</p>
        </section> : view === 'history' ?
          <section className="panel timeline">
            {versions.map(({doc, version: v}) => <button className="history-row" key={doc.id + '-' + v.number}
              onClick={() => open(doc, v.number)}>
              <span className="file-symbol"><FileText /></span>
              <span className="history-name"><strong>{v.title}</strong><small>{v.filename}</small></span>
              <span className="pill">v{v.number}</span>
              <span className="muted">{v.source || '未填写来源'}</span>
              <span className="muted">{dateText(v.created_at)}</span><ArrowUpRight />
            </button>)}
          </section> :
          <div className="panes">
            <section className="panel list-pane" aria-label="资料列表">
              <div className="search">
                <Search /><input type="search" placeholder="搜索标题或文件名" aria-label="搜索资料"
                  value={query} onChange={e => setQuery(e.target.value)} />
              </div>
              <div className="list-label"><span>全部资料</span><span>{filtered.length}</span></div>
              <div className="files">
                {filtered.map(item => {
                  const latest = item.versions[0]
                  return <button key={item.id} className="file-row" aria-pressed={doc?.id === item.id}
                    onClick={() => open(item, latest.number)}>
                    <span className="file-symbol"><FileText /></span>
                    <span className="file-info">
                      <strong>{latest.title}</strong>
                      <span className="truncate">{item.name}</span>
                    </span>
                    <span className="version-tag">v{latest.number}</span>
                  </button>
                })}
                {!filtered.length && <div className="no-result">没有匹配的资料</div>}
              </div>
            </section>
            {doc && version ? <Reader key={doc.id + '-' + version.number}
              product={product.id} doc={doc} version={version} choose={value => open(doc, value)}
              write={() => writeFrom({ document_id: doc.id, number: version.number })}
              addVersion={() => setDialog(doc)} /> :
              <div className="panel empty"><Search /><p>换个关键词试试</p>
                <button className="button" onClick={() => setQuery('')}>清空搜索</button></div>}
          </div>}
      </>
    }}</AsyncView>
    {dialog && <ImportForm product={product} target={dialog === 'new' ? undefined : dialog}
      close={() => setDialog(undefined)} done={onImported} />}
    {notice && <div role="status" className="toast"><CheckCircle2 />{notice}
      <button className="icon" aria-label="关闭提示" onClick={() => setNotice('')}><X /></button>
    </div>}
  </div>
}
