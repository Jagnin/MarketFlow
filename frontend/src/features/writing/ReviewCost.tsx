import { useRef, useState } from 'react'
import { LoaderCircle, ShieldCheck } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { dataFolder, desktop } from '../onboarding/desktop'
import { active, type Job } from '../jobs/api'
import { writing, yuan, type Desk, type Preview } from './api'

export function BudgetNote({ budget }: { budget: Desk['budget'] }) {
  return <div className="budget-note">
    <span>今日 {yuan(budget.today)} / {yuan(budget.daily_limit)}</span>
    <span>本月 {yuan(budget.month)} / {yuan(budget.monthly_limit)}</span>
    {budget.held > 0 && <span>含本月待核对预留 {yuan(budget.held)}，不代表已扣费</span>}
  </div>
}

type SetupProps = { close: () => void; product: number; desk: Desk; refresh: (next: Desk) => void }

export function SetupGuide({ close, product, desk, refresh }: SetupProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [model, setModel] = useState('')

  const deepseek = desk.enabled && (!desk.provider || desk.provider.id === 'deepseek')

  async function run(action: 'check' | 'refresh') {
    if (busy || (action === 'check' && !deepseek)) return
    setError('')
    setBusy(true)
    try {
      if (action === 'refresh') refresh(await writing.desk(product))
      else setModel((await writing.checkKey(product)).model)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return <Dialog title="写稿模型配置与验证" close={close} busy={busy}>
    <ol className="guide">
      {desktop ? <li>在 <code>{dataFolder}\.env</code> 填写模型配置。密钥只保存在本机。</li> :
        <li>参考项目目录的 <code>.env.example</code>，在本机 <code>.env</code> 填写模型配置。密钥只保存在本机。</li>}
      <li>在新标签页打开<a className="setup-link" href="#settings" target="_blank" rel="noopener noreferrer">系统设置</a>，
        选择写稿模型，核对地址与费率。需要测试连接时，请手动确认查询模型列表。</li>
      <li>保存后回到这里，点击「重新读取模型」。已填写的主题和选段将保留。</li>
    </ol>
    <div className="review-cost">
      {deepseek && <p className="form-hint">点击「查询模型列表」会用本机密钥向 api.deepseek.com 验证一次。不发送选题或项目资料，不生成文稿。</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {model && <p role="status">验证通过，官方模型列表中包含 {model}。写稿仍需单独确认费用。</p>}
      <div className="form-actions">
        <button className="button" disabled={busy} onClick={close}>知道了</button>
        {deepseek && !model && <button className="button" onClick={() => run('check')} disabled={busy}>查询模型列表</button>}
        <button className="button primary" onClick={() => run('refresh')} disabled={busy}>{busy ? '处理中…' : '重新读取模型'}</button>
      </div>
    </div>
  </Dialog>
}

type Props = {
  planning?: boolean; intelligence?: boolean; briefing?: boolean; preview: Preview; busy: boolean; close: () => void; confirm: () => void
  job?: Job; background: () => void
}

export function ReviewCost({ planning, intelligence, briefing, preview, busy, close, confirm, job, background }: Props) {
  const [agreed, setAgreed] = useState(false)
  const submitted = useRef(false)
  const prompts = [preview.messages, ...(preview.additional ?? [])]
  const shared = prompts.every(messages => messages[0].content === preview.messages[0].content)
  const pending = job && active(job)
  // The ticket's destination is authoritative, even if another tab changed the workspace.
  const provider = preview.provider
  const local = provider?.local ?? false
  const name = provider?.name ?? 'DeepSeek'
  const task = briefing ? '生成简报' : intelligence ? '生成选题' : planning ? '策划' : '生成'
  const action = (local ? '确认本机' : '确认付费') + task
  const requirement = briefing ? '简报要求' : intelligence ? '选题要求' : planning ? '图文策划要求' : '共同的系统写作要求'

  function approve() {
    if (!agreed || busy || submitted.current) return
    submitted.current = true
    confirm()
  }

  return <Dialog title={'确认发给 ' + name + ' 的内容'} close={close} busy={busy}>
    <div className="review-cost">
      <div className="writing-row">
        <strong>{preview.model}</strong>
        <span className="pill">{local ? '本机推理' : '本次预留'} {yuan(preview.estimate_micro)}</span>
      </div>
      <div className="model-target">
        <strong>{local ? '本机接收地址' : '外发接收地址'}</strong>
        <code>{provider?.destination ?? 'https://api.deepseek.com'}</code>
        {local ? <small>MarketFlow 按零元记录。请确认本机服务不会将资料转发至其他地址。</small>
          : provider && <small>每百万 token 输入 ¥{provider.input_rate} · 输出 ¥{provider.output_rate}</small>}
      </div>
      <p className="muted">共 {prompts.length} 次独立调用，每次最多输出 {preview.max_tokens} token。遇到错误会停止。确认有效期 5 分钟。
        {!local && '费用按配置费率估算，实际扣费以服务商账单为准。'}</p>
      {!local && <BudgetNote budget={preview.budget} />}
      {shared && <details><summary>{requirement}</summary><pre>{preview.messages[0].content}</pre></details>}
      {prompts.map((messages, i) => <details open key={i}>
        <summary>第 {i + 1} 次发送的数据</summary>
        {preview.prompt_labels?.[i] && <small>{preview.prompt_labels[i]}</small>}
        {!shared && <details><summary>本次系统写作要求</summary><pre>{messages[0].content}</pre></details>}
        <pre>{messages[1].content}</pre>
      </details>)}
      {planning && <p className="form-hint">策划成功后会替换窗口里的逐页内容，并清空未采用的图片预览。再次保存或采用时才会更新本机方案。</p>}
      <label className="consent">
        <input type="checkbox" checked={agreed} onChange={e => setAgreed(e.target.checked)} disabled={busy} />
        我已核对接收地址和内容，允许这 {prompts.length} 次{local ? '本机调用' : '外发和按量计费'}。
      </label>
      {pending && <p className="form-hint" role="status">
        任务 #{job.id} · {job.message} · {job.completed} / {job.total}。
        {planning ? '转入后台后可在「任务中心」查看建议，当前方案不会自动替换。' : '离开后任务会继续运行。'}
      </p>}
      <div className="form-actions">
        {pending ? <button className="button" onClick={background}>
          {planning ? '转入后台' : '转到任务中心'}
        </button> : <button className="button" disabled={busy} onClick={close}>取消</button>}
        <button className="button primary" disabled={!agreed || busy} onClick={approve}>
          {busy ? <><LoaderCircle className="spin" />正在{task === '生成' ? '写稿' : task}…</> : <><ShieldCheck />{action}{prompts.length > 1 ? ' ' + prompts.length + ' 份' : ''}</>}
        </button>
      </div>
    </div>
  </Dialog>
}
