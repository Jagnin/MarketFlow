export const desktop = location.pathname === '/' && new URLSearchParams(location.search).get('desktop') === '1'
export const dataFolder = '%LOCALAPPDATA%\\MarketFlow\\UserData'
const seen = 'mf.desktop.welcome'

export function firstDesktopVisit() {
  if (!desktop || location.hash) return false
  try {
    return localStorage.getItem(seen) !== 'seen'
  } catch {
    return false
  }
}

export function rememberWelcome() {
  try {
    localStorage.setItem(seen, 'seen')
  } catch {
    // A read-only browser profile must not block the user from continuing.
  }
}
