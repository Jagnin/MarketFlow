import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Check, ImagePlus, RotateCcw, Trash2 } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import { defaults, preparePhoto, presets, readBackground, saveBackground, type Background, type Preset } from './background'

function usePhotoUrl(photo?: Blob) {
  const [url, setUrl] = useState<string>()
  useLayoutEffect(() => {
    if (!photo) {
      setUrl(undefined)
      return
    }
    const next = URL.createObjectURL(photo)
    setUrl(next)
    return () => URL.revokeObjectURL(next)
  }, [photo])
  return url
}

export function useBackground() {
  const [saved, setSaved] = useState(defaults)
  const [draft, preview] = useState<Background>()
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const selection = draft ?? saved
  const url = usePhotoUrl(selection.photo)

  useEffect(() => {
    let active = true
    readBackground().then(value => {
      if (active) setSaved(value)
    }).catch(() => {
      if (active) setError('无法读取浏览器中的背景，已使用默认背景。')
    }).finally(() => {
      if (active) setLoaded(true)
    })
    return () => { active = false }
  }, [])

  function change(value?: Background) {
    setError('')
    preview(value)
  }

  async function chooseFile(file: File) {
    setBusy(true)
    setError('')
    try {
      const photo = await preparePhoto(file)
      change({ name: 'custom', photo, strength: selection.strength || defaults.strength })
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '无法处理图片，请重试。')
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    setBusy(true)
    try {
      await saveBackground(selection)
      setSaved(selection)
      change()
    } catch {
      setError('背景未保存。请检查浏览器是否允许本地存储，或清理空间后重试。')
    } finally {
      setBusy(false)
    }
  }

  return {
    name: selection.name, loaded, open: () => preview(saved),
    layer: <div className="wallpaper" aria-hidden="true" data-surface={selection.name}
      style={{ opacity: selection.strength / 100 }}>
      {selection.name === 'custom' && url && <img alt="" src={url} />}
    </div>,
    picker: draft && <Dialog title="更换背景" busy={busy} close={() => change()}>
      <BackgroundOptions value={selection} url={url} busy={busy} change={change} chooseFile={chooseFile} />
      {error && <p role="alert" className="error">{error}</p>}
      <div className="form-actions wall-actions">
        <button className="wall-reset" disabled={busy} onClick={() => change(defaults)}><RotateCcw />恢复默认</button>
        <button className="button" disabled={busy} onClick={() => change()}>取消</button>
        <button className="button primary" disabled={busy} onClick={save}>{busy ? '处理中…' : '保存背景'}</button>
      </div>
    </Dialog>,
  }
}

type Options = {
  value: Background
  url?: string
  busy: boolean
  change: (value: Background) => void
  chooseFile: (file: File) => void
}

function BackgroundOptions({ value, url, busy, change, chooseFile }: Options) {
  const fileInput = useRef<HTMLInputElement>(null)
  const select = (name: Background['name']) => change({ ...value, name, strength: value.strength || defaults.strength })
  return <div className="wall-editor">
    <div className="wall-options" role="group" aria-label="内置背景">
      {(Object.keys(presets) as Preset[]).map(name =>
        <button key={name} aria-pressed={name === value.name} disabled={busy} onClick={() => select(name)}>
          <span data-surface={name}>{value.name === name && <Check />}</span>{presets[name]}
        </button>)}
    </div>
    <input type="file" ref={fileInput} hidden aria-label="选择本机图片" accept="image/jpeg,image/png,image/webp"
      disabled={busy} onChange={event => {
        const file = event.target.files?.[0]
        event.target.value = ''
        if (file) chooseFile(file)
      }} />
    {value.photo ? <div className="photo-row">
      <button disabled={busy} aria-pressed={value.name === 'custom'} onClick={() => select('custom')}>
        <img alt="" src={url} />本机图片
      </button>
      <button className="button small" disabled={busy} onClick={() => fileInput.current?.click()}>换一张</button>
      <button className="icon" disabled={busy} aria-label="移除图片" title="移除图片" onClick={() =>
        change(value.name === 'custom' ? defaults : { ...value, photo: undefined })}><Trash2 /></button>
    </div> : <button className="photo-pick" disabled={busy} onClick={() => fileInput.current?.click()}>
      <ImagePlus />选择本机图片<small>JPG / PNG / WebP，最大 10 MiB</small>
    </button>}
    <label className="wall-strength">背景浓度
      <input type="range" aria-label="背景浓度" aria-valuetext={value.strength + '%'}
        min="0" max="100" step="5" disabled={busy} value={value.strength}
        onChange={event => change({ ...value, strength: event.target.valueAsNumber })} />
      <span>{value.strength}%</span>
    </label>
    <p>背景只保存在此浏览器，图片不会上传。恢复默认并保存后，会清除已存的图片。</p>
  </div>
}
