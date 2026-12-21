/** Pinyin search helpers for Chinese text (full pinyin and initials). */
import { pinyin } from 'pinyin-pro'

export interface PinyinForms {
  full: string
  initials: string
}

const cache = new Map<string, PinyinForms>()

/** Lowercase, strip tone marks / spaces / punctuation for loose matching. */
export function compactSearchText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fff]+/g, '')
}

export function pinyinForms(text: string): PinyinForms {
  const key = text || ''
  const cached = cache.get(key)
  if (cached) return cached
  const full = pinyin(key, { toneType: 'none', type: 'array' }).join('')
  const initials = pinyin(key, { toneType: 'none', pattern: 'first', type: 'array' }).join('')
  const forms: PinyinForms = {
    full: compactSearchText(full),
    initials: compactSearchText(initials),
  }
  if (cache.size > 5000) cache.clear()
  cache.set(key, forms)
  return forms
}

/** Whether `text` matches a compact pinyin query by full pinyin or initials. */
export function matchesPinyin(text: string, query: string, includeInitials = true): boolean {
  if (!text || !query) return false
  const forms = pinyinForms(text)
  return forms.full.includes(query) || (includeInitials && forms.initials.includes(query))
}
