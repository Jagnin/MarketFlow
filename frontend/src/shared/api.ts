export type Product = { id: number; name: string; demo: boolean }
export type Version = {
  number: number
  title: string
  filename: string
  created_at: string
  source: string
  size: number
  sections: number
}

export type DocumentInfo = { id: number; name: string; versions: Version[] }
export type Block = { kind: string; text: string; line: number }
export type Snapshot = { markdown: string; blocks: Block[] }
export type Imported = { document_id: number; number: number }

// Point out possible caveats locally. Never add them to a paid prompt automatically.
export function limitation(text: string) {
  return /不支持|暂不|仅限|仅支持|不能|不提供|不允许|不得|不可用|上限|不适用/.test(text)
}

// Keep the first server session for this tab so an old editor cannot write to a restored DB.
let session: string | null = null

export async function apiResponse(path: string, options: RequestInit = {}): Promise<Response> {
  const response = await fetch('/api' + path, {
    ...options,
    headers: { 'X-MarketFlow': '1', ...(session && { 'X-MarketFlow-Session': session }), ...options.headers },
  }).catch(error => {
    if (error.name === 'AbortError') throw error
    throw new Error('无法连接本机服务，请检查 MarketFlow 是否仍在运行。')
  })
  session ??= response.headers.get('X-MarketFlow-Session')
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const message = typeof body?.detail === 'string' ? body.detail : '请求失败，请刷新后重试。'
    const header = response.headers.get('X-MarketFlow-Trace')
    const traceId = header && /^[0-9a-f]{16}$/.test(header) ? header : undefined
    const detail = traceId ? message + '（追踪号 ' + traceId + '）' : message
    throw Object.assign(new Error(detail), { status: response.status, traceId })
  }
  return response
}

export function responseFor(path: string, options?: RequestInit) {
  return apiResponse('/products' + path, options)
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  return (await responseFor(path, options)).json()
}

export const api = {
  products: (signal: AbortSignal) => request<Product[]>('', { signal }),
  documents: (id: number, signal: AbortSignal) =>
    request<DocumentInfo[]>('/' + id + '/documents', { signal }),
  snapshot: (product: number, doc: number, version: number, signal: AbortSignal) =>
    request<Snapshot>(`/${product}/documents/${doc}/versions/${version}`, { signal }),
  upload(product: number, file: File, source: string, doc?: number) {
    const body = new FormData()
    body.set('file', file)
    body.set('source', source.trim())
    const suffix = doc ? '/' + doc + '/versions' : ''
    return request<Imported>('/' + product + '/documents' + suffix, { method: 'POST', body })
  },
}

export function dateText(value: string) {
  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hour12: false,
  })
}

export function fileSize(bytes: number) {
  return bytes < 1024 ? bytes + ' B' : (bytes / 1024).toFixed(1) + ' KiB'
}
