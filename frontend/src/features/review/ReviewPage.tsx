import { imageText } from './brand'
import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { ArrowLeft, CalendarDays, Check, Copy as CopyIcon, Download, FilePenLine, GitCompareArrows, ImageDown, PenLine, Send } from 'lucide-react'
import type { Focus } from '../calendar/api'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { modelLabel } from '../providers/labels'
import { type Seed } from '../writing/Writer'
import { Channel } from './Workbench'
import { ChangeSource, Evidence, Timeline } from './Evidence'
import { covers, coverUrl, download } from './coverApi'
import { hasReviewNotes, missingXhsMaterials } from './checks'
import { ImageApproval } from './ImageApproval'
import { CoverPanel } from './CoverPanel'
import { actions, channels, review, statusNames, type Action, type Copy, type Manuscript, type Reference, type Snapshot } from './api'

const RevisionCompare = lazy(() => import('./RevisionCompare').catch(() => ({
  default: () => <p role="alert">无法加载版本对比，请确认本机服务已启动，再刷新页面。</p>,
})))

type Props = {
  product: number
  id: number
  back: () => void
  open: (id: number) => void
  publish: (key: string) => void
  schedule: (target: Focus) => void
  rewrite: (source: Seed) => void
  guard: (value: boolean) => void
}

export function ReviewPage(props: Props) {
  const { product, id } = props
  const load = useCallback((signal: AbortSignal) => review.get(product, id, signal), [product, id])
  return <AsyncView load={load}>{data => <Editor {...props} initial={data} />}</AsyncView>
}

function Editor({ initial, product, back, open, publish, schedule, rewrite, guard }: Props & { initial: Manuscript }) {
  const [{ card, history, related }, setData] = useState(initial)
  const item = history[0]
  const [edit, setEdit] = useState<Copy>()
  const [baseline, compare] = useState<Snapshot>()
  const [reused, setReused] = useState<number>()
  const [reference, setReference] = useState<Reference>()
  const [dialog, setDialog] = useState<'approve' | 'return'>()
  const [busy, setBusy] = useState(false)
  const [problem, flagImage] = useState<number>()
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [notice, notify] = useState('')
  const editing = !!edit
  const pending = card.status === 'pending'
  const old = card.number !== card.latest
  const notes = hasReviewNotes(item.body)
  const missing = item.channel === '小红书' ? missingXhsMaterials(item) : []

  useEffect(() => {
    if (!editing) return
    function leave(e: BeforeUnloadEvent) { e.preventDefault(); e.returnValue = true }
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [editing, guard])

  function start(replace = false, previous?: Snapshot) {
    if (previous && (busy || edit)) return
    if (!edit) setReused(previous?.revision)
    setEdit(current => current ?? {
      title: (previous ?? item).title, body: (previous ?? item).body,
      audience: item.audience, kind: item.kind, channel: item.channel,
    })
    if (replace) setReference({ document_id: item.document_id, number: item.latest, blocks: [] })
    notify('')
    setError('')
  }

  async function change(action: Action | 'save' | 'copy' | 'download' | 'image', checked?: number[]) {
    if (busy) return
    setBusy(true)
    setError('')
    notify('')
    try {
      if (action === 'save' && edit) {
        setData(await review.save(product, card, edit, reference))
        setEdit(undefined)
        setReference(undefined)
        notify('已保存新版本，请重新提审。')
      } else if (action === 'image') {
        notify('已请求下载 ' + await covers.export(product, card))
      } else if (action === 'copy' || action === 'download') {
        const result = await review.export(product, card)
        if (action === 'copy') {
          try { await navigator.clipboard.writeText(result.content) }
          catch { throw new Error('浏览器未允许复制，请使用文件导出。') }
          notify('已复制批准版本。')
        } else {
          download(new Blob([result.content], { type: 'text/plain;charset=utf-8' }), result.filename)
          notify('已请求下载 ' + result.filename)
        }
      } else if (action !== 'save') {
        const prefix = problem ? '第 ' + problem + ' 张配图 · ' : ''
        setData(await review.decide(product, card, action, action === 'return' ? prefix + reason.trim() : '', checked))
        notify({ submit: '已提交审核。', approve: '已批准此版本，可在本机导出。', return: '已退回草稿。' }[action])
      }
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setDialog(undefined)
      setBusy(false)
    }
  }

  return <div className="content review">
    <div className="review-path">
      <button className="button small" aria-label="返回审核中心" onClick={back}><ArrowLeft />审核中心</button>
      <span>选题 #{card.topic_id} · 稿件 #{card.id} · v{card.revision}</span>
      <span className={'badge ' + card.status}>{statusNames[card.status]}</span>
      {!editing && history.length > 1 && <button className="button small" disabled={busy}
        onClick={() => compare(history[1])}><GitCompareArrows />对比版本</button>}
      {!editing && <button className="button small" disabled={busy}
        onClick={() => schedule({ run: card.id, revision: card.revision })}><CalendarDays />稿件排期</button>}
    </div>
    <h1>{card.topic}</h1>
    {related.length > 1 && <div className="siblings" aria-label="同题稿件">
      {related.map(c => <button key={c.id} aria-pressed={card.id === c.id} disabled={busy}
        onClick={() => open(c.id)}>#{c.id} {c.channel} · {c.kind} · {statusNames[c.status]}</button>)}
    </div>}
    <div className="review-columns">
      <section className="panel manuscript">
        <div className="writing-row">
          <h2><FilePenLine />{edit ? '编辑稿件' : '稿件正文'}</h2>
          <small>{modelLabel(card.model)} 起草 · {Array.from(edit?.body ?? item.body).length} 字</small>
        </div>
        {card.reason && <div className="return-note">退回原因　{card.reason}</div>}
        {edit && reused && <p className="source-change" role="status">已载入 v{reused} 的标题和正文，尚未保存。请核对文案与写稿依据、配图是否匹配。</p>}
        {edit ? <CopyFields multi={item.images.length > 1} value={edit} update={setEdit} disabled={busy} reused={!!reused} /> :
          <>
            <div className="review-path"><Channel name={item.channel} /><span>{item.kind}</span><span>读者 · {item.audience}</span></div>
            {item.title && <h3 className="copy-title">{item.title}</h3>}
            <div className="copy-body">{item.body}</div>
            {notes && <p className="source-change">正文包含待核对标记。导出会保留全部正文，请检查并移除内部批注。</p>}
            <CoverPanel card={card} item={item} product={product} disabled={busy} guard={guard} saved={data => {
              setData(data)
              setError('')
              notify('配图变更已保存至 v' + data.card.revision + '，请重新提审。')
            }} />
          </>}
        <div className="review-actions">
          {!edit && missing.length > 0 && <p className="muted">
            如需使用小红书图文素材包，请先补齐{missing.join('、')}。仅模拟发布可跳过。
          </p>}
          {old && !reference && <p className="source-change">当前稿件使用旧资料 v{card.number}，最新为 v{card.latest}。</p>}
          {error && <p className="error" role="alert">{error}</p>}
          {notice && <p className="success" role="status">{notice}</p>}
          {edit ? <>
            <p className="muted">保存后生成新版草稿，需重新审核。旧版本仍可查看。</p>
            <div className="desk-buttons">
              <button className="button" disabled={busy} onClick={() => { setEdit(undefined); setReference(undefined); setError('') }}>取消编辑</button>
              <button className="button primary" disabled={busy || !edit.body.trim() || !edit.audience.trim() || reference?.blocks.length === 0}
                onClick={() => change('save')}>保存新版本</button>
            </div>
          </> : <div className="desk-buttons">
            <button className="button" disabled={busy} onClick={() => start()}><PenLine />编辑</button>
            {card.status === 'draft' && <button className="button primary" disabled={busy} onClick={() => change('submit')}><Send />提交审核</button>}
            {pending && <>
              <button className="button" disabled={busy} onClick={() => { setReason(''); flagImage(undefined); setDialog('return') }}>退回</button>
              <button className="button primary" disabled={busy} onClick={() => setDialog('approve')}><Check />批准</button>
            </>}
            {card.status === 'approved' && <>
              <button className="button" disabled={busy} onClick={() => publish(card.id + '-' + card.revision)}>
                <Send />前往发布中心
              </button>
              <button className="button" disabled={busy} onClick={() => change('copy')}><CopyIcon />复制</button>
              <button className="button primary" disabled={busy} onClick={() => change('download')}>
                <Download />导出 {item.kind === '短文' ? 'Markdown' : 'TXT'}
              </button>
              {item.images.length === 1 && <button className="button" disabled={busy} onClick={() => change('image')}>
                <ImageDown />导出配图
              </button>}
            </>}
          </div>}
          {!edit && <button className="setup-link" disabled={busy} onClick={() => rewrite({
            document_id: item.document_id, number: item.number, topic: card.topic,
            channel: item.channel, kind: item.kind, audience: item.audience,
          })}>沿用选题，重新选段写稿</button>}
        </div>
      </section>
      <div className="reference-column">
        {reference ? <ChangeSource product={product} reference={reference} set={setReference} cancel={() => setReference(undefined)} />
          : <Evidence product={product} item={item} change={busy ? undefined : () => start(true)} />}
        <Timeline key={card.revision} history={history} product={product} id={card.id}
          compare={editing || busy ? undefined : compare} />
      </div>
    </div>
    {baseline && !editing && <Dialog title="版本对比" close={() => compare(undefined)}>
      <Suspense fallback={<p role="status">正在加载版本对比…</p>}>
        <RevisionCompare history={history} initial={baseline} product={product} id={card.id}
          reuse={previous => { compare(undefined); start(false, previous) }} />
      </Suspense>
    </Dialog>}
    {dialog === 'approve' && item.images.length > 1 ? <ImageApproval product={product} card={card} item={item}
      busy={busy} close={() => setDialog(undefined)} approve={checked => change('approve', checked)}
      reject={position => { flagImage(position); setReason(''); setDialog('return') }} /> :
      dialog && <Dialog title={dialog === 'approve' ? '批准当前稿件' : '退回修改'} busy={busy} close={() => setDialog(undefined)}>
      <div className="review-cost">
        <strong>#{card.id} · v{card.revision} · {card.channel} · {card.kind}</strong>
        {dialog === 'approve' ? <>
          <p>请确认已核对正文、来源与使用限制。批准后可复制和导出本版，不会自动发布。</p>
          {item.cover && <>
            <img className="approval-cover" src={coverUrl(product, card.id, item.revision)} alt="待批准的配图" />
            {item.cover.layout && <p className="caption-text">封面文字 · {imageText(item.cover.layout)}</p>}
            <p>本次批准包含配图。请检查文字、画面与使用权，核对平台的 AI 内容标注要求。</p>
          </>}
          {old && <p className="source-change">本版仍引用旧资料 v{card.number}。</p>}
          {notes && <p className="source-change">正文仍有待核对标记。</p>}
        </> : <label>退回原因{problem && ' · 第 ' + problem + ' 张配图'}
          <textarea data-focus rows={4} maxLength={problem ? 480 : 500} value={reason} onChange={e => setReason(e.target.value)} />
        </label>}
        <div className="form-actions">
          <button disabled={busy} className="button" onClick={() => setDialog(undefined)}>取消</button>
          <button className="button primary" disabled={busy || (dialog === 'return' && !reason.trim())}
            onClick={() => change(dialog)}>确认{actions[dialog]}</button>
        </div>
      </div>
    </Dialog>}
  </div>
}

function CopyFields({ value, update, disabled, multi, reused }: {
  multi: boolean; value: Copy; update: (v: Copy) => void; disabled: boolean; reused: boolean
}) {
  return <fieldset disabled={disabled} className="copy-fields">
    <label>标题（选填，将单独导出在正文上方）<input autoFocus={reused} maxLength={150} value={value.title} onChange={e => update({ ...value, title: e.target.value })} /></label>
    <div className="writing-pair">
      <label>目标平台<select disabled={multi} value={value.channel} onChange={e => update({ ...value, channel: e.target.value })}>
        {channels.map(name => <option key={name}>{name}</option>)}
      </select></label>
      <label>稿件类型<select value={value.kind} onChange={e => update({ ...value, kind: e.target.value as Copy['kind'] })}>
        <option>短帖</option><option>短文</option>
      </select></label>
    </div>
    {multi && <small>多图稿件仅支持小红书。若需切换平台，请先将配图减至一张。</small>}
    <label>目标读者<input maxLength={60} value={value.audience} onChange={e => update({ ...value, audience: e.target.value })} /></label>
    <label>正文<textarea rows={10} maxLength={20000} value={value.body} onChange={e => update({ ...value, body: e.target.value })} /></label>
  </fieldset>
}
