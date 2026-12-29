import { useState } from 'react'
import { LoaderCircle, ShieldCheck } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { writing, yuan, type Desk, type Preview } from './api'

export function BudgetNote({ budget }: { budget: Desk['budget'] }) {
  return <div className="budget-note">
    <span>今日 {yuan(budget.today)} / {yuan(budget.daily_limit)}</span>
    <span>本月 {yuan(budget.month)} / {yuan(budget.monthly_limit)}</span>
    {budget.held > 0 && <span>含本月待核对预留 {yuan(budget.held)}，不代表已扣费</span>}
  </div>
}

export function SetupGuide({ close, product }: { close: () => void; product: number }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [model, setModel] = useState('')

  async function check() {
    if (busy) return
    setError('')
    setBusy(true)
    try {
      setModel((await writing.checkKey(product)).model)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return <Dialog title="DeepSeek 配置与验证" close={close} busy={busy}>
    <ol className="guide">
      <li>在项目根目录找到 <code>.env.example</code>，复制为 <code>.env</code>。已有配置时直接编辑原文件。</li>
      <li>将 <code>MARKETFLOW_GENERATOR</code> 的值改为 <code>deepseek</code>，在 <code>DEEPSEEK_API_KEY=</code> 后填入你的官方密钥。只保存在本机。</li>
      <li>检查每日和每月预算。保存后刷新页面，重新打开「AI 写稿」。</li>
    </ol>
    <div className="review-cost">
      <p className="form-hint">点击「查询模型列表」会用本机密钥向 api.deepseek.com 验证一次。不发送选题或产品资料，不生成文稿。</p>
      {error && <p className="error" role="alert">{error}</p>}
      {model && <p role="status">验证通过，官方模型列表中包含 {model}。写稿仍需单独确认费用。</p>}
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>知道了</button>
        {!model && <button className="button primary" onClick={check} disabled={busy}>{busy ? '查询中…' : '查询模型列表'}</button>}
      </div>
    </div>
  </Dialog>
}

type Props = { planning?: boolean; preview: Preview; busy: boolean; close: () => void; confirm: () => void }

export function ReviewCost({ planning, preview, busy, close, confirm }: Props) {
  const [agreed, setAgreed] = useState(false)
  const prompts = [preview.messages, ...(preview.additional ?? [])]
  return <Dialog title="确认发给 DeepSeek 的内容" close={close} busy={busy}>
    <div className="review-cost">
      <div className="writing-row">
        <strong>{preview.model}</strong>
        <span className="pill">本次预留 {yuan(preview.estimate_micro)}</span>
      </div>
      <p className="muted">共 {prompts.length} 次独立调用，每次最多输出 {preview.max_tokens} token。遇到错误会停止。按高峰未命中价估算，实际扣费以官方账单为准。确认有效期 5 分钟。</p>
      <BudgetNote budget={preview.budget} />
      <details><summary>{planning ? '图文策划要求' : '共同的系统写作要求'}</summary><pre>{preview.messages[0].content}</pre></details>
      {prompts.map((messages, i) => <details open key={i}>
        <summary>第 {i + 1} 次发送的数据</summary>
        <pre>{messages[1].content}</pre>
      </details>)}
      {planning && <p className="form-hint">策划成功后会替换窗口里的逐页内容，并清空未采用的图片预览。再次保存或采用时才会更新本机方案。</p>}
      <label className="consent">
        <input type="checkbox" checked={agreed} onChange={e => setAgreed(e.target.checked)} disabled={busy} />
        我已核对以上内容，允许这 {prompts.length} 次外发和按量计费。
      </label>
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>取消</button>
        <button className="button primary" disabled={!agreed || busy} onClick={confirm}>
          {busy ? <><LoaderCircle className="spin" />{planning ? '正在策划…' : '正在写稿…'}</> : <><ShieldCheck />{planning ? '确认付费策划' : '确认付费生成'}{prompts.length > 1 ? ' ' + prompts.length + ' 份' : ''}</>}
        </button>
      </div>
    </div>
  </Dialog>
}
