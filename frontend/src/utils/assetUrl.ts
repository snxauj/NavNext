/** Resolve local static asset paths (e.g. data/icons/...) under the app base URL. */
const BASE = import.meta.env.BASE_URL || '/'

export function assetUrl(path: string | null | undefined): string {
  const raw = (path ?? '').trim()
  if (!raw) return ''
  if (/^(?:https?:)?\/\//i.test(raw) || raw.startsWith('data:') || raw.startsWith('blob:')) {
    return raw
  }
  return `${BASE}${raw.replace(/^\/+/, '')}`
}
