import { fileSize } from '../../shared/api'

export function space(bytes: number) {
  if (bytes < 1024 ** 2) return fileSize(bytes)
  const units = bytes >= 1024 ** 3 ? 'GiB' : 'MiB'
  return (bytes / (units === 'GiB' ? 1024 ** 3 : 1024 ** 2)).toFixed(1) + ' ' + units
}
