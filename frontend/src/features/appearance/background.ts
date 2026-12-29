export const presets = { ocean: '深海蓝', aurora: '极光', nebula: '星云', graphite: '石墨' }
export type Preset = keyof typeof presets

export interface Background {
  name: Preset | 'custom'
  strength: number
  photo?: Blob
}

export const defaults: Background = { name: 'ocean', strength: 75 }

// Write the photo and its preferences in a single transaction. Replacing this
// record also discards the old image, without touching any product or draft.
function accessBackground(value?: Background): Promise<Background | undefined> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('marketflow-appearance', 1)
    request.onupgradeneeded = () => request.result.createObjectStore('preferences')
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      const db = request.result
      try {
        const tx = db.transaction('preferences', value ? 'readwrite' : 'readonly')
        const store = tx.objectStore('preferences')
        const read = value ? undefined : store.get('background')
        if (value) store.put(value, 'background')
        tx.oncomplete = () => resolve(read?.result)
        tx.onabort = () => reject(tx.error)
      } catch (error) {
        reject(error)
      } finally {
        db.close()
      }
    }
  })
}

export async function readBackground(): Promise<Background> {
  const value = await accessBackground()
  if (!value) return defaults
  const photo = value.photo
  if (photo && (!(photo instanceof Blob) || photo.type !== 'image/webp')) return defaults
  if (value.name === 'custom' ? !photo : !Object.hasOwn(presets, value.name)) return defaults
  if (!Number.isInteger(value.strength) || value.strength < 0 || value.strength > 100) return defaults
  return value
}

export function saveBackground(value: Background) {
  return accessBackground(value)
}

// Only decoded pixels are kept. Never persist filenames, original metadata or URLs.
export async function preparePhoto(file: File): Promise<Blob> {
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    throw new Error('请选择 JPG、PNG 或 WebP 图片。')
  }
  if (file.size > 10 * 1024 * 1024) throw new Error('图片过大，请选择不超过 10 MiB 的图片。')
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error('无法读取图片，请检查文件是否完整。')
  })
  try {
    const { width, height } = bitmap
    const scale = Math.min(1, 2560 / Math.max(width, height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(scale * width))
    canvas.height = Math.max(1, Math.round(scale * height))
    const context = canvas.getContext('2d')
    if (!context) throw new Error('浏览器无法处理图片，请重试。')
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return await new Promise<Blob>((resolve, reject) => {
      canvas.toBlob(blob => {
        if (blob?.type === 'image/webp') resolve(blob)
        else reject(new Error('无法保存这张图片，请换一张重试。'))
      }, 'image/webp', 0.9)
    })
  } finally {
    bitmap.close()
  }
}
