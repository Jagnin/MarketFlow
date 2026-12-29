import { Plus, X } from 'lucide-react'
import { channels } from '../review/api'
import type { Target } from './api'

type Props = { list: Target[]; preferred?: string[]; update: (list: Target[]) => void }

export function targetFor(channel: string): Target {
  return { channel, kind: channel === '微信公众号' ? '短文' : '短帖' }
}

export function Targets({ list, preferred = [], update }: Props) {
  const missing = preferred.filter(c => !list.some(t => t.channel === c))
  function add() {
    const name = channels.find(channel => !list.some(t => t.channel === channel))!
    update([...list, targetFor(name)])
  }

  function replace(index: number, change: Partial<Target>) {
    update(list.map((item, i) => i === index ? { ...item, ...change } : item))
  }

  return <div className="targets">
    {list.map(({ channel, kind }, i) => <div className="writing-pair" key={i}>
      <label>{i === 0 && '目标平台'}
        <select aria-label={i === 0 ? '目标平台' : '目标平台 ' + (i + 1)} value={channel}
          onChange={e => replace(i, { channel: e.target.value })}>
          {channels.map(name => <option key={name}>{name}</option>)}
        </select>
      </label>
      <label>{i === 0 && '稿件类型'}
        <select aria-label={i === 0 ? '稿件类型' : '稿件类型 ' + (i + 1)} value={kind}
          onChange={e => replace(i, { kind: e.target.value as Target['kind'] })}>
          <option>短帖</option><option>短文</option>
        </select>
      </label>
      {list.length > 1 && <button type="button" className="icon" aria-label={'移除第 ' + (i + 1) + ' 份'} onClick={() => update(list.filter((_, n) => n !== i))}><X /></button>}
    </div>)}
    <div className="writing-row">
      {list.length < 6 && <button type="button" className="button small" onClick={add}><Plus />添加平台</button>}
      {missing.length > 0 && missing.length + list.length <= 6
        ? <button type="button" className="setup-link" title={missing.join('、')}
          onClick={() => update([...list, ...missing.map(targetFor)])}>补齐项目平台（+{missing.length}）</button>
        : list.length === 1 && !preferred.length ? <button type="button" className="setup-link" onClick={() => update([
        { channel: '小红书', kind: '短帖' }, { channel: '微信公众号', kind: '短文' },
      ])}>小红书短帖 + 公众号短文</button> : <small>同题 {list.length} 份 · 分别审核</small>}
    </div>
  </div>
}
