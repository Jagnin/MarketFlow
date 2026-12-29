import { Check, Info, WandSparkles } from 'lucide-react'
import { channels } from '../review/api'
import { scenes, type Preferences, type Scene } from './api'
import { presets } from './presets'
import '../../styles/project-fields.css'

type Props = {
  value: Preferences
  change: (next: Preferences) => void
  busy: boolean
}

export function ProjectFields({ value, change, busy }: Props) {
  const selected = value.channels
  const suggestion = value.scene === '自定义项目' ? undefined : presets[value.scene]

  function update(patch: Partial<Preferences>) {
    change({ ...value, ...patch })
  }

  function applySuggestion() {
    if (!suggestion || busy) return
    const filled = value.goal || value.audience || value.tone || value.preference || selected.length
    if (filled && !window.confirm('套用「' + value.scene + '」建议将替换运营目标、目标受众、表达语气、创作偏好和平台设置。保留当前内容语言，确定继续？')) return
    update({ ...suggestion, channels: [...suggestion.channels] })
  }

  function toggle(channel: string) {
    update({ channels: selected.includes(channel) ? selected.filter(c => c !== channel) : [...selected, channel] })
  }

  return <div className="project-fields">
    <div className="project-scene-row">
      <label>运营场景
        <select aria-label="运营场景" value={value.scene} disabled={busy} onChange={e => update({ scene: e.target.value as Scene })}>
          {scenes.map(scene => <option key={scene}>{scene}</option>)}
        </select>
      </label>
      <button type="button" className="button small" disabled={busy || !suggestion} onClick={applySuggestion}
        title={suggestion ? '将场景建议填入表单，仍可自行修改' : '自定义项目请直接填写偏好'}>
        <WandSparkles />套用场景建议
      </button>
      <label>内容语言
        <select aria-label="内容语言" value={value.language} disabled={busy}
          onChange={e => update({ language: e.target.value as Preferences['language'] })}>
          <option>中文</option><option>英文</option><option>中英双语</option>
        </select>
      </label>
    </div>
    <label>运营目标
      <input value={value.goal} maxLength={120} disabled={busy} placeholder="例如，帮助新用户完成第一次操作"
        onChange={e => update({ goal: e.target.value })} />
    </label>
    <div className="project-audience-row">
      <label>目标受众
        <input value={value.audience} maxLength={60} disabled={busy} placeholder="主要写给谁看"
          onChange={e => update({ audience: e.target.value })} />
      </label>
      <label>表达语气
        <input value={value.tone} maxLength={60} disabled={busy} placeholder="例如，自然亲切，少用术语"
          onChange={e => update({ tone: e.target.value })} />
      </label>
    </div>
    <div className="project-channel-row">
      <div role="group" aria-label="主要平台">
        主要平台 <small>可多选</small>
        <div className="project-channel-choices">
          {channels.map(channel => <button key={channel} type="button" aria-pressed={selected.includes(channel)}
            onClick={() => toggle(channel)} disabled={busy}>
            {selected.includes(channel) && <Check />}{channel}
          </button>)}
        </div>
      </div>
      <label>首选平台
        <select aria-label="首选平台" value={selected[0] ?? ''} disabled={busy || !selected.length}
          onChange={e => update({ channels: [e.target.value, ...selected.filter(c => c !== e.target.value)] })}>
          {!selected.length && <option value="">未选择</option>}
          {selected.map(channel => <option key={channel}>{channel}</option>)}
        </select>
      </label>
    </div>
    <label>创作偏好 <small>{value.preference.length} / 400</small>
      <textarea aria-label="创作偏好" rows={3} value={value.preference} maxLength={400} disabled={busy}
        placeholder="可填写常用结构、希望保留的细节和应避免的表达。请勿输入密钥或私人信息。"
        onChange={e => update({ preference: e.target.value })} />
    </label>
    <p className="form-hint"><Info />写稿会自动带入目标受众和首选平台，排期也会使用首选平台。其他偏好仅在你主动勾选并确认请求后才会发送给写稿模型。本地模板不会翻译文案。</p>
  </div>
}
