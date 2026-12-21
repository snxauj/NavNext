/** Theme registry: adding a theme only requires registering it here. */
import type { ThemeDefinition } from '@/types'
import defaultTheme from './default'
import darkTheme from './dark'
import compactTheme from './compact'

export const themes: Record<string, ThemeDefinition> = {
  [defaultTheme.slug]: defaultTheme,
  [darkTheme.slug]: darkTheme,
  [compactTheme.slug]: compactTheme,
}

export const themeList = Object.values(themes)
export type { ThemeDefinition }
