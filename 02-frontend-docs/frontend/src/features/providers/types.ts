export type ProviderId = 'mock' | 'deepseek' | 'kimi' | 'compatible' | 'local'

// Safe, public metadata only. Prices are CNY per million tokens.
export type ProviderInfo = {
  id: ProviderId
  name: string
  model: string
  destination: string
  local: boolean
  input_rate: number
  output_rate: number
  configured: boolean
  problem: string
}
