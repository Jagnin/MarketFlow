import { Check } from 'lucide-react'
import { coverUrl } from './coverApi'

type Props = {
  product: number
  id: number
  revision: number
  count: number
  selected: number
  choose: (position: number) => void
  checked?: number[]
  disabled?: boolean
}

export function imageName(position: number) {
  return position === 1 ? '封面' : '第 ' + position + ' 张'
}

export function ImageStrip({ product, id, revision, count, selected, choose, checked, disabled }: Props) {
  return <div className="image-strip" role="group" aria-label="按顺序选择配图">
    {Array.from({ length: count }, (_, i) => i + 1).map(n =>
      <button key={n} aria-label={'选择第 ' + n + ' 张'} aria-pressed={n === selected} disabled={disabled}
        onClick={() => choose(n)}>
        <img src={coverUrl(product, id, revision, n)} alt="" />
        <span>{n === 1 ? '封面' : n}</span>
        {checked?.includes(n) && <Check aria-label="已核对" />}
      </button>)}
  </div>
}
