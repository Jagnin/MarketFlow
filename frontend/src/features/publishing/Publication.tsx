import { useState } from 'react'
import { BadgeCheck, CalendarDays, Check, ExternalLink, FileText, Plus, ShieldCheck } from 'lucide-react'
import { Channel } from '../review/Workbench'
import { coverUrl } from '../review/coverApi'
import { platforms } from '../accounts/api'
import { AccountForm } from '../accounts/AccountForms'
import { Preview } from './Preview'
import { PostMetrics } from './PostMetrics'
import { publishing, type Destination, type Item, type Overview } from './api'

type Props = {
  product: number
  item: Item
  destinations: Destination[]
  open: (run: number) => void
  schedule: () => void
  setDirty: (dirty: boolean) => void
  busy: boolean
  added: (destinations: Destination[]) => void
  change: (action: () => Promise<Overview>, tab: 'records' | 'queue', message: string) => Promise<string | undefined>
}

const beijing = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

export function Thumbnail({ product, item }: Pick<Props, 'product' | 'item'>) {
  return <span className="pub-thumb" aria-hidden="true">{item.has_cover ?
    <img loading="lazy" alt="" src={coverUrl(product, item.id, item.revision)} /> : <FileText />}</span>
}

export function Publication({ product, item, destinations, open, setDirty, busy, added, change, schedule }: Props) {
  const post = item.record
  const manual = !!post?.note_url
  const platform = platforms.find(name => name === item.channel)
  const accounts = destinations.filter(a => a.channel === item.channel)
  const [chosen, choose] = useState<number>()
  const [confirming, confirm] = useState(false)
  const [reading, read] = useState(false)
  const [adding, add] = useState(false)
  const target = chosen === undefined ? accounts[0] : accounts.find(a => a.id === chosen)
  const locked = !!post || confirming
  const accountName = post?.account_name ?? target?.name
  const recordTitle = manual ? '手动登记' : '模拟发布'
  const title = confirming ? (post ? '撤销' + recordTitle : '确认发布信息') :
    post ? (reading ? recordTitle + '内容' : '发布记录') : '发布预览'

  function submit() {
    if (post) change(() => publishing.undo(product, post), 'queue', manual ? '已撤销本机登记，线上笔记不受影响。' : '已撤销模拟，当前版本已移回队列。')
    else if (target) change(() => publishing.simulate(product, item, target), 'records',
      '模拟发布完成，已生成记录。未发送到平台。')
  }

  return <>
    <div className="pub-line">
      <h2>{title}</h2>
      {!confirming && !reading && <button className="button small" disabled={busy} onClick={schedule}>
        <CalendarDays />{post ? '在日历查看' : '稿件排期'}
      </button>}
      <span className="pub-approved"><BadgeCheck />{item.current ? '已批准' : '历史批准版'} · v{item.revision}</span>
    </div>
    <div className="pub-account">
      <span>发布账号</span>
      <div className="pub-destination">
        <Channel name={item.channel} />
        {!locked && accounts.length ?
          <select value={target?.id ?? ''} aria-label="发布账号" disabled={busy}
            onChange={e => choose(Number(e.target.value))}>
            {accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select> : <strong>{accountName || (item.channel === '通用' ? '未指定平台' : '暂无可用账号')}</strong>}
      </div>
      {!locked && item.channel !== '通用' && <button className="button small" disabled={busy}
        onClick={() => add(true)} aria-label="添加发布账号" title="添加发布账号"><Plus /></button>}
    </div>

    {!locked && !target && <div className="source-change">
      {item.channel === '通用' ? <>通用稿需要先指定平台并重新审核。<button className="setup-link"
        onClick={() => open(item.id)}>去编辑稿件</button></> :
        <>请添加当前项目的{item.channel}示例账号，或在账号中心恢复已归档的账号。</>}
    </div>}
    {(confirming || (post && !reading)) && <div className="pub-summary">
      <Thumbnail item={item} product={product} />
      <div>
        <h3>{item.title || '无标题 · ' + item.topic}</h3>
        <small>稿件 #{item.id} · {item.kind} · {item.has_cover ? item.image_count + ' 张配图' : '无配图'}</small>
        {post && <small>{manual ? '手动登记于' : '模拟发布于'} {beijing.format(new Date(post.created_at))} · 北京时间</small>}
      </div>
    </div>}
    {post?.note_url && !reading && !confirming && <div className="xhs-record">
      <div><strong>手动登记 · 未经平台核验</strong><small>{post.note_url}</small></div>
      <a className="button small" href={post.note_url} target="_blank" rel="noopener noreferrer">
        查看笔记<ExternalLink /></a>
    </div>}
    {confirming && <>
      <div className="pub-confirm"><ShieldCheck /><p>{manual ?
        '将撤销本机登记并清除这条记录的链接和单篇数据，保留稿件与审核记录。此操作不会删除小红书上的笔记。' : post ?
        '移回队列会清除这次模拟的单篇数据，包括未保存的修改。原稿和审核记录会保留。' :
        '请核对平台、账号和版本。确认后将移入发布记录，不会登录平台或发送内容。'}</p></div>
      <div className="pub-actions">
        <button className="button small" disabled={busy} onClick={() => confirm(false)}>取消</button>
        <button className="button small primary" disabled={busy} onClick={submit}>
          <Check />{post ? '移回队列' : '确认模拟发布'}
        </button>
      </div>
    </>}
    {!confirming && (!post || reading) && <Preview product={product} item={item} busy={busy}
      assistant={!post && item.channel === '小红书' ? {
        target, setDirty, reviewDraft: () => open(item.id),
        register: (url, checked) => target ?
          change(() => publishing.manual(product, item, target, url, checked), 'records',
            '已在本机登记笔记链接。发布状态由你确认，未经平台核验。') :
          Promise.resolve('请先选择小红书账号。'),
      } : undefined}
      confirm={target && !post ? () => confirm(true) : undefined} done={post ? () => read(false) : undefined} />}
    {post && <div className="pub-report" hidden={reading || confirming}>
      <PostMetrics post={post} busy={busy} setDirty={setDirty}
        save={values => change(() => publishing.metrics(product, post, values), 'records', manual ? '已保存单篇数据。' : '已保存单篇模拟数据。')}
        read={() => read(true)} undo={item.current ? () => confirm(true) : undefined} />
    </div>}
    {adding && platform && <AccountForm product={product} initial={platform} fixedChannel
      close={() => add(false)} done={data => {
        const active = data.accounts.filter(a => !a.archived)
        const created = active.find(a => a.channel === item.channel && !destinations.some(d => a.id === d.id))
        choose(created?.id)
        added(active)
        add(false)
      }} />}
  </>
}
