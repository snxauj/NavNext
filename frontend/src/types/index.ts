/** Shared TypeScript types for NavNext. */

/** Unified API response envelope. */
export interface ApiResponse<T = unknown> {
  code: number
  message: string
  data: T | null
  timestamp: string
}

/** Theme contract. Every theme module must implement this interface. */
export interface ThemeDefinition {
  /** Unique slug, e.g. 'default', 'dark', 'compact'. */
  slug: string
  /** Human-readable name. */
  name: string
  version: string
  /** Light or dark base mode. */
  mode: 'light' | 'dark'
  /** Default configuration values, overridable by users. */
  defaultConfig: ThemeConfig
}

/** Configurable theme values (see plan section 9.3). */
export interface ThemeConfig {
  primaryColor: string
  backgroundColor: string
  fontFamily: string
  cardRadius: number
  cardGap: number
  cardSize: 'small' | 'medium' | 'large'
  cardsPerRow: number
  iconSize: number
  pageWidth: number
  layoutMode: 'card' | 'list'
}
