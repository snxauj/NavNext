/** HTTP client wrapper for the backend REST API, with CSRF support. */
import type { ApiResponse } from '@/types'
import type {
  AdminBookmark,
  AdminUser,
  AITestInput,
  Bookmark,
  BookmarkIdentifyResult,
  BookmarkInput,
  Category,
  CategoryInput,
  DisplaySettings,
  IconUploadResult,
  IdentifySuggestion,
  ImportResult,
  OnenavExport,
  ReorderItem,
  SystemSettings,
  SystemSettingsUpdate,
  Tag,
  TagInput,
  UserAccount,
  UserCreateInput,
} from '@/types/models'

const BASE_URL = `${import.meta.env.BASE_URL}api`
const CSRF_COOKIE = 'navnext_csrf'

function readCookie(name: string): string | null {
  const prefix = `${name}=`
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) return decodeURIComponent(trimmed.slice(prefix.length))
  }
  return null
}

async function request<T>(path: string, init: RequestInit = {}): Promise<ApiResponse<T>> {
  const method = (init.method ?? 'GET').toUpperCase()
  const isForm = init.body instanceof FormData
  const headers: Record<string, string> = isForm ? {} : { 'Content-Type': 'application/json' }
  if (init.headers) Object.assign(headers, init.headers as Record<string, string>)
  // Double-submit CSRF: echo the readable cookie in a header for writes.
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    const csrf = readCookie(CSRF_COOKIE)
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      credentials: 'same-origin',
      ...init,
      headers,
    })
  } catch {
    return { code: -1, message: '无法连接到服务器', data: null, timestamp: new Date().toISOString() }
  }
  const body = (await response.json().catch(() => null)) as ApiResponse<T> | null
  if (body) return body
  return {
    code: response.status,
    message: `请求失败 (${response.status})`,
    data: null,
    timestamp: new Date().toISOString(),
  }
}

function json(method: string, body?: unknown): RequestInit {
  return { method, body: body === undefined ? undefined : JSON.stringify(body) }
}

function form(method: string, data: FormData): RequestInit {
  return { method, body: data }
}

export const api = {
  health: () => request<{ status: string; app: string; version: string }>('/health'),

  // --- public ---
  publicCategories: () => request<Category[]>('/public/categories?tree=true'),
  publicBookmarks: (categoryId?: number) =>
    request<Bookmark[]>(`/public/bookmarks${categoryId ? `?category_id=${categoryId}` : ''}`),
  publicBookmark: (id: number) => request<Bookmark>(`/public/bookmarks/${id}`),
  publicSettings: () => request<{ display: DisplaySettings }>('/public/settings'),

  // --- auth ---
  login: (username: string, password: string) =>
    request<AdminUser>('/auth/login', json('POST', { username, password })),
  logout: () => request<null>('/auth/logout', json('POST')),
  me: () => request<AdminUser>('/auth/me'),
  changeOwnPassword: (newPassword: string) =>
    request<null>('/auth/password', json('PUT', { new_password: newPassword })),

  // --- admin categories ---
  adminCategories: (tree = false) => request<Category[]>(`/admin/categories${tree ? '?tree=true' : ''}`),
  createCategory: (data: CategoryInput) => request<Category>('/admin/categories', json('POST', data)),
  updateCategory: (id: number, data: Partial<CategoryInput>) =>
    request<Category>(`/admin/categories/${id}`, json('PUT', data)),
  deleteCategory: (id: number, mode: 'move' | 'cascade', targetId?: number) =>
    request<null>(`/admin/categories/${id}?mode=${mode}${targetId ? `&target_id=${targetId}` : ''}`, json('DELETE')),

  // --- admin bookmarks ---
  adminBookmarks: (categoryId?: number) =>
    request<AdminBookmark[]>(`/admin/bookmarks${categoryId ? `?category_id=${categoryId}` : ''}`),
  createBookmark: (data: BookmarkInput, allowDuplicate = false) =>
    request<AdminBookmark>(`/admin/bookmarks?allow_duplicate=${allowDuplicate}`, json('POST', data)),
  updateBookmark: (id: number, data: Partial<BookmarkInput>, allowDuplicate = false) =>
    request<AdminBookmark>(`/admin/bookmarks/${id}?allow_duplicate=${allowDuplicate}`, json('PUT', data)),
  deleteBookmark: (id: number) => request<null>(`/admin/bookmarks/${id}`, json('DELETE')),
  identify: (url: string) =>
    request<IdentifySuggestion>(
      '/admin/bookmarks/identify',
      json('POST', { url }),
    ),
  identifyBookmark: (id: number, replaceExisting = false) =>
    request<BookmarkIdentifyResult>(
      `/admin/bookmarks/${id}/identify`,
      json('POST', { replace_existing: replaceExisting }),
    ),

  // --- icons upload (shared by bookmarks and categories) ---
  uploadBookmarkIcon: (file: File) => {
    const data = new FormData()
    data.append('file', file)
    return request<IconUploadResult>('/admin/bookmarks/icon', form('POST', data))
  },
  deleteBookmarkIcon: (filename: string) =>
    request<null>(`/admin/bookmarks/icon?filename=${encodeURIComponent(filename)}`, json('DELETE')),
  uploadCategoryIcon: (file: File) => {
    const data = new FormData()
    data.append('file', file)
    return request<IconUploadResult>('/admin/categories/icon', form('POST', data))
  },
  deleteCategoryIcon: (filename: string) =>
    request<null>(`/admin/categories/icon?filename=${encodeURIComponent(filename)}`, json('DELETE')),

  // --- drag reorder / category move ---
  reorderBookmarks: (items: ReorderItem[]) =>
    request<null>('/admin/bookmarks/reorder', json('POST', { items })),
  reorderCategories: (items: ReorderItem[]) =>
    request<null>('/admin/categories/reorder', json('POST', { items })),

  // --- batch operations: bookmarks ---
  batchDeleteBookmarks: (ids: number[]) =>
    request<null>('/admin/bookmarks/batch/delete', json('POST', { ids })),
  batchMoveBookmarks: (ids: number[], category_id: number) =>
    request<null>('/admin/bookmarks/batch/move', json('POST', { ids, category_id })),
  batchUpdateBookmarks: (ids: number[], changes: {
    is_private?: boolean
    sort_order?: number
    public_description?: string
    add_tag_ids?: number[]
    remove_tag_ids?: number[]
  }) => request<null>('/admin/bookmarks/batch/update', json('POST', { ids, ...changes })),
  batchIdentifyBookmarks: (ids: number[]) =>
    request<{ success: number; failed: number; protected?: number; tags_added?: number }>('/admin/bookmarks/batch/identify', json('POST', { ids })),

  // --- batch operations: categories ---
  batchDeleteCategories: (ids: number[], mode: 'move' | 'cascade', targetId?: number) =>
    request<null>('/admin/categories/batch/delete', json('POST', { ids, mode, target_id: targetId ?? null })),
  batchMoveCategories: (ids: number[], parentId: number | null) =>
    request<null>('/admin/categories/batch/move', json('POST', { ids, parent_id: parentId })),
  batchUpdateCategories: (ids: number[], changes: { is_public?: boolean; sort_order?: number }) =>
    request<null>('/admin/categories/batch/update', json('POST', { ids, ...changes })),
  batchRecognizeCategories: (ids: number[]) =>
    request<{ updated: number }>('/admin/categories/batch/recognize', json('POST', { ids })),

  // --- import / export ---
  importOnenav: (payload: unknown) =>
    request<ImportResult>('/admin/import/onenav', json('POST', payload)),
  exportOnenav: (ids?: number[]) =>
    request<OnenavExport>(`/admin/export/onenav${ids?.length ? `?ids=${ids.join(',')}` : ''}`),

  // --- admin settings ---
  getAISettings: () => request<SystemSettings>('/admin/settings/ai'),
  updateAISettings: (data: SystemSettingsUpdate) =>
    request<SystemSettings>('/admin/settings/ai', json('PUT', data)),
  testAISettings: (data: AITestInput) =>
    request<{ reply: string; latency_ms: number }>('/admin/settings/ai/test', json('POST', data)),
  getDisplaySettings: () => request<DisplaySettings>('/admin/settings/display'),
  updateDisplaySettings: (data: Partial<DisplaySettings>) =>
    request<DisplaySettings>('/admin/settings/display', json('PUT', data)),

  // --- admin users ---
  adminUsers: () => request<UserAccount[]>('/admin/users'),
  createUser: (data: UserCreateInput) => request<UserAccount>('/admin/users', json('POST', data)),
  updateUserPassword: (id: number, newPassword: string) =>
    request<null>(`/admin/users/${id}/password`, json('PUT', { new_password: newPassword })),
  deleteUser: (id: number) => request<null>(`/admin/users/${id}`, json('DELETE')),

  // --- admin tags ---
  adminTags: () => request<Tag[]>('/admin/tags'),
  createTag: (data: TagInput) => request<Tag>('/admin/tags', json('POST', data)),
  updateTag: (id: number, data: Partial<TagInput>) => request<Tag>(`/admin/tags/${id}`, json('PUT', data)),
  deleteTag: (id: number) => request<null>(`/admin/tags/${id}`, json('DELETE')),
  batchDeleteTags: (ids: number[]) => request<null>('/admin/tags/batch/delete', json('POST', { ids })),
}
