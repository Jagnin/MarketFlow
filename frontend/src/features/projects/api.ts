import { request, type Product } from '../../shared/api'

export const scenes = [
  '软件与互联网产品', '个人自媒体', '电商与商品推广', '本地生活与实体门店',
  '教育与知识分享', '企业品牌', '社团与组织', '自定义项目',
] as const

export type Scene = typeof scenes[number]
export type Preferences = {
  scene: Scene
  goal: string
  audience: string
  tone: string
  language: '中文' | '英文' | '中英双语'
  channels: string[]
  preference: string
}
export type Profile = Preferences & { name: string; revision: number }

const headers = { 'Content-Type': 'application/json' }
export const projects = {
  get: (id: number, signal?: AbortSignal) => request<Profile>('/' + id + '/profile', { signal }),
  create: (name: string, profile: Preferences) =>
    request<Product>('', { method: 'POST', headers, body: JSON.stringify({ name, profile }) }),
  update: (id: number, profile: Profile) => request<Profile>('/' + id + '/profile', {
    method: 'PUT', headers, body: JSON.stringify(profile),
  }),
}
