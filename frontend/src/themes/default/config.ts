import type { ThemeConfig, ThemeDefinition } from '@/types'

const defaultConfig: ThemeConfig = {
  primaryColor: '#4f6ef7',
  backgroundColor: '#f3f5fb',
  fontFamily: '"HarmonyOS Sans SC", "MiSans", "PingFang SC", "Noto Sans SC", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif',
  cardRadius: 16,
  cardGap: 16,
  cardSize: 'medium',
  cardsPerRow: 4,
  iconSize: 40,
  pageWidth: 1200,
  layoutMode: 'card',
}

export const defaultTheme: ThemeDefinition = {
  slug: 'default',
  name: '默认主题',
  version: '1.0.0',
  mode: 'light',
  defaultConfig,
}
