import { useState } from 'react'
import { Check, ChevronDown, LayoutTemplate, Palette } from 'lucide-react'
import { arrange, brandProblem, palettes, sameBrand, snapshot, templateFor, type Brand, type BrandSettings } from './brand'
import type { PlanPage } from './planApi'

type Props = {
  busy: boolean
  brand: Brand
  defaults: BrandSettings
  pages: PlanPage[]
  update: (brand: Brand) => void
  save: () => void
  arrangeAll: () => void
}

export function BrandBar({ busy, brand, defaults, pages, update, save, arrangeAll }: Props) {
  const [expanded, toggle] = useState(false)
  const inherited = sameBrand(brand, defaults)
  const classic = pages.every(p => p.variant === 'classic')
  return <section className="brand-bar" aria-label="品牌视觉">
    <div className="brand-summary">
      <button className="brand-toggle" aria-expanded={expanded} aria-label="品牌设置" onClick={() => toggle(!expanded)}>
        <Palette />品牌设置<ChevronDown />
      </button>
      <strong className="truncate">{brand.name || '隐藏品牌名'}</strong>
      <small>{palettes[brand.palette].label} · {brand.font === 'serif' ? '宋体' : '黑体'}</small>
      <small className="brand-status" role="status">{classic ? '经典版式不显示品牌' :
        inherited ? '与项目默认一致' : '仅当前方案'}</small>
      <button className="button small" disabled={busy} title="按顺序重新选择版式，保留文案和已填要点"
        onClick={() => {
          const next = arrange(pages)
          if (classic || !pages.some((p, i) => templateFor(p, i, pages.length) !== templateFor(next[i], i, pages.length)) ||
            window.confirm('重新安排整组版式？将保留你填写的文案和要点。')) arrangeAll()
        }}><LayoutTemplate />整组智能排版</button>
    </div>
    {expanded && <div className="brand-options">
      <label>品牌名称
        <input placeholder="留空隐藏，最多 16 字" value={brand.name} disabled={busy}
          onChange={e => update({ ...brand, name: e.target.value })} />
      </label>
      <label>主字体
        <select aria-label="主字体" disabled={busy} value={brand.font}
          onChange={e => update({ ...brand, font: e.target.value as Brand['font'] })}>
          <option value="sans">简洁黑体</option><option value="serif">书刊宋体</option>
        </select>
      </label>
      <div className="brand-colors" role="group" aria-label="品牌配色">
        {(Object.keys(palettes) as Brand['palette'][]).map(key => {
          const colors = palettes[key]
          return <button key={key} aria-pressed={brand.palette === key} disabled={busy}
            onClick={() => update({ ...brand, palette: key })}>
            <span style={{ backgroundColor: colors.ink, borderColor: colors.accent }}>
              {brand.palette === key && <Check />}
            </span>{colors.label}
          </button>
        })}
      </div>
      <div className="brand-save">
        <small>只影响本机排版。设为项目默认后，新方案沿用这套样式，旧稿保持原样。</small>
        <button className="setup-link" disabled={busy || inherited} onClick={() => update(snapshot(defaults))}>
          使用项目默认</button>
        <button className="button small" disabled={busy || inherited || !!brandProblem(brand)} onClick={save}>
          {inherited && defaults.version ? '已设为项目默认' : '设为项目默认'}</button>
      </div>
    </div>}
  </section>
}
