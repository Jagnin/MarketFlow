import { useCallback } from 'react'
import { Settings2 } from 'lucide-react'
import type { Product } from '../../shared/api'
import { AsyncView } from '../../shared/AsyncView'
import { projects } from './api'
import '../../styles/project-summary.css'

export function ProjectSummary({ product, configure }: { product: Product; configure: () => void }) {
  const load = useCallback((signal: AbortSignal) => projects.get(product.id, signal), [product])
  return <AsyncView load={load} fallback={(_, retry) =>
    <div className="project-summary panel" role="alert">项目设置读取失败，仍可查看资料。
      <button className="button small" onClick={retry}>重试</button>
    </div>
  }>{profile => <section className="project-summary panel" aria-label="项目概况">
    <div>
      <div className="project-identity">
        <strong>{profile.name}</strong><span className="pill">{profile.scene}</span>
        {profile.revision > 0 && <small>{[profile.language, ...profile.channels].join(' · ')}</small>}
      </div>
      <p>{profile.goal || (profile.revision ? '可在项目设置中补充运营目标。' : '设置运营场景，让写稿和排期自动带入项目默认值。')}</p>
    </div>
    <button className="button small" onClick={configure}><Settings2 />配置项目</button>
  </section>}</AsyncView>
}
