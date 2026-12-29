import { useCallback, useState } from 'react'
import { HardDrive, RotateCcw } from 'lucide-react'
import { AsyncView } from '../../shared/AsyncView'
import { Dialog } from '../../shared/Dialog'
import { prompts, type Scope, type Slot } from './api'

type ExampleProps = {
  product: number; scope: Scope; channel: string | null; content: string
  channels: string[]; close: () => void
}

export function Example({ product, scope, channel, content, channels, close }: ExampleProps) {
  const [target, setTarget] = useState(channel ?? '小红书')
  const load = useCallback((signal: AbortSignal) => prompts.example(product, scope, target, content, signal),
    [product, scope, target, content])
  return <Dialog title="离线预览" close={close}>
    <div className="prompt-example">
      <p className="form-hint"><HardDrive />使用编辑框中的内容和虚构的松页笔记样本，仅在本机拼装请求。不会保存、调用模型或产生费用。</p>
      {scope === 'writing' && <label>示例平台
        <select value={target} onChange={e => setTarget(e.target.value)}>
          {channels.map(c => <option key={c}>{c}</option>)}
        </select>
      </label>}
      <AsyncView key={target} load={load}>{messages => <>
        <strong>{scope === 'planning' ? '图文策划数据' : '写稿数据'} · {target}</strong>
        <pre>{messages[1].content}</pre>
        <details><summary>固定系统要求</summary><p>{messages[0].content}</p></details>
      </>}</AsyncView>
    </div>
  </Dialog>
}

type VersionProps = {
  slot: Slot; number: number; busy: boolean; close: () => void
  activate: (number: number) => void
}

export function VersionDialog({ slot, number, busy, close, activate }: VersionProps) {
  const versions = [...slot.versions, { number: 0, name: '内置规则', content: '只使用内置规则，不附加自定义内容。' }]
  const [first, setFirst] = useState(number)
  const [other, setOther] = useState(number === slot.active ? versions.find(v => v.number !== number)?.number : slot.active)
  const selected = versions.find(v => v.number === first)!
  return <Dialog title={other === undefined ? '内置规则' : '版本对比'} close={close} busy={busy}>
    <div className="prompt-diff">
      {[first, other].map((value, i) => value === undefined ? null : <div key={i}>
        <label>{i ? '对照版本' : '所选版本'}
          <select disabled={busy} value={value} onChange={e => {
            const next = Number(e.target.value)
            if (i) {
              if (first === next) setFirst(value)
              setOther(next)
            } else {
              if (other === next) setOther(value)
              setFirst(next)
            }
          }}>{versions.map(v => <option key={v.number} value={v.number}>
            {v.number ? 'v' + v.number + ' · ' : ''}{v.name}{v.number === slot.active ? '（生效中）' : ''}
          </option>)}</select>
        </label>
        <p>{versions.find(v => v.number === value)?.content}</p>
      </div>)}
    </div>
    <p className="muted">切换后，相关任务需要重新预览确认。已发出的请求和已有稿件保持原样。</p>
    <div className="form-actions">
      <button className="button" onClick={close} disabled={busy}>返回</button>
      {selected.number !== slot.active && <button className="button primary" onClick={() => activate(selected.number)} disabled={busy}>
        <RotateCcw />{selected.number ? '启用 v' + selected.number : '恢复内置规则'}
      </button>}
    </div>
  </Dialog>
}
