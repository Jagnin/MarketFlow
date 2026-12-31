import { useEffect, useState } from 'react'
import { ArrowLeft, CheckCircle2, LoaderCircle, Plus, RefreshCw } from 'lucide-react'
import { FeedForm } from './FeedForm'
import { FeedInbox } from './FeedInbox'
import { FeedSources } from './FeedSources'
import { feeds, pageSize, type Feed, type Filter, type Inbox } from './feedsApi'

type Props = {
  product: number
  guard: (value: boolean) => void
  back: () => void
  backLabel?: string
}

const initial: Filter = { state: 'pending', offset: 0 }

export function Feeds({ product, guard, back, backLabel = '返回情报库' }: Props) {
  const [filter, setFilter] = useState(initial)
  const [data, update] = useState<Inbox>()
  const [loading, load] = useState(true)
  const [writing, wait] = useState(false)
  const [collecting, sync] = useState<number>()
  const [dialog, edit] = useState<Feed | 'add'>()
  const [error, fail] = useState('')
  const [notice, notify] = useState('')
  const busy = writing || loading
  const guarded = writing || !!dialog

  useEffect(() => {
    if (!guarded) return
    const leave = (event: BeforeUnloadEvent) => event.preventDefault()
    guard(true)
    window.addEventListener('beforeunload', leave)
    return () => { guard(false); window.removeEventListener('beforeunload', leave) }
  }, [guarded, guard])

  useEffect(() => {
    if (writing || dialog) return
    const controller = new AbortController()
    const { signal } = controller
    let timer: number
    async function read() {
      try {
        const result = await feeds.list(product, filter, signal)
        if (signal.aborted) return
        if (filter.offset && result.total <= filter.offset) {
          const offset = Math.floor(Math.max(result.total - 1, 0) / pageSize) * pageSize
          setFilter({ ...filter, offset })
          return
        }
        update(result)
        if (result.feeds.some(f => f.fetching)) timer = window.setTimeout(read, 2500)
        else if (result.feeds.some(f => f.next_at)) timer = window.setTimeout(read, 60000)
      } catch (err) {
        if (signal.aborted) return
        fail((err as Error).message)
        update(undefined)
      }
      load(false)
    }
    read()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [product, filter, writing, dialog])

  function reset() {
    fail('')
    notify('')
  }

  function change(next: Filter) {
    reset()
    load(true)
    setFilter({ ...next })
  }

  async function submit(send: () => Promise<unknown>, message: string, next = filter, feedId?: number) {
    if (busy) return
    reset()
    wait(true)
    sync(feedId)
    try {
      await send()
      notify(message)
      edit(undefined)
      setFilter({ ...next })
      load(true)
    } catch (err) {
      fail((err as Error).message)
      if (!dialog) {
        setFilter({ ...filter })
        load(true)
      }
    } finally {
      wait(false)
      sync(undefined)
    }
  }

  function remove(feed: Feed) {
    if (window.confirm('确定删除「' + feed.name + '」及该源的全部收件箱条目？已入库的情报和选题会保留。此操作无法撤销。')) {
      submit(() => feeds.remove(product, feed), '已删除订阅和对应收件箱条目。', initial)
    }
  }

  return <>
    <div className="page-heading">
      <div><h1>RSS 订阅</h1><p>按来源收集公开资讯，核对后再加入项目情报库。</p></div>
      <div className="intel-actions">
        <button className="icon" disabled={busy} onClick={() => change(filter)}
          title="刷新订阅与收件箱" aria-label="刷新订阅与收件箱"><RefreshCw className={loading ? 'spin' : ''} /></button>
        <button className="button" disabled={writing} onClick={back}><ArrowLeft />{backLabel}</button>
        <button className="button primary" disabled={busy || !data || data.feeds.length >= 20}
          onClick={() => { reset(); edit('add') }}><Plus />添加订阅</button>
      </div>
    </div>
    {error && !dialog && <p role="alert" className="error feed-message">{error}</p>}
    {notice && <p role="status" className="intel-note feed-message"><CheckCircle2 />{notice}</p>}
    {!data ? <div className="empty">
      {loading ? <LoaderCircle className="spin" /> :
        <button className="button" onClick={() => change(initial)}>重新读取全部订阅</button>}
    </div> : <div className="intel-columns">
      <FeedSources sources={data.feeds} busy={busy} collecting={collecting} remove={remove}
        edit={feed => { reset(); edit(feed) }}
        collect={feed => submit(() => feeds.collect(product, feed), '采集完成，新增条目可在待筛选中查看。',
          { ...initial, feed_id: feed.id }, feed.id)}
        toggle={feed => submit(() => feeds.update(product, feed, feed, !feed.paused),
          feed.paused ? '已恢复订阅。' : '订阅已暂停，已采集的条目仍可查看。')} />
      <FeedInbox data={data} busy={busy} filter={filter} change={change}
        move={(item, state, category) => submit(() => feeds.move(product, item, state, category), {
          pending: '已恢复到待筛选。', dismissed: '已忽略，可随时恢复。', saved: '已加入情报库，返回后可选用这条线索。',
        }[state])} />
    </div>}
    {dialog && <FeedForm feed={dialog === 'add' ? undefined : dialog} busy={writing} error={error}
      close={() => { reset(); edit(undefined) }}
      save={input => dialog === 'add'
        ? submit(() => feeds.add(product, input), '订阅已保存。点击「立即采集」即可获取最新条目。', initial)
        : submit(() => feeds.update(product, dialog, input), '订阅设置已更新。')} />}
  </>
}
