/** Domain models mirrored from the backend API. */

export interface Tag {
  id: number
  name: string
  color: string | null
  sort_order: number
}

export interface Category {
  id: number
  name: string
  description: string
  parent_id: number | null
  sort_order: number
  is_public: boolean
  icon: string | null
  children?: Category[]
}

/** Public-safe bookmark (no private fields). */
export interface Bookmark {
  id: number
  title: string
  url: string
  urls: string[]
  backup_url: string | null
  icon_path: string | null
  icon_url: string | null
  category_id: number
  sort_order: number
  is_private: boolean
  public_description: string
  created_at: string
  updated_at: string
  tags: Tag[]
}

/** Admin bookmark includes private_description. */
export interface AdminBookmark extends Bookmark {
  private_description: string
}

export interface AdminUser {
  id: number
  username: string
}

/** Account row returned by admin user management. */
export interface UserAccount {
  id: number
  username: string
  is_active: boolean
  last_login_at: string | null
  created_at: string | null
}

export interface UserCreateInput {
  username: string
  password: string
}

/** Front-page display toggles. */
export interface DisplaySettings {
  show_tags: boolean
  show_public_description: boolean
  show_private_description: boolean
  smart_description: boolean
  collapse_categories_by_default: boolean
}

export interface BookmarkInput {
  title: string
  url: string
  urls?: string[]
  backup_url?: string | null
  category_id: number
  sort_order?: number
  is_private?: boolean
  public_description?: string
  private_description?: string
  icon_url?: string | null
  tag_ids?: number[]
  tag_names?: string[]
}

export interface CategoryInput {
  name: string
  description?: string
  parent_id?: number | null
  sort_order?: number
  is_public?: boolean
  icon?: string | null
}

export interface TagInput {
  name: string
  color?: string | null
  sort_order?: number
}

/** One item position after a drag operation.
 *  Bookmarks use category_id; categories use parent_id (nullable). */
export interface ReorderItem {
  id: number
  category_id?: number
  parent_id?: number | null
  sort_order: number
}

/** OneNav JSON export shapes (mirrors /admin/export/onenav). */
export interface OnenavLink {
  title: string
  url: string
  description: string
  backup_url: string
  sort_order: number
}

export interface OnenavCategory {
  name: string
  description: string
  links: OnenavLink[]
  children: OnenavCategory[]
}

export interface OnenavExport {
  type: string
  version: number
  categories: OnenavCategory[]
}

/** Result of importing a OneNav export file. */
export interface ImportResult {
  categories_created: number
  categories_reused: number
  bookmarks_created: number
  bookmarks_skipped: number
  errors: string[]
}

/** Result of an icon upload. */
export interface IconUploadResult {
  icon_path: string
}

/** Suggested metadata from website identification. */
export interface IdentifySuggestion {
  title: string
  description: string
  icon_url: string
  description_source: string
  notice?: string
  tags?: string[]
}

/** Result of identifying and saving one bookmark. */
export interface BookmarkIdentifyResult {
  bookmark: AdminBookmark
  changed: boolean
  description_source: string
  notice?: string
  added_tags?: string[]
}

/** One configured AI endpoint (raw API key is never returned). */
export interface AIProfilePublic {
  id: string
  name: string
  base_url: string
  model: string
  timeout: number
  has_api_key: boolean
  api_key_masked: string
}

/** AI profile submitted on save; blank api_key keeps the stored key for an existing id. */
export interface AIProfileInput {
  id?: string
  name: string
  base_url: string
  api_key?: string
  clear_api_key?: boolean
  model: string
  timeout: number
}

/** One feature (e.g. 公开描述总结) that can be bound to an AI profile. */
export interface FeatureSetting {
  key: string
  name: string
  description: string
  supports_prompt: boolean
  enabled: boolean
  ai_id: string
  prompt: string
  default_prompt: string
}

export interface FeatureUpdate {
  key: string
  enabled: boolean
  ai_id: string
  prompt?: string
}

/** Auto-tag mode: only reuse tags in tag management, or also auto-create them. */
export type AutoTagMode = 'existing_only' | 'auto_create'

/** System settings: AI profiles + feature bindings. */
export interface SystemSettings {
  ais: AIProfilePublic[]
  features: FeatureSetting[]
  auto_tag_mode: AutoTagMode
}

export interface SystemSettingsUpdate {
  ais?: AIProfileInput[]
  features?: FeatureUpdate[]
  auto_tag_mode?: AutoTagMode
}

export interface AITestInput {
  id?: string
  base_url: string
  api_key?: string
  model: string
  timeout?: number
}
