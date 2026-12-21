/** Theme store: holds the active theme slug and applies it to the document. */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { themes, type ThemeDefinition } from '@/themes'

const STORAGE_KEY = 'navnext_theme'

export const useThemeStore = defineStore('theme', () => {
  const activeSlug = ref<string>(localStorage.getItem(STORAGE_KEY) ?? 'default')
  if (!themes[activeSlug.value]) activeSlug.value = 'default'

  const current = computed<ThemeDefinition>(() => themes[activeSlug.value] ?? themes.default)

  function apply() {
    const theme = current.value
    const root = document.documentElement
    root.setAttribute('data-theme-mode', theme.mode)
    root.style.setProperty('--navnext-primary', theme.defaultConfig.primaryColor)
    root.style.setProperty('--navnext-bg', theme.defaultConfig.backgroundColor)
    root.style.setProperty('--navnext-radius', `${theme.defaultConfig.cardRadius}px`)
    root.style.setProperty('--navnext-gap', `${theme.defaultConfig.cardGap}px`)
    root.style.setProperty('--navnext-font', theme.defaultConfig.fontFamily)
  }

  function setTheme(slug: string) {
    if (!themes[slug]) return
    activeSlug.value = slug
    localStorage.setItem(STORAGE_KEY, slug)
    apply()
  }

  function init() {
    apply()
  }

  return { activeSlug, current, setTheme, init }
})
