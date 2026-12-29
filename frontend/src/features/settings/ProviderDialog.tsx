import { useState } from 'react'
import { LoaderCircle, ShieldCheck } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { dataFolder, desktop } from '../onboarding/desktop'
import type { ProviderId, ProviderInfo } from '../providers/types'
import { system } from './api'

type ModelId = Exclude<ProviderId, 'mock'>
type Props = {
  id: ModelId
  name: string
  provider?: ProviderInfo
  version: string
  close: () => void
  onResult: (ok: boolean) => void
}

const variables: Record<ModelId, string[]> = {
  deepseek: ['DEEPSEEK_API_KEY'],
  kimi: ['KIMI_API_KEY', 'KIMI_MODEL', 'KIMI_INPUT_RATE', 'KIMI_OUTPUT_RATE'],
  compatible: ['COMPATIBLE_BASE_URL', 'COMPATIBLE_API_KEY', 'COMPATIBLE_MODEL',
    'COMPATIBLE_INPUT_RATE', 'COMPATIBLE_OUTPUT_RATE'],
  local: ['LOCAL_BASE_URL', 'LOCAL_MODEL'],
}

const directions: Record<ModelId, string> = {
  deepseek: '填写 DeepSeek 官方 API 密钥。请避免使用其他供应商的凭据。',
  kimi: '使用 https://api.moonshot.cn/v1 对应的 Kimi 密钥和模型名。',
  compatible: '使用可信的兼容服务，地址格式为 https://域名/v1。密钥仅供该服务使用。',
  local: '先启动本机兼容服务，地址格式为 http://127.0.0.1:端口/v1。使用无需密钥的模型服务。',
}

function Setup({ id }: { id: ModelId }) {
  return <div className="provider-setup">
    {desktop ? <p>用文本编辑器打开 <code>{dataFolder}\.env</code>。</p> :
      <p>用文本编辑器打开项目根目录的 <code>.env</code> 文件。</p>}
    <p>在 <code>MARKETFLOW_PROVIDERS</code> 加入 <code>{id}</code>，多项用英文逗号分隔。
      如需作为本机默认方式，可直接设置 <code>MARKETFLOW_GENERATOR={id}</code>。</p>
    <ul>{variables[id].map(key => <li key={key}><code>{key}</code></li>)}</ul>
    <p>{directions[id]}</p>
    {(id === 'kimi' || id === 'compatible') && <p>
      按服务商价格分别填写输入、输出费率，以每百万 tokens 的人民币金额计。请填正数，最多两位小数。
    </p>}
    <p>保存文件后点击「刷新设置」。密钥只保留在本机，切勿分享到聊天或提交到 Git。</p>
  </div>
}

export function ProviderDialog({ id, name, provider, version, close, onResult }: Props) {
  const [busy, wait] = useState(false)
  const [error, fail] = useState('')
  const [stale, markStale] = useState(false)
  const [found, success] = useState(false)

  async function check() {
    if (busy || !provider?.configured || stale || found) return
    wait(true)
    fail('')
    try {
      const result = await system.checkProvider(id, version)
      if (result.model !== provider.model) {
        onResult(false)
        markStale(true)
        fail('返回的模型名称与当前配置不符，请刷新设置后再试。')
        return
      }
      success(true)
      onResult(true)
    } catch (err) {
      onResult(false)
      markStale((err as { status?: number }).status === 409)
      fail((err as Error).message)
    } finally {
      wait(false)
    }
  }

  if (!provider?.configured) return <Dialog title={name + ' 配置说明'} close={close}>
    <Setup id={id} />
    <div className="form-actions">
      <button type="button" className="button" data-focus onClick={close}>知道了</button>
    </div>
  </Dialog>
  return <Dialog title={'查询 ' + name + ' 模型列表'} busy={busy} close={close}>
    <div className="settings-confirm provider-check">
      <div className="provider-endpoint">
        <strong>{provider.model}</strong>
        <code>GET {provider.destination}/models</code>
      </div>
      {found ? <p className="settings-ok" role="status"><ShieldCheck />列表中包含此模型，尚未验证实际生成能力。</p> : <>
        <p>{provider.local ? '确认后将向上方本机地址查询一次，不附带密钥。' :
          '确认后将使用本机保存的密钥向上方云端地址查询一次。请先确认地址可信，并核对服务商的计费规则。'}</p>
        <p className="muted">仅查询模型列表，不发送稿件和资料，不生成内容，也不会切换供应商。</p>
        {error && <p role="alert" className="error">{error}</p>}
      </>}
      <details><summary>本机配置说明</summary><Setup id={id} /></details>
      <div className="form-actions">
        <button type="button" className="button" disabled={busy} data-focus onClick={close}>
          {found || stale ? '关闭窗口' : '取消'}
        </button>
        {!found && !stale && <button type="button" className="button primary" disabled={busy} onClick={check}>
          {busy && <LoaderCircle className="spin" />}{busy ? '正在查询…' : '确认查询'}
        </button>}
      </div>
    </div>
  </Dialog>
}
