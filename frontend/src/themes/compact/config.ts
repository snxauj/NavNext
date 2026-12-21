import type { ThemeConfig, ThemeDefinition } from '@/types'

const defaultConfig: ThemeConfig = {
  primaryColor: '#4f6ef7',
  backgroundColor: '#f5f6fb',
  fontFamily: '"HarmonyOS Sans SC", "MiSans", "PingFang SC", "Noto Sans SC", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif',
  cardRadius: 10,
  cardGap: 10,
  cardSize: 'small',
  cardsPerRow: 6,
  iconSize: 28,
  pageWidth: 1400,
  layoutMode: 'list',
}

export const compactTheme: ThemeDefinition = {
  slug: 'compact',
  name: '紧凑主题',
  version: '1.0.0',
  mode: 'light',
  defaultConfig,
}
