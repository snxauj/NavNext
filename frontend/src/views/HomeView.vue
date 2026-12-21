<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import type { Directive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Loading, Search, Setting, Moon, Sunny, ArrowRight, Link as LinkIcon,
  User, Edit, CopyDocument, Lock, CaretRight, SwitchButton, Document, CollectionTag, Plus, Delete,
  Key, ArrowDown, Expand, Fold,
} from '@element-plus/icons-vue'
import { api } from '@/services/api'
import { useThemeStore } from '@/stores/theme'
import { useAuthStore } from '@/stores/auth'
import { themeList } from '@/themes'
import { compactSearchText, matchesPinyin } from '@/utils/pinyinSearch'
import { assetUrl } from '@/utils/assetUrl'
import ChangePasswordDialog from '@/components/ChangePasswordDialog.vue'
import type { AdminBookmark, Bookmark, BookmarkInput, Category, DisplaySettings } from '@/types/models'

const router = useRouter()
const theme = useThemeStore()
const auth = useAuthStore()

// Version is injected from the root VERSION file by Vite; never hardcode it here.
const appVersion = import.meta.env.NAVNEXT_VERSION

const categories = ref<Category[]>([])
const bookmarks = ref<AdminBookmark[]>([])
const displaySettings = ref<DisplaySettings>({
  show_tags: true,
  show_public_description: true,
  show_private_description: true,
  smart_description: true,
  collapse_categories_by_default: true,
})
const loading = ref(true)
const keyword = ref('')
const activeCategory = ref<number | 'all'>('all')
const searchInput = ref<HTMLInputElement | null>(null)
const showThemeMenu = ref(false)
const passwordOpen = ref(false)
const treeInitialized = ref(false)

// --- front-page login / auto-login ---
const AUTO_KEY = 'navnext_auto_login'
const showLogin = ref(false)
const loginUser = ref('')
const loginPass = ref('')
const autoLogin = ref(false)
const loggingIn = ref(false)

// --- right-click menu ---
const context = ref<{ x: number; y: number; bookmark: AdminBookmark } | null>(null)

// --- inline edit dialog ---
const showEdit = ref(false)
const editing = ref(false)
const editForm = ref({
  id: 0,
  title: '',
  url: '',
  urls: [''] as string[],
  category_id: 0,
  sort_order: 0,
  is_private: false,
  public_description: '',
  private_description: '',
  icon_url: '',
})

function addEditUrl() { editForm.value.urls.push('') }
function removeEditUrl(index: number) {
  if (editForm.value.urls.length > 1) editForm.value.urls.splice(index, 1)
}

// --- tree + drag state ---
const expanded = ref<Set<number>>(new Set())
const draggedId = ref<number | null>(null)          // bookmark being dragged
const dragOverCat = ref<number | null>(null)        // bookmark drop target category
const draggedCatId = ref<number | null>(null)       // category being dragged
const dragOverCatRow = ref<number | null>(null)     // category-row drop target for reordering

// --- overflow tooltips for multi-line bookmark card text ---
type OverflowBinding = { state: Record<number, boolean>; id: number }
const titleOverflow = reactive<Record<number, boolean>>({})
const descOverflow = reactive<Record<number, boolean>>({})
const privateOverflow = reactive<Record<number, boolean>>({})
const overflowBindings = new WeakMap<HTMLElement, OverflowBinding>()
const overflowObservers = new WeakMap<HTMLElement, ResizeObserver>()

function updateOverflow(el: HTMLElement) {
  const data = overflowBindings.get(el)
  if (!data) return
  let overflowing: boolean
  if (el.classList.contains('card-private-text')) {
    // Private description keeps input newlines, never auto-wraps; detect hidden
    // lines or horizontally clipped lines instead of vertical scroll overflow.
    const lineEls = Array.from(el.querySelectorAll<HTMLElement>('.card-private-line'))
    overflowing = el.dataset.extraLines === 'true'
      || lineEls.some((line) => line.scrollWidth > line.clientWidth + 1)
  } else {
    overflowing = el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1
  }
  if (data.state[data.id] !== overflowing) data.state[data.id] = overflowing
}

const vOverflowTip: Directive<HTMLElement, OverflowBinding> = {
  mounted(el, binding) {
    overflowBindings.set(el, binding.value)
    updateOverflow(el)
    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(() => updateOverflow(el))
      observer.observe(el)
      overflowObservers.set(el, observer)
    }
  },
  updated(el, binding) {
    overflowBindings.set(el, binding.value)
    nextTick(() => updateOverflow(el))
  },
  unmounted(el) {
    overflowObservers.get(el)?.disconnect()
    overflowObservers.delete(el)
    overflowBindings.delete(el)
  },
}

onMounted(async () => {
  theme.init()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('click', onGlobalClick)
  await auth.check()
  if (!auth.isLoggedIn()) await tryAutoLogin()
  await loadData()
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('click', onGlobalClick)
})

async function tryAutoLogin() {
  try {
    const raw = localStorage.getItem(AUTO_KEY)
    if (!raw) return
    const saved = JSON.parse(raw) as { username: string; password: string }
    if (!saved.username || !saved.password) return
    const err = await auth.login(saved.username, saved.password)
    if (err) localStorage.removeItem(AUTO_KEY)
  } catch {
    localStorage.removeItem(AUTO_KEY)
  }
}

async function loadData() {
  loading.value = true
  try {
    const [cats, bms, pubSettings] = await Promise.all([
      api.publicCategories(),
      api.publicBookmarks(),
      api.publicSettings(),
    ])
    categories.value = cats.code === 0 && cats.data ? cats.data : []
    bookmarks.value = bms.code === 0 && bms.data ? (bms.data as AdminBookmark[]) : []
    if (pubSettings.code === 0 && pubSettings.data?.display) {
      displaySettings.value = { ...displaySettings.value, ...pubSettings.data.display }
    }
    if (!treeInitialized.value) {
      if (!displaySettings.value.collapse_categories_by_default) {
        categories.value.forEach((c) => expanded.value.add(c.id))
      }
      treeInitialized.value = true
    }
  } finally {
    loading.value = false
  }
}

async function onLogin() {
  if (!loginUser.value.trim() || !loginPass.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  loggingIn.value = true
  try {
    const err = await auth.login(loginUser.value.trim(), loginPass.value)
    if (err) {
      ElMessage.error(err)
      return
    }
    if (autoLogin.value) {
      localStorage.setItem(AUTO_KEY, JSON.stringify({ username: loginUser.value.trim(), password: loginPass.value }))
    } else {
      localStorage.removeItem(AUTO_KEY)
    }
    ElMessage.success('登录成功，已解锁私有内容')
    showLogin.value = false
    loginPass.value = ''
    await loadData()
  } finally {
    loggingIn.value = false
  }
}

async function onLogout() {
  await auth.logout()
  localStorage.removeItem(AUTO_KEY)
  activeCategory.value = 'all'
  keyword.value = ''
  ElMessage.success('已退出登录')
  await loadData()
}

function goAdmin() {
  router.push(auth.isLoggedIn() ? '/admin/dashboard' : '/admin/login')
}

function onKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    openSearch()
  }
  if (e.key === '/' && !isTypingTarget(e.target)) {
    e.preventDefault()
    openSearch()
  }
  if (e.key === 'Escape') {
    context.value = null
    if (isTypingTarget(e.target)) {
      keyword.value = ''
      ;(e.target as HTMLElement).blur()
    }
  }
}
function isTypingTarget(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  return !!el && ['INPUT', 'TEXTAREA'].includes(el.tagName)
}
function openSearch() {
  requestAnimationFrame(() => searchInput.value?.focus())
}

// --- category tree helpers ---
interface TreeRow { category: Category; depth: number; hasChildren: boolean }
const treeRows = computed<TreeRow[]>(() => {
  const rows: TreeRow[] = []
  const walk = (nodes: Category[], depth: number) => {
    for (const c of nodes) {
      const hasChildren = !!(c.children && c.children.length)
      rows.push({ category: c, depth, hasChildren })
      if (hasChildren && expanded.value.has(c.id)) walk(c.children!, depth + 1)
    }
  }
  walk(categories.value, 0)
  return rows
})
function toggleExpand(id: number) {
  const next = new Set(expanded.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expanded.value = next
}
function onAccountCommand(command: string | number | object) {
  if (command === 'password') passwordOpen.value = true
  else if (command === 'logout') onLogout()
}
/** Root categories that actually have children (used by the expand/collapse all button). */
const expandableRootIds = computed(() =>
  categories.value.filter((c) => c.children && c.children.length).map((c) => c.id),
)
const anyCategoryExpanded = computed(() => expandableRootIds.value.some((id) => expanded.value.has(id)))
function toggleAllCategories() {
  if (anyCategoryExpanded.value) {
    expanded.value = new Set()
    return
  }
  const next = new Set(expanded.value)
  expandableRootIds.value.forEach((id) => next.add(id))
  expanded.value = next
}
function descendantIds(c: Category): number[] {
  const ids: number[] = []
  const walk = (nodes: Category[]) => {
    for (const n of nodes) {
      ids.push(n.id)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(c.children ?? [])
  return ids
}
function categoryIdsFor(c: Category): number[] {
  return [c.id, ...descendantIds(c)]
}
function countFor(c: Category): number {
  const ids = new Set(categoryIdsFor(c))
  return bookmarks.value.filter((b) => ids.has(b.category_id)).length
}
function selectCategory(c: Category) {
  activeCategory.value = c.id
  keyword.value = ''
}

// Flatten category tree (used for section ordering and selects).
const flatCategories = computed<Category[]>(() => {
  const out: Category[] = []
  const walk = (nodes: Category[]) => {
    for (const n of nodes) {
      out.push(n)
      if (n.children?.length) walk(n.children)
    }
  }
  walk(categories.value)
  return out
})

// Siblings sharing a parent — used to keep a drag within the same level.
function siblingCategories(parentId: number | null): Category[] {
  if (parentId == null) return categories.value.filter((c) => c.parent_id == null)
  const parent = flatCategories.value.find((c) => c.id === parentId)
  return parent ? (parent.children ?? []) : []
}

const activeIds = computed<Set<number> | null>(() => {
  if (activeCategory.value === 'all') return null
  const c = flatCategories.value.find((x) => x.id === activeCategory.value)
  return new Set(c ? categoryIdsFor(c) : [activeCategory.value as number])
})

const filtered = computed(() => {
  const rawQ = keyword.value.trim().toLowerCase()
  const pinyinQ = compactSearchText(keyword.value)
  return bookmarks.value.filter((b) => {
    if (activeIds.value && !activeIds.value.has(b.category_id)) return false
    if (!rawQ) return true
    const matchRaw = (text: string) => text.toLowerCase().includes(rawQ)
    const matchPy = (text: string, initials = true) =>
      !!pinyinQ && matchesPinyin(text, pinyinQ, initials)
    return (
      matchRaw(b.title) ||
      matchPy(b.title) ||
      matchRaw(b.url) ||
      (b.urls ?? []).some(matchRaw) ||
      matchRaw(b.public_description) ||
      matchPy(b.public_description, false) ||
      (auth.isLoggedIn() && (displaySettings.value.smart_description || displaySettings.value.show_private_description) &&
        (matchRaw(privateDesc(b)) || matchPy(privateDesc(b), false))) ||
      b.tags.some((t) => matchRaw(t.name) || matchPy(t.name))
    )
  })
})

const sections = computed(() => {
  const idsWithBookmarks = new Set(filtered.value.map((b) => b.category_id))
  return flatCategories.value
    .filter((c) => idsWithBookmarks.has(c.id))
    .map((c) => ({
      category: c,
      items: filtered.value
        .filter((b) => b.category_id === c.id)
        .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id),
    }))
})

function iconFor(b: Bookmark): { text: string; src: string | null } {
  const letter = b.title.trim().charAt(0).toUpperCase()
  if (b.icon_path) return { text: letter, src: assetUrl(b.icon_path) }
  if (b.icon_url) return { text: letter, src: b.icon_url }
  return { text: letter, src: null }
}
function catIcon(c: Category): { text: string; src: string | null } {
  const raw = c.icon ?? ''
  const isLocal = raw.startsWith('data/') || raw.startsWith('/data/')
  const isImage = isLocal || raw.startsWith('/') || raw.includes('://') || raw.startsWith('data:image/')
  const text = raw && !isImage ? raw : c.name.trim().charAt(0).toUpperCase()
  const src = raw && isImage ? assetUrl(raw) : null
  return { text, src }
}
function onIconError(e: Event) {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
  const fallback = img.previousElementSibling as HTMLElement | null
  if (fallback) fallback.style.display = 'grid'
}
function privateDesc(b: Bookmark): string {
  return (b as AdminBookmark).private_description ?? ''
}

// 智能显示模式：登录且有私有描述时优先显示私有描述，其次公有描述，二选一；
// 两者都没有则不显示。任何情况下都不回退显示网址，也不看下面两个单独开关。
type CardDescKind = 'private' | 'public' | 'none'
function smartDescKind(b: Bookmark): CardDescKind {
  if (auth.isLoggedIn() && privateDesc(b)) return 'private'
  if (b.public_description) return 'public'
  return 'none'
}
// 公有描述块是否显示：智能模式按二选一结果；否则由「显示公有说明」开关单独控制。
function showPublicDesc(b: Bookmark): boolean {
  if (displaySettings.value.smart_description) return smartDescKind(b) === 'public'
  return displaySettings.value.show_public_description && !!b.public_description
}
// 私有描述块是否显示：智能模式按二选一结果；否则由「显示私有说明」开关 + 登录态控制。
function showPrivateDesc(b: Bookmark): boolean {
  if (displaySettings.value.smart_description) return smartDescKind(b) === 'private'
  return auth.isLoggedIn() && displaySettings.value.show_private_description && !!privateDesc(b)
}

const PRIVATE_DESC_MAX_LINES = 3

function splitPrivateLines(text: string): { lines: string[]; truncated: boolean } {
  const all = (text || '').replace(/\r\n?/g, '\n').split('\n')
  while (all.length > 1 && all[all.length - 1] === '') all.pop()
  const truncated = all.length > PRIVATE_DESC_MAX_LINES
  const lines = all.slice(0, PRIVATE_DESC_MAX_LINES)
  if (truncated) lines[lines.length - 1] = `${lines[lines.length - 1]}…`
  return { lines, truncated }
}

const privateLineMap = computed<Record<number, { lines: string[]; truncated: boolean }>>(() => {
  const map: Record<number, { lines: string[]; truncated: boolean }> = {}
  for (const b of bookmarks.value) {
    const text = privateDesc(b)
    if (text) map[b.id] = splitPrivateLines(text)
  }
  return map
})

// --- multi-URL chooser ---
const showUrlChooser = ref(false)
const chooserTitle = ref('')
const chooserUrls = ref<string[]>([])

function openBookmark(b: Bookmark) {
  const urls = (b.urls?.length ? b.urls : [b.url]).filter(Boolean)
  if (!urls.length) return
  if (urls.length === 1) {
    window.open(urls[0], '_blank', 'noopener,noreferrer')
    return
  }
  chooserTitle.value = b.title
  chooserUrls.value = urls
  showUrlChooser.value = true
}
function openChosenUrl(url: string) {
  window.open(url, '_blank', 'noopener,noreferrer')
  showUrlChooser.value = false
}

// --- right-click menu ---
function openContext(b: AdminBookmark, e: MouseEvent) {
  const x = Math.min(e.clientX, window.innerWidth - 210)
  const y = Math.min(e.clientY, window.innerHeight - 200)
  context.value = { x, y, bookmark: b }
}
function onGlobalClick() {
  context.value = null
}
async function copyText(text: string, label: string) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success(`已复制${label}`)
  } catch {
    const ta = document.createElement('textarea')
    ta.value = text
    document.body.appendChild(ta)
    ta.select()
    try {
      document.execCommand('copy')
      ElMessage.success(`已复制${label}`)
    } catch {
      ElMessage.error('复制失败')
    }
    document.body.removeChild(ta)
  }
  context.value = null
}
function contextOpen() {
  const b = context.value?.bookmark
  if (b) openBookmark(b)
  context.value = null
}
function contextCopyUrl() {
  const b = context.value?.bookmark
  if (b) copyText(b.url, '网址')
}
function contextCopyDesc() {
  const b = context.value?.bookmark
  if (!b) return
  // 复制描述只取决于内容是否存在（以及私有描述的登录权限），与卡片上
  // “是否显示描述”的开关无关：关掉显示只是不在卡片上展示，不影响复制。
  const parts: string[] = []
  if (b.public_description) parts.push(b.public_description)
  if (auth.isLoggedIn() && privateDesc(b)) parts.push(privateDesc(b))
  if (!parts.length) {
    ElMessage.warning('该书签暂无描述')
    context.value = null
    return
  }
  copyText(parts.join('\n'), '描述')
}
function contextEdit() {
  const b = context.value?.bookmark
  if (!b) return
  editForm.value = {
    id: b.id,
    title: b.title,
    url: b.url,
    urls: b.urls?.length ? [...b.urls] : [b.url],
    category_id: b.category_id,
    sort_order: b.sort_order,
    is_private: b.is_private,
    public_description: b.public_description,
    private_description: privateDesc(b),
    icon_url: b.icon_url ?? '',
  }
  context.value = null
  showEdit.value = true
}
async function saveEdit() {
  const urls = editForm.value.urls.map((u) => u.trim()).filter(Boolean)
  if (!editForm.value.title.trim() || !urls.length) {
    ElMessage.warning('名称和网址为必填项')
    return
  }
  const { id, ...rest } = editForm.value
  const payload: BookmarkInput = {
    ...rest,
    url: urls[0],
    urls,
    icon_url: rest.icon_url || null,
  }
  editing.value = true
  try {
    const res = await api.updateBookmark(id, payload)
    if (res.code !== 0) {
      ElMessage.error(res.message || '保存失败')
      return
    }
    ElMessage.success('已保存')
    showEdit.value = false
    await loadData()
  } finally {
    editing.value = false
  }
}

// --- drag reorder / move category (logged-in only) ---
const orderedBookmarks = computed<AdminBookmark[]>(() => {
  const result: AdminBookmark[] = []
  const seen = new Set<number>()
  for (const c of flatCategories.value) {
    const items = bookmarks.value
      .filter((b) => b.category_id === c.id)
      .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
    for (const b of items) {
      if (!seen.has(b.id)) {
        seen.add(b.id)
        result.push(b)
      }
    }
  }
  for (const b of bookmarks.value) if (!seen.has(b.id)) result.push(b)
  return result
})

function onDragStart(b: AdminBookmark, e: DragEvent) {
  if (!auth.isLoggedIn()) {
    e.preventDefault()
    return
  }
  draggedId.value = b.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(b.id))
  }
}
function onDragEnd() {
  draggedId.value = null
  draggedCatId.value = null
  dragOverCat.value = null
  dragOverCatRow.value = null
}
function draggedBookmarkId(e: DragEvent): number | null {
  if (draggedId.value != null) return draggedId.value
  const raw = e.dataTransfer?.getData('text/plain')
  const id = Number(raw)
  return Number.isFinite(id) && id > 0 ? id : null
}
async function moveBookmark(movedId: number, targetId: number | null, newCatId: number | null) {
  // 真正更换分组时先弹确认；同组内调整顺序保持原有行为，不提示。
  const movedBookmark = bookmarks.value.find((b) => b.id === movedId)
  if (newCatId != null && movedBookmark && newCatId !== movedBookmark.category_id) {
    const fromName = flatCategories.value.find((c) => c.id === movedBookmark.category_id)?.name ?? '原分组'
    const toName = flatCategories.value.find((c) => c.id === newCatId)?.name ?? '新分组'
    try {
      await ElMessageBox.confirm(
        `确定把书签「${movedBookmark.title}」从「${fromName}」移动到「${toName}」吗？`,
        '更换分组',
        { type: 'warning', confirmButtonText: '确定移动', cancelButtonText: '取消' },
      )
    } catch {
      // 用户取消：放弃本次移动，仅清理拖拽态
      draggedId.value = null
      draggedCatId.value = null
      dragOverCat.value = null
      dragOverCatRow.value = null
      return
    }
  }

  const order = orderedBookmarks.value.map((b) => b.id)
  const from = order.indexOf(movedId)
  if (from < 0) return
  order.splice(from, 1)
  const targetIndex = targetId != null ? order.indexOf(targetId) : -1
  order.splice(targetIndex >= 0 ? targetIndex : order.length, 0, movedId)

  const byId = new Map(bookmarks.value.map((b) => [b.id, b]))
  const counters = new Map<number, number>()
  const items = order.map((id) => {
    const b = byId.get(id)!
    const categoryId = id === movedId && newCatId != null ? newCatId : b.category_id
    const sortOrder = counters.get(categoryId) ?? 0
    counters.set(categoryId, sortOrder + 1)
    return { id, category_id: categoryId, sort_order: sortOrder }
  })
  // Optimistic update — sections re-sorts by sort_order so the order updates at once.
  for (const it of items) {
    const b = byId.get(it.id)
    if (b) {
      b.category_id = it.category_id
      b.sort_order = it.sort_order
    }
  }
  const res = await api.reorderBookmarks(items)
  if (res.code !== 0) {
    ElMessage.error(res.message || '排序保存失败')
    await loadData()
  } else {
    ElMessage.success('已保存排序')
  }
  draggedId.value = null
  dragOverCat.value = null
}
function onDropOnCard(target: AdminBookmark, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  const id = draggedBookmarkId(e)
  if (id == null || id === target.id) return
  const moved = bookmarks.value.find((b) => b.id === id)
  const newCatId = moved && moved.category_id !== target.category_id ? target.category_id : null
  moveBookmark(id, target.id, newCatId)
}
function onDropOnCategory(c: Category, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  if (draggedCatId.value != null) return
  const id = draggedBookmarkId(e)
  if (id == null) return
  moveBookmark(id, null, c.id)
}

// --- category drag reorder (same level only) ---
function onCatDragStart(c: Category, e: DragEvent) {
  if (!auth.isLoggedIn()) {
    e.preventDefault()
    return
  }
  draggedCatId.value = c.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    // Non-numeric marker so bookmark drop handlers cannot mistake it for a bookmark id.
    e.dataTransfer.setData('text/plain', `cat:${c.id}`)
  }
}
function onTreeRowDragOver(c: Category, e: DragEvent) {
  if (draggedCatId.value != null) {
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
    dragOverCatRow.value = c.id
  } else if (auth.isLoggedIn()) {
    dragOverCat.value = c.id
  }
}
function onTreeRowDragLeave(id: number) {
  if (dragOverCatRow.value === id) dragOverCatRow.value = null
  if (dragOverCat.value === id) dragOverCat.value = null
}
async function onTreeRowDrop(target: Category, e: DragEvent) {
  e.preventDefault()
  e.stopPropagation()
  if (draggedCatId.value != null) {
    await reorderCategory(draggedCatId.value, target.id)
    return
  }
  onDropOnCategory(target, e)
}
async function reorderCategory(movedId: number, targetId: number) {
  const moved = flatCategories.value.find((c) => c.id === movedId)
  const target = flatCategories.value.find((c) => c.id === targetId)
  dragOverCatRow.value = null
  draggedCatId.value = null
  if (!moved || !target || movedId === targetId) return
  if (moved.parent_id !== target.parent_id) {
    ElMessage.warning('只能在同一层级内拖动排序')
    return
  }
  const siblings = siblingCategories(target.parent_id).slice()
  const from = siblings.findIndex((c) => c.id === movedId)
  const to = siblings.findIndex((c) => c.id === targetId)
  if (from < 0 || to < 0) return
  siblings.splice(from, 1)
  siblings.splice(to, 0, moved)
  const items = siblings.map((c, i) => ({ id: c.id, parent_id: c.parent_id ?? null, sort_order: i }))
  const res = await api.reorderCategories(items)
  if (res.code !== 0) {
    ElMessage.error(res.message || '分类排序保存失败')
  } else {
    ElMessage.success('分类排序已保存')
  }
  await loadData()
}
</script>

<template>
  <div class="home">
    <!-- full-height left navigation (admin style) -->
    <aside class="side-tree">
      <div class="side-brand" @click="activeCategory = 'all'; keyword = ''" title="NavNext · 下一站导航 — 个人网址收藏与导航管理平台">
        <span class="brand-mark">N</span>
        <span class="side-brand-text">
          <span class="side-brand-name">NavNext</span>
          <span class="side-brand-sub">下一站导航</span>
        </span>
      </div>
      <div class="side-label-row">
        <span class="side-label">分类导航</span>
        <button
          v-if="expandableRootIds.length"
          type="button"
          class="side-fold-btn"
          :title="anyCategoryExpanded ? '折叠全部分类' : '展开全部分类'"
          @click="toggleAllCategories"
        >
          <el-icon><component :is="anyCategoryExpanded ? Fold : Expand" /></el-icon>
          <span>{{ anyCategoryExpanded ? '收起' : '展开' }}</span>
        </button>
      </div>
      <div class="tree-scroll">
        <button
          class="tree-row"
          :class="{ active: activeCategory === 'all' }"
          @click="activeCategory = 'all'; keyword = ''"
          @dragover.prevent="auth.isLoggedIn() && (dragOverCat = 0)"
          @dragleave="dragOverCat = null"
          @drop.prevent="activeCategory = 'all'; dragOverCat = null"
        >
          <span class="tree-arrow placeholder"></span>
          <span class="tree-ico all-ico">▦</span>
          <span class="tree-name">全部</span>
          <span class="tree-count">{{ bookmarks.length }}</span>
        </button>
        <button
          v-for="row in treeRows"
          :key="row.category.id"
          class="tree-row"
          :class="{
            active: activeCategory === row.category.id,
            drop: dragOverCat === row.category.id && draggedCatId == null,
            'cat-over': dragOverCatRow === row.category.id && draggedCatId != null && draggedCatId !== row.category.id,
            dragging: draggedCatId === row.category.id,
          }"
          :style="{ paddingLeft: (10 + row.depth * 16) + 'px' }"
          :draggable="auth.isLoggedIn()"
          @click="selectCategory(row.category)"
          @dragstart="onCatDragStart(row.category, $event)"
          @dragend="onDragEnd"
          @dragover.prevent="onTreeRowDragOver(row.category, $event)"
          @dragleave="onTreeRowDragLeave(row.category.id)"
          @drop="onTreeRowDrop(row.category, $event)"
        >
          <span class="tree-arrow" @click.stop="row.hasChildren && toggleExpand(row.category.id)">
            <el-icon v-if="row.hasChildren" :class="{ expanded: expanded.has(row.category.id) }"><CaretRight /></el-icon>
          </span>
          <span class="tree-ico">
            <span class="ico-letter" :style="{ display: catIcon(row.category).src ? 'none' : 'grid' }">{{ catIcon(row.category).text }}</span>
            <img v-if="catIcon(row.category).src" :src="catIcon(row.category).src!" alt="" referrerpolicy="no-referrer" @error="onIconError" />
          </span>
          <span class="tree-name">{{ row.category.name }}</span>
          <span class="tree-count">{{ countFor(row.category) }}</span>
        </button>
        <div v-if="!categories.length" class="tree-empty">暂无分类</div>
      </div>
      <div class="side-bottom">
        <div v-if="auth.isLoggedIn()" class="tree-tip">提示：拖动书签可排序或移动分类，拖动分类可调整顺序</div>
        <button class="side-link" @click="goAdmin">
          <el-icon><Setting /></el-icon>{{ auth.isLoggedIn() ? '管理后台' : '登录管理' }}
        </button>
      </div>
    </aside>

    <!-- right content area fills the remaining width -->
    <div class="main-area">
      <header class="topbar">
        <div class="topbar-inner">
          <div class="topbar-title" title="个人网址收藏与导航管理平台">NavNext · 下一站导航</div>

          <div class="search-box">
            <el-icon><Search /></el-icon>
            <input
              ref="searchInput"
              v-model="keyword"
              type="text"
              placeholder="搜索书签、网址或标签（支持拼音/首字母）"
              @keyup.esc="keyword = ''"
            />
            <button v-if="keyword" class="search-clear" title="清除搜索" @click="keyword = ''">×</button>
            <kbd v-else>Ctrl K</kbd>
          </div>

          <div class="top-actions">
            <span class="version-badge" :title="`当前版本 v${appVersion}`">v{{ appVersion }}</span>
            <div class="theme-wrap">
              <el-button circle text @click="showThemeMenu = !showThemeMenu">
                <el-icon><Moon v-if="theme.current.mode === 'light'" /><Sunny v-else /></el-icon>
              </el-button>
              <div v-if="showThemeMenu" class="theme-menu" @mouseleave="showThemeMenu = false">
                <button
                  v-for="t in themeList"
                  :key="t.slug"
                  :class="{ active: theme.activeSlug === t.slug }"
                  @click="theme.setTheme(t.slug); showThemeMenu = false"
                >
                  {{ t.name }}
                  <span v-if="theme.activeSlug === t.slug">✓</span>
                </button>
              </div>
            </div>
            <el-dropdown
              v-if="auth.isLoggedIn()"
              trigger="click"
              placement="bottom-end"
              popper-class="account-pop"
              @command="onAccountCommand"
            >
              <button type="button" class="user-chip user-chip-btn" aria-label="账号菜单">
                <span class="user-avatar">{{ (auth.user?.username || 'A').trim().charAt(0).toUpperCase() }}</span>
                <span class="user-chip-name">{{ auth.user?.username }}</span>
                <el-icon class="user-chip-caret"><ArrowDown /></el-icon>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="password" :icon="Key">修改密码</el-dropdown-item>
                  <el-dropdown-item command="logout" :icon="SwitchButton" divided>退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
            <el-button v-else text class="login-btn" @click="showLogin = true">
              <el-icon><User /></el-icon><span>登录</span>
            </el-button>
          </div>
        </div>
      </header>

      <main class="content">
        <nav class="mobile-cats" aria-label="分类导航">
          <button
            class="mobile-chip"
            :class="{ active: activeCategory === 'all' }"
            @click="activeCategory = 'all'; keyword = ''"
          >全部 <span>{{ bookmarks.length }}</span></button>
          <button
            v-for="c in flatCategories"
            :key="c.id"
            class="mobile-chip"
            :class="{ active: activeCategory === c.id }"
            @click="selectCategory(c)"
          >{{ c.name }} <span>{{ countFor(c) }}</span></button>
        </nav>

        <div v-if="loading" class="state-box"><el-icon class="spin"><Loading /></el-icon><p>正在加载...</p></div>

        <template v-else>
          <template v-if="sections.length">
            <section
              v-for="s in sections"
              :key="s.category.id"
              class="section"
              :class="{ 'section-drop': auth.isLoggedIn() && dragOverCat === s.category.id }"
              @dragover.prevent="auth.isLoggedIn() && (dragOverCat = s.category.id)"
              @dragleave="dragOverCat === s.category.id && (dragOverCat = null)"
              @drop="auth.isLoggedIn() && onDropOnCategory(s.category, $event)"
            >
              <div class="section-head">
                <span class="section-ico">
                  <span class="ico-letter" :style="{ display: catIcon(s.category).src ? 'none' : 'grid' }">{{ catIcon(s.category).text }}</span>
                  <img v-if="catIcon(s.category).src" :src="catIcon(s.category).src!" alt="" referrerpolicy="no-referrer" @error="onIconError" />
                </span>
                <h2>{{ s.category.name }}</h2>
                <span v-if="s.category.description" class="section-desc">{{ s.category.description }}</span>
                <span class="section-line"></span>
                <span v-if="auth.isLoggedIn()" class="drop-hint">拖到此处归类</span>
                <span class="section-count">{{ s.items.length }}</span>
              </div>
              <div class="card-grid">
                <article
                  v-for="b in s.items"
                  :key="b.id"
                  class="card"
                  :class="{ draggable: auth.isLoggedIn(), dragging: draggedId === b.id }"
                  :draggable="auth.isLoggedIn()"
                  tabindex="0"
                  role="link"
                  :aria-label="`打开 ${b.title}`"
                  @click="openBookmark(b)"
                  @keydown.enter="openBookmark(b)"
                  @contextmenu.prevent="openContext(b, $event)"
                  @dragstart="onDragStart(b, $event)"
                  @dragend="onDragEnd"
                  @dragover.prevent
                  @drop.stop="onDropOnCard(b, $event)"
                >
                  <div class="card-main">
                    <div class="card-icon">
                      <span class="icon-letter" :style="{ display: iconFor(b).src ? 'none' : 'grid' }">{{ iconFor(b).text }}</span>
                      <img v-if="iconFor(b).src" :src="iconFor(b).src!" alt="" referrerpolicy="no-referrer" @error="onIconError" />
                    </div>
                    <div class="card-body">
                      <div class="card-heading">
                        <el-tooltip
                          :content="b.title"
                          placement="top"
                          :disabled="!titleOverflow[b.id]"
                          :show-after="120"
                          :enterable="false"
                          popper-class="overflow-tip"
                        >
                          <span class="card-title" v-overflow-tip="{ state: titleOverflow, id: b.id }">{{ b.title }}</span>
                        </el-tooltip>
                        <span v-if="b.urls.length > 1" class="url-count-badge">{{ b.urls.length }} 个网址</span>
                        <el-icon v-if="b.is_private" class="private-mark" title="私有书签"><Lock /></el-icon>
                      </div>
                    </div>
                    <el-icon class="card-arrow"><ArrowRight /></el-icon>
                  </div>
                  <el-tooltip
                    v-if="showPublicDesc(b)"
                    :content="b.public_description"
                    placement="top"
                    :disabled="!descOverflow[b.id]"
                    :show-after="120"
                    :enterable="false"
                    popper-class="overflow-tip"
                  >
                    <p class="card-desc" v-overflow-tip="{ state: descOverflow, id: b.id }">{{ b.public_description }}</p>
                  </el-tooltip>
                  <p v-if="showPrivateDesc(b)" class="card-private">
                    <el-icon><Lock /></el-icon>
                    <el-tooltip
                      :content="privateDesc(b)"
                      placement="top"
                      :disabled="!privateOverflow[b.id]"
                      :show-after="120"
                      :enterable="false"
                      popper-class="overflow-tip"
                    >
                      <span
                        class="card-private-text"
                        :data-extra-lines="privateLineMap[b.id]?.truncated ? 'true' : 'false'"
                        v-overflow-tip="{ state: privateOverflow, id: b.id }"
                      >
                        <span
                          v-for="(line, idx) in (privateLineMap[b.id]?.lines ?? [])"
                          :key="idx"
                          class="card-private-line"
                        >{{ line || ' ' }}</span>
                      </span>
                    </el-tooltip>
                  </p>
                  <div v-if="displaySettings.show_tags && b.tags.length" class="card-tags">
                    <el-icon class="tag-icon"><CollectionTag /></el-icon>
                    <span v-for="t in b.tags.slice(0, 3)" :key="t.id" class="tag" :style="t.color ? { color: t.color, borderColor: t.color } : {}">{{ t.name }}</span>
                  </div>
                </article>
              </div>
            </section>
          </template>

          <div v-else-if="bookmarks.length === 0" class="empty-state">
            <div class="empty-icon"><el-icon><LinkIcon /></el-icon></div>
            <h2>还没有任何书签</h2>
            <p>进入管理后台，添加第一个分类和网址吧。</p>
            <el-button type="primary" @click="goAdmin">前往管理后台</el-button>
          </div>

          <div v-else class="state-box"><p>没有匹配“{{ keyword }}”的书签</p></div>
        </template>

        <footer class="footer">
          <span>NavNext · 下一站导航 · 收藏所需，直达所想 · Your Web, Your Way.</span>
          <span class="footer-version" :title="`当前版本 v${appVersion}`">v{{ appVersion }}</span>
        </footer>
      </main>
    </div>

    <!-- right-click menu -->
    <div v-if="context" class="context-menu" :style="{ left: context.x + 'px', top: context.y + 'px' }" @click.stop>
      <button @click="contextOpen"><el-icon><LinkIcon /></el-icon>打开链接</button>
      <button @click="contextCopyUrl"><el-icon><CopyDocument /></el-icon>复制网址</button>
      <button @click="contextCopyDesc"><el-icon><Document /></el-icon>复制描述</button>
      <button v-if="auth.isLoggedIn()" class="ctx-edit" @click="contextEdit"><el-icon><Edit /></el-icon>编辑书签</button>
    </div>

    <!-- front-page login -->
    <el-dialog v-model="showLogin" title="登录 NavNext · 下一站导航" width="min(420px, 94vw)" align-center>
      <el-form size="large" @submit.prevent="onLogin">
        <el-form-item>
          <el-input v-model="loginUser" placeholder="用户名" autocomplete="username" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="loginPass" type="password" placeholder="密码" autocomplete="current-password" show-password @keyup.enter="onLogin" />
        </el-form-item>
        <div class="login-extra">
          <el-checkbox v-model="autoLogin">自动登录（记住本机）</el-checkbox>
          <button class="link-btn" @click="showLogin = false; goAdmin()">前往管理后台 →</button>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="showLogin = false">取消</el-button>
        <el-button type="primary" :loading="loggingIn" @click="onLogin">登录</el-button>
      </template>
    </el-dialog>

    <!-- inline edit -->
    <el-dialog v-model="showEdit" title="编辑书签" width="min(560px, 94vw)" align-center>
      <el-form label-position="top" size="default">
        <el-row :gutter="12">
          <el-col :span="24"><el-form-item label="链接名称"><el-input v-model="editForm.title" /></el-form-item></el-col>
          <el-col :span="24">
            <el-form-item label="网址 URL（可添加多个，点击书签时选择）">
              <div class="edit-url-editor">
                <div v-for="i in editForm.urls.length" :key="i" class="edit-url-row">
                  <el-input v-model="editForm.urls[i - 1]" :placeholder="i === 1 ? 'https://example.com（主网址）' : `备用网址 ${i - 1}`" />
                  <el-button v-if="i > 1" text type="danger" :icon="Delete" title="删除该网址" @click="removeEditUrl(i - 1)" />
                </div>
                <el-button class="edit-url-add" :icon="Plus" @click="addEditUrl">添加网址</el-button>
              </div>
            </el-form-item>
          </el-col>
          <el-col :span="14"><el-form-item label="所属分类">
            <el-select v-model="editForm.category_id" style="width: 100%">
              <el-option v-for="c in flatCategories" :key="c.id" :label="c.name" :value="c.id" />
            </el-select>
          </el-form-item></el-col>
          <el-col :span="10"><el-form-item label="权重"><el-input-number v-model="editForm.sort_order" :min="0" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="24"><el-form-item label="图标链接"><el-input v-model="editForm.icon_url" placeholder="https://.../favicon.ico" /></el-form-item></el-col>
          <el-col :span="24"><el-form-item label="公有描述"><el-input v-model="editForm.public_description" type="textarea" :rows="2" /></el-form-item></el-col>
          <el-col :span="24"><el-form-item label="私有描述（仅登录后可见）"><el-input v-model="editForm.private_description" type="textarea" :rows="2" /></el-form-item></el-col>
          <el-col :span="24"><el-form-item label="私有书签"><el-switch v-model="editForm.is_private" /></el-form-item></el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="showEdit = false">取消</el-button>
        <el-button type="primary" :loading="editing" @click="saveEdit">保存</el-button>
      </template>
    </el-dialog>

    <!-- multi-URL chooser -->
    <el-dialog v-model="showUrlChooser" :title="`选择网址 — ${chooserTitle}`" width="min(460px, 94vw)" align-center>
      <p class="chooser-tip">该书签有多个网址，请选择要打开的一个：</p>
      <div class="url-choice-list">
        <button v-for="(u, i) in chooserUrls" :key="i" class="url-choice" @click="openChosenUrl(u)">
          <el-icon><LinkIcon /></el-icon>
          <span class="url-choice-text">{{ u }}</span>
          <span v-if="i === 0" class="url-choice-main">主</span>
        </button>
      </div>
    </el-dialog>

    <ChangePasswordDialog v-model="passwordOpen" :username="auth.user?.username" />
  </div>
</template>

<style scoped>
.home { display: flex; min-height: 100vh; background: var(--navnext-bg); }

/* ---- full-height left navigation ---- */
.side-tree {
  width: 272px; flex-shrink: 0; height: 100vh; position: sticky; top: 0;
  display: flex; flex-direction: column;
  background:
    radial-gradient(240px 180px at 0% 0%, color-mix(in srgb, var(--navnext-primary) 10%, transparent), transparent 70%),
    var(--navnext-surface);
  border-right: 1px solid var(--navnext-border);
}
.side-brand {
  height: var(--navnext-topbar-h); flex-shrink: 0; display: flex; align-items: center; gap: 11px;
  padding: 0 20px; border: 0; border-bottom: 1px solid var(--navnext-border);
  background: none; color: var(--navnext-text); cursor: pointer;
  text-align: left; transition: background .18s ease;
}
.side-brand:hover { background: var(--navnext-primary-soft); }
.side-brand:hover .brand-mark { transform: scale(1.06) rotate(-3deg); }
.brand-mark {
  width: 34px; height: 34px; flex-shrink: 0; border-radius: 11px;
  background: linear-gradient(135deg, var(--navnext-primary), var(--navnext-accent));
  color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 17px;
  box-shadow: 0 6px 16px color-mix(in srgb, var(--navnext-primary) 32%, transparent);
  transition: transform .18s ease;
}
.side-brand-text { display: flex; flex-direction: column; line-height: 1.15; min-width: 0; }
.side-brand-name { font-weight: 750; font-size: 17px; letter-spacing: -0.4px; }
.side-brand-sub { font-size: 11px; font-weight: 500; color: var(--navnext-text-2); margin-top: 2px; letter-spacing: .04em; }
.side-label-row {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 18px 14px 8px 22px;
}
.side-label {
  font-size: 11px; font-weight: 700;
  letter-spacing: .12em; color: var(--navnext-text-3);
}
.side-fold-btn {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 4px 8px; border: 0; border-radius: 7px; background: none;
  color: var(--navnext-text-3); font-family: inherit; font-size: 11px; font-weight: 600;
  cursor: pointer; transition: color .16s ease, background .16s ease;
}
.side-fold-btn .el-icon { font-size: 12px; }
.side-fold-btn:hover { color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.tree-scroll { flex: 1; overflow-y: auto; padding: 2px 10px 14px; }
.tree-row {
  width: 100%; min-height: 42px; display: flex; align-items: center; gap: 10px;
  padding: 8px 11px; margin: 3px 0; border: 0; border-radius: 11px; background: none;
  color: var(--navnext-text); font-size: 14px; cursor: pointer; text-align: left;
  transition: background .16s ease, color .16s ease, box-shadow .16s ease, transform .16s ease;
}
.tree-row:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.tree-row:active { transform: scale(.985); }
.tree-row.active {
  background: linear-gradient(135deg, #4b63e8, #6b5ae8);
  color: #fff; font-weight: 650;
  box-shadow: 0 8px 20px rgba(75, 99, 232, .32);
}
.tree-row.drop { outline: 2px dashed var(--navnext-primary); outline-offset: -2px; background: var(--navnext-primary-soft); }
.tree-row.cat-over { outline: 2px solid var(--navnext-primary); outline-offset: -2px; }
.tree-row.dragging { opacity: .45; }
.tree-arrow { width: 18px; height: 18px; flex-shrink: 0; display: grid; place-items: center; color: var(--navnext-text-3); font-size: 14px; transition: transform .15s; }
.tree-arrow .expanded { transform: rotate(90deg); }
.tree-arrow.placeholder { visibility: hidden; }
.tree-row.active .tree-arrow { color: inherit; opacity: .85; }
.tree-ico {
  width: 28px; height: 28px; flex-shrink: 0; border-radius: 9px;
  background: var(--navnext-primary-soft); color: var(--navnext-primary);
  display: grid; place-items: center; font-size: 14px; font-weight: 700; overflow: hidden; position: relative;
}
.tree-ico .ico-letter { grid-area: 1 / 1; }
.tree-ico img { grid-area: 1 / 1; width: 100%; height: 100%; object-fit: contain; padding: 3px; }
.tree-ico.all-ico { font-size: 16px; }
.tree-row.active .tree-ico { background: rgba(255, 255, 255, .22); color: #fff; }
.tree-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tree-count {
  font-size: 11px; font-weight: 600; color: var(--navnext-text-3);
  min-width: 22px; text-align: center; padding: 1px 6px; border-radius: 999px;
}
.tree-row:hover .tree-count { color: var(--navnext-primary); background: color-mix(in srgb, var(--navnext-primary) 10%, transparent); }
.tree-row.active .tree-count { color: #fff; background: rgba(255, 255, 255, .2); }
.tree-empty { padding: 14px 12px; font-size: 13px; color: var(--navnext-text-2); }
.side-bottom { padding: 12px; border-top: 1px solid var(--navnext-border); }
.tree-tip {
  margin: 0 2px 8px; padding: 9px 11px; font-size: 11px; line-height: 1.55;
  color: var(--navnext-text-2); background: var(--navnext-surface-2);
  border: 1px dashed var(--navnext-border-strong); border-radius: 10px;
}
.side-link {
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 10px 12px;
  border: 0; background: none; cursor: pointer; border-radius: 10px;
  color: var(--navnext-text-2); font-size: 13px; font-weight: 500;
  transition: background .16s ease, color .16s ease;
}
.side-link:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }

/* ---- right main area ---- */
.main-area { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar {
  position: sticky; top: 0; z-index: 30; flex-shrink: 0;
  background: color-mix(in srgb, var(--navnext-surface) 88%, transparent);
  border-bottom: 1px solid var(--navnext-border);
  backdrop-filter: blur(16px) saturate(1.4);
}
.topbar-inner {
  height: var(--navnext-topbar-h);
  display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); align-items: center;
  gap: 20px; padding: 0 28px;
}
.topbar-title {
  font-size: 14px; font-weight: 650; white-space: nowrap; min-width: 0;
  overflow: hidden; text-overflow: ellipsis; display: flex; align-items: center; gap: 8px;
  color: var(--navnext-text-2);
}
.topbar-title::before {
  content: ''; width: 7px; height: 7px; border-radius: 50%; flex-shrink: 0;
  background: var(--navnext-primary);
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--navnext-primary) 16%, transparent);
}
.version-badge {
  flex-shrink: 0;
  padding: 2px 8px;
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 28%, var(--navnext-border));
  border-radius: 999px;
  background: var(--navnext-primary-soft);
  color: var(--navnext-primary);
  font-size: 10.5px;
  font-weight: 750;
  line-height: 1.5;
  letter-spacing: .02em;
  white-space: nowrap;
}
.search-box {
  width: min(560px, 42vw); height: 42px; padding: 0 12px 0 14px;
  display: flex; align-items: center; gap: 10px;
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
  border-radius: 12px; color: var(--navnext-text-3); font-size: 17px;
  box-shadow: inset 0 1px 2px rgba(23, 27, 38, .03);
  transition: border-color .2s, box-shadow .2s, background .2s;
}
.search-box:focus-within {
  background: var(--navnext-surface);
  border-color: var(--navnext-primary);
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--navnext-primary) 14%, transparent);
  color: var(--navnext-primary);
}
.search-box input {
  flex: 1; min-width: 0; height: 100%; border: 0; outline: 0; background: none;
  font-size: 14px; color: var(--navnext-text);
}
.search-box input::placeholder { color: var(--navnext-text-3); }
.search-box kbd {
  padding: 3px 7px; font-size: 10.5px; font-weight: 600; font-family: inherit; white-space: nowrap;
  border: 1px solid var(--navnext-border-strong); border-radius: 6px; color: var(--navnext-text-2);
  background: var(--navnext-surface); box-shadow: 0 1px 0 var(--navnext-border);
}
.search-clear {
  border: 0; background: none; cursor: pointer; font-size: 20px; line-height: 1;
  color: var(--navnext-text-2); padding: 0 2px; border-radius: 6px;
}
.search-clear:hover { color: var(--navnext-primary); }
.top-actions { justify-self: end; min-width: 0; display: flex; align-items: center; gap: 6px; }
.user-chip {
  display: inline-flex; align-items: center; gap: 7px; font-size: 12.5px; font-weight: 600;
  color: var(--navnext-text); padding: 4px 10px 4px 4px; border-radius: 999px;
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}
.user-chip .el-icon { color: var(--navnext-text-3); }
.user-chip-btn {
  font-family: inherit; cursor: pointer;
  transition: border-color .16s ease, box-shadow .16s ease, background .16s ease;
}
.user-chip-btn:hover, .user-chip-btn:focus-visible {
  border-color: color-mix(in srgb, var(--navnext-primary) 50%, var(--navnext-border));
  background: var(--navnext-surface);
  box-shadow: 0 4px 14px color-mix(in srgb, var(--navnext-primary) 14%, transparent);
}
.user-avatar {
  width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0;
  background: linear-gradient(135deg, #4b63e8, #6b5ae8); color: #fff;
  font-size: 11.5px; font-weight: 750;
}
.user-chip-name { max-width: 110px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.user-chip-caret { font-size: 11px; }
.logout-btn { color: var(--navnext-text-2); }
.logout-btn:hover { color: var(--navnext-danger); }
.login-btn {
  color: var(--navnext-primary); font-weight: 650; border-radius: 10px;
  background: var(--navnext-primary-soft);
}
.login-btn:hover { background: color-mix(in srgb, var(--navnext-primary) 16%, var(--navnext-surface)); }
.theme-wrap { position: relative; }
.theme-menu {
  position: absolute; right: 0; top: 44px; z-index: 40;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 12px; box-shadow: var(--navnext-shadow); padding: 6px; min-width: 132px;
}
.theme-menu button {
  display: flex; justify-content: space-between; width: 100%;
  padding: 9px 10px; border: 0; background: none; cursor: pointer;
  border-radius: 7px; color: var(--navnext-text); font-size: 13px;
}
.theme-menu button:hover { background: var(--navnext-primary-soft); }
.theme-menu button.active { color: var(--navnext-primary); font-weight: 650; background: var(--navnext-primary-soft); }

.content {
  flex: 1; min-width: 0; padding: 28px;
  background:
    radial-gradient(900px 420px at 100% -10%, color-mix(in srgb, var(--navnext-primary) 9%, transparent), transparent 62%),
    radial-gradient(700px 360px at 0% 100%, color-mix(in srgb, var(--navnext-accent) 6%, transparent), transparent 65%),
    var(--navnext-bg);
}

/* Mobile category chips: hidden on desktop, shown when sidebar is collapsed. */
.mobile-cats { display: none; }

.section { margin-bottom: 34px; padding: 4px; border-radius: 16px; transition: background .15s, outline .15s; }
.section.section-drop { background: var(--navnext-primary-soft); outline: 2px dashed var(--navnext-primary); outline-offset: -2px; }
.section-head { display: flex; align-items: center; gap: 11px; margin-bottom: 16px; }
.section-ico {
  width: 32px; height: 32px; flex-shrink: 0; border-radius: 10px;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 14%, var(--navnext-surface)));
  color: var(--navnext-primary); border: 1px solid color-mix(in srgb, var(--navnext-primary) 16%, transparent);
  display: grid; place-items: center; font-size: 15px; font-weight: 700; overflow: hidden; position: relative;
}
.section-ico .ico-letter { grid-area: 1 / 1; }
.section-ico img { grid-area: 1 / 1; width: 100%; height: 100%; object-fit: contain; padding: 4px; }
.section-head h2 { font-size: 18px; font-weight: 750; margin: 0; white-space: nowrap; letter-spacing: -0.01em; }
.section-desc { font-size: 13px; color: var(--navnext-text-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.section-line { flex: 1; height: 1px; min-width: 16px; background: linear-gradient(90deg, var(--navnext-border), transparent); }
.drop-hint { font-size: 11px; color: var(--navnext-primary); background: var(--navnext-surface); padding: 3px 9px; border-radius: 999px; border: 1px solid color-mix(in srgb, var(--navnext-primary) 25%, var(--navnext-border)); }
.section-count {
  font-size: 11px; font-weight: 650; color: var(--navnext-text-2);
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  padding: 2px 9px; border-radius: 999px; min-width: 26px; text-align: center;
}

.card-grid { display: grid; gap: var(--navnext-gap); grid-template-columns: repeat(auto-fill, minmax(252px, 1fr)); }
.card {
  position: relative; min-height: 100px; padding: 16px 16px 13px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: var(--navnext-radius); cursor: pointer;
  display: flex; flex-direction: column; gap: 10px;
  box-shadow: var(--navnext-shadow-sm);
  transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease, background .2s ease;
}
.card::after {
  content: ''; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
  background: linear-gradient(135deg, color-mix(in srgb, var(--navnext-primary) 7%, transparent), transparent 45%);
  opacity: 0; transition: opacity .2s ease;
}
.card:hover, .card:focus-visible {
  transform: translateY(-3px); box-shadow: var(--navnext-shadow-hover);
  border-color: color-mix(in srgb, var(--navnext-primary) 55%, var(--navnext-border));
}
.card:hover::after, .card:focus-visible::after { opacity: 1; }
.card:focus-visible { outline: 2px solid var(--navnext-primary); outline-offset: 2px; }
.card > * { position: relative; z-index: 1; }
.card.draggable { cursor: grab; }
.card.draggable:active { cursor: grabbing; }
.card.dragging { opacity: .45; transform: scale(.98); }
.card-main { display: flex; gap: 12px; align-items: center; }
.card-icon {
  position: relative; width: 38px; height: 38px; flex-shrink: 0; border-radius: 11px;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 12%, var(--navnext-surface)));
  color: var(--navnext-primary);
  display: grid; place-items: center; font-weight: 750; font-size: 18px; overflow: hidden;
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--navnext-primary) 10%, transparent);
  transition: transform .2s ease;
}
.card:hover .card-icon { transform: scale(1.04); }
.card-icon .icon-letter { grid-area: 1 / 1; }
.card-icon img { grid-area: 1 / 1; width: 100%; height: 100%; object-fit: contain; padding: 6px; background: var(--navnext-surface); }
.card-icon.small { width: 34px; height: 34px; font-size: 14px; border-radius: 9px; }
.card-body { min-width: 0; flex: 1; }
.card-heading { display: flex; align-items: flex-start; gap: 6px; min-width: 0; }
.card-title {
  flex: 1; min-width: 0;
  font-size: 17px; font-weight: 700; line-height: 1.4; letter-spacing: -0.01em;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  word-break: break-word;
}
.private-mark { color: var(--navnext-warning); font-size: 13px; flex-shrink: 0; margin-top: 3px; }
.card-desc {
  margin: 0; font-size: 12.5px; color: var(--navnext-text-2); line-height: 1.55;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
  word-break: break-word;
}
.card-private {
  margin: 0; padding: 6px 9px; font-size: 11.5px; line-height: 1.5;
  color: color-mix(in srgb, var(--navnext-warning) 65%, var(--navnext-text-2));
  background: color-mix(in srgb, var(--navnext-warning) 2%, var(--navnext-surface));
  border: 1px solid color-mix(in srgb, var(--navnext-warning) 7%, transparent);
  border-left: 3px solid color-mix(in srgb, var(--navnext-warning) 38%, transparent);
  border-radius: 8px; display: flex; gap: 6px; align-items: flex-start;
}
.card-private .el-icon { flex-shrink: 0; margin-top: 2px; }
.card-private-text {
  flex: 1; min-width: 0;
  display: block;
}
.card-private-line {
  display: block;
  white-space: pre;
  overflow: hidden;
  text-overflow: ellipsis;
  line-height: 1.5;
  min-height: 1.5em;
}
:global(.overflow-tip.el-popper) {
  max-width: min(320px, 88vw);
  padding: 8px 11px;
  font-size: 12.5px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  text-align: left;
}
.card-arrow {
  width: 28px; height: 28px; border-radius: 9px; flex-shrink: 0;
  display: grid; place-items: center; font-size: 13px;
  color: var(--navnext-primary); background: var(--navnext-primary-soft);
  opacity: 0; transform: translateX(-4px); transition: opacity .2s ease, transform .2s ease;
}
.card:hover .card-arrow, .card:focus-visible .card-arrow { opacity: 1; transform: translateX(0); }
.card-tags {
  display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
  padding-top: 9px; border-top: 1px dashed var(--navnext-border);
}
.tag-icon { font-size: 12px; color: var(--navnext-text-3); }
.tag {
  font-size: 10.5px; font-weight: 500; padding: 2px 9px; border-radius: 999px;
  border: 1px solid var(--navnext-border); color: var(--navnext-text-2);
  background: var(--navnext-surface-2); line-height: 1.5;
  transition: border-color .16s ease, color .16s ease;
}
.card:hover .tag { border-color: var(--navnext-border-strong); }

.state-box { text-align: center; padding: 80px 20px; color: var(--navnext-text-2); font-size: 14px; }
.state-box .spin { font-size: 28px; color: var(--navnext-primary); animation: rotating 1.2s linear infinite; }
@keyframes rotating { to { transform: rotate(360deg); } }
.empty-state { text-align: center; padding: 90px 20px; }
.empty-icon {
  width: 76px; height: 76px; margin: 0 auto 20px; border-radius: 22px;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 14%, var(--navnext-surface)));
  color: var(--navnext-primary); border: 1px solid color-mix(in srgb, var(--navnext-primary) 18%, transparent);
  display: grid; place-items: center; font-size: 34px;
  box-shadow: 0 12px 28px color-mix(in srgb, var(--navnext-primary) 16%, transparent);
}
.empty-state h2 { margin: 0 0 8px; font-size: 21px; letter-spacing: -0.01em; }
.empty-state p { margin: 0 0 24px; color: var(--navnext-text-2); font-size: 14px; }
.footer {
  display: flex; align-items: center; justify-content: center; gap: 8px; flex-wrap: wrap;
  text-align: center; color: var(--navnext-text-3); font-size: 12px;
  padding: 44px 0 8px; letter-spacing: .02em;
}
.footer-version {
  padding: 2px 8px; border: 1px solid var(--navnext-border); border-radius: 999px;
  background: var(--navnext-surface-2); color: var(--navnext-text-2);
  font-weight: 650; line-height: 1.5; white-space: nowrap;
}

.context-menu {
  position: fixed; z-index: 200; min-width: 176px; padding: 6px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 12px; box-shadow: 0 16px 42px rgba(15, 20, 35, .2);
}
.context-menu button {
  width: 100%; display: flex; align-items: center; gap: 9px;
  padding: 9px 10px; border: 0; border-radius: 8px; background: none;
  color: var(--navnext-text); font-size: 13px; cursor: pointer; text-align: left;
  transition: background .15s ease, color .15s ease;
}
.context-menu button:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.context-menu button.ctx-edit { color: var(--navnext-primary); font-weight: 650; }

.login-extra { display: flex; align-items: center; justify-content: space-between; margin-top: 4px; }
.edit-url-editor { width: 100%; display: flex; flex-direction: column; gap: 8px; }
.edit-url-row { display: flex; align-items: center; gap: 6px; }
.edit-url-row .el-input { flex: 1; }
.edit-url-add { align-self: flex-start; }
.chooser-tip { margin: 0 0 12px; font-size: 13px; color: var(--navnext-text-2); }
.url-choice-list { display: flex; flex-direction: column; gap: 8px; }
.url-choice {
  display: flex; align-items: center; gap: 10px; width: 100%;
  padding: 11px 12px; border: 1px solid var(--navnext-border); border-radius: 10px;
  background: var(--navnext-surface-2); color: var(--navnext-text);
  cursor: pointer; text-align: left; font-size: 13px;
  transition: border-color .16s ease, background .16s ease;
}
.url-choice:hover { border-color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.url-choice-text { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.url-choice-main { font-size: 11px; padding: 1px 7px; border-radius: 999px; background: var(--navnext-primary); color: #fff; }
.url-count-badge { font-size: 10px; font-weight: 600; color: var(--navnext-primary); border: 1px solid color-mix(in srgb, var(--navnext-primary) 35%, transparent); background: var(--navnext-primary-soft); border-radius: 999px; padding: 1px 6px; flex-shrink: 0; margin-top: 2px; }
.link-btn { border: 0; background: none; color: var(--navnext-primary); font-size: 12px; cursor: pointer; }
.link-btn:hover { text-decoration: underline; }

@media (max-width: 1180px) {
  .topbar-title { display: none; }
  .topbar-inner { grid-template-columns: 1fr auto; }
  .search-box { width: 100%; justify-self: start; }
  .top-actions { justify-self: end; }
}
@media (max-width: 1100px) {
  .login-btn span { display: none; }
  .login-btn { padding: 8px 10px; }
}
@media (max-width: 900px) {
  .side-tree { width: 232px; }
  .content { padding: 22px; }
}
@media (max-width: 700px) {
  .side-tree { display: none; }
  .user-chip-name, .user-chip-caret { display: none; }
  .user-chip { padding: 3px; border: 0; background: none; }
  .topbar-inner { grid-template-columns: minmax(0, 1fr) auto; gap: 10px; padding: 0 14px; }
  .search-box { width: 100%; height: 40px; }
  .search-box kbd { display: none; }
  .content { padding: 14px 14px 22px; }
  .mobile-cats {
    display: flex; gap: 8px; overflow-x: auto; padding: 2px 2px 12px;
    margin: 0 -2px 6px; scrollbar-width: none; -webkit-overflow-scrolling: touch;
  }
  .mobile-cats::-webkit-scrollbar { display: none; }
  .mobile-chip {
    flex-shrink: 0; display: inline-flex; align-items: center; gap: 6px;
    min-height: 38px; padding: 7px 13px; border-radius: 999px;
    border: 1px solid var(--navnext-border); background: var(--navnext-surface);
    color: var(--navnext-text-2); font-size: 13px; font-weight: 550; cursor: pointer;
    box-shadow: var(--navnext-shadow-sm);
  }
  .mobile-chip span { font-size: 11px; color: var(--navnext-text-3); font-weight: 600; }
  .mobile-chip.active {
    background: linear-gradient(135deg, #4b63e8, #6b5ae8);
    border-color: transparent; color: #fff; font-weight: 650;
    box-shadow: 0 6px 16px rgba(75, 99, 232, .28);
  }
  .mobile-chip.active span { color: inherit; opacity: .8; }
  .section-head { gap: 8px; margin-bottom: 12px; }
  .section-head h2 { font-size: 16.5px; }
  .section-desc { display: none; }
  .section-count { margin-left: auto; }
  .card-grid { grid-template-columns: 1fr; gap: 12px; }
  .card { min-height: 88px; padding: 14px 14px 12px; }
  .card-arrow { display: none; }
  .section { margin-bottom: 26px; padding: 0; }
  .footer { padding-top: 28px; }
}
</style>
