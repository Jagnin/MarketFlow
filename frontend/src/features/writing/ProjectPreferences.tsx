import { useEffect, useState } from 'react'
import type { Product } from '../../shared/api'
import { projects, type Profile } from '../projects/api'

// The parent replaces the Product object after a save. Refresh only the settings,
// so even a failed read or a stale preview doesn't discard the writer's input.
export function useWritingProfile(product: Product, loaded: Profile) {
  const [original] = useState(product)
  const [profile, setProfile] = useState(loaded)
  const [reload, refresh] = useState(0)
  const [profileError, warn] = useState(false)
  const [optIn, setOptIn] = useState<number>()

  useEffect(() => {
    if (original === product && !reload) return
    const controller = new AbortController()
    setOptIn(undefined)
    projects.get(product.id, controller.signal).then(next => {
      if (controller.signal.aborted) return
      setProfile(next)
      warn(false)
    }).catch(() => { if (!controller.signal.aborted) warn(true) })
    return () => controller.abort()
  }, [original, product, reload])

  function refreshProfile() { refresh(n => n + 1) }
  return { profile, profileError, refreshProfile, optIn: profileError ? undefined : optIn, setOptIn }
}

type Props = { profile: Profile; busy: boolean; optIn?: number; setOptIn: (revision?: number) => void }

export function ProjectPreferences({ profile, busy, optIn, setOptIn }: Props) {
  if (!profile.revision) return null
  const enabled = optIn === profile.revision
  const extra = [profile.goal, profile.tone, profile.preference].filter(Boolean).join(' · ')
  return <div className="writing-preferences">
    <label className="consent"><input type="checkbox" checked={enabled} disabled={busy}
      onChange={event => setOptIn(event.target.checked ? profile.revision : undefined)} />
      本次写稿使用项目偏好</label>
    <small>{profile.scene} · {profile.language} · v{profile.revision}</small>
    {enabled && extra && <p>{extra}</p>}
    <small>勾选后，预览会加入场景、目标、语气、内容语言和创作偏好。项目名、当前读者和目标平台始终包含在请求中。</small>
  </div>
}
