// A saved draft keeps its original provider, even after a workspace switch.
const providers = new Map([
  ['deepseek', 'DeepSeek'], ['kimi', 'Kimi'], ['compatible', '兼容接口'], ['local', '本地模型'],
])

export function modelLabel(model: string) {
  if (model === 'mock') return '本地模板'
  if (model === 'deepseek-flash') return 'DeepSeek · ' + model
  const colon = model.indexOf(':')
  if (colon < 0) return model
  const provider = providers.get(model.slice(0, colon))
  return provider ? provider + ' · ' + model.slice(colon + 1) : model
}

export function localModel(model: string) {
  return model.startsWith('local:')
}
