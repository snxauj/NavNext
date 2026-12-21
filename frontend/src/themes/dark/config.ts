import type { ThemeConfig, ThemeDefinition } from '@/types'

const defaultConfig: ThemeConfig = {
  primaryColor: '#8aa2ff',
  backgroundColor: '#0e1118',
  fontFamily: '"HarmonyOS Sans SC", "MiSans", "PingFang SC", "Noto Sans SC", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif',
  cardRadius: 16,
  cardGap: 16,
  cardSize: 'medium',
  cardsPerRow: 4,
  iconSize: 40,
  pageWidth: 1200,
  layoutMode: 'card',
}

export const darkTheme: ThemeDefinition = {
  slug: 'dark',
  name: '深色主题',
  version: '1.0.0',
  mode: 'dark',
  defaultConfig,
}
