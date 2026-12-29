import { useLayoutEffect, useRef } from 'react'
import { ChevronLeft, ChevronRight, Images, LoaderCircle, Trash2 } from 'lucide-react'

type Props = {
  images: (Blob | undefined)[]
  offset: number
  current: number
  drawing?: number
  select: (index: number) => void
  remove?: () => void
}

export function PreviewImage({ file, alt }: { file: Blob; alt: string }) {
  const ref = useRef<HTMLImageElement>(null)
  useLayoutEffect(() => {
    const url = URL.createObjectURL(file)
    ref.current!.src = url
    return () => URL.revokeObjectURL(url)
  }, [file])
  return <img ref={ref} alt={alt} />
}

export function BatchPreview({ images, offset, current, drawing, select, remove }: Props) {
  const photo = images[current]
  const position = offset + current + 1
  const label = position === 1 ? '封面' : '第 ' + position + ' 张'
  return <section className="batch-preview" aria-label="整组配图预览">
    <div className="writing-row">
      <strong>{images.length ? label + ' · 预览' : '配图预览'}</strong>
      <div className="batch-pager">
        <button className="icon" aria-label="上一张预览" disabled={current === 0}
          onClick={() => select(current - 1)}><ChevronLeft /></button>
        <small>{images.length ? current + 1 : 0} / {images.length}</small>
        <button className="icon" aria-label="下一张预览" disabled={current >= images.length - 1}
          onClick={() => select(current + 1)}><ChevronRight /></button>
      </div>
    </div>
    <div className="batch-stage">
      {drawing === current ? <div><LoaderCircle className="spin" />正在生成第 {position} 张…</div> :
        photo ? <PreviewImage file={photo} alt={'第 ' + position + ' 张预览'} /> :
          <div><Images />{images.length ? '生成后在这里核对画面' : '选择图片后在这里预览'}</div>}
    </div>
    {!!images.length && <div className="batch-strip">
      {images.map((image, index) => <button key={index} aria-pressed={index === current}
        aria-label={'预览第 ' + (offset + index + 1) + ' 张'} onClick={() => select(index)}>
        {drawing === index ? <LoaderCircle className="spin" /> :
          image ? <PreviewImage file={image} alt="" /> : offset + index + 1}
      </button>)}
    </div>}
    {photo instanceof File && <div className="writing-row">
      <small>{photo.name}</small>
      <button className="button small" disabled={!remove} onClick={remove}><Trash2 />移除此图</button>
    </div>}
  </section>
}
