<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Plus, Edit, Delete, MagicStick, Search, Upload, Download, Folder, FolderAdd, DocumentAdd,
  Tools, Loading, CaretRight, Top, Bottom, Expand, Fold,
} from '@element-plus/icons-vue'
import { api } from '@/services/api'
import { assetUrl } from '@/utils/assetUrl'
import type { AdminBookmark, BookmarkInput, Category, OnenavCategory, Tag } from '@/types/models'

interface TreeRow {
  key: string
  type: 'category' | 'bookmark'
  id: number
  depth: number
  category?: Category
  bookmark?: AdminBookmark
  hasChildren?: boolean
  expanded?: boolean
  subCount?: number
  bookmarkCount?: number
  /** For each ancestor level, whether that ancestor has following siblings (drives the vertical guide line). */
  ancestors?: boolean[]
  /** Whether this row is the last visible child among its siblings (drives the elbow guide line). */
  isLast?: boolean
}

const bookmarks = ref<AdminBookmark[]>([])
const categories = ref<Category[]>([])
const tags = ref<Tag[]>([])
const loading = ref(true)
const route = useRoute()
const router = useRouter()
const keyword = ref('')
// 可见性筛选：all=全部，public=公开，private=私有（可由仪表盘 ?private=1 进入）
const visibility = ref<'all' | 'public' | 'private'>(
  route.query.private === '1' ? 'private' : route.query.private === 'public' ? 'public' : 'all',
)
watch(
  () => route.query.private,
  (val) => {
    visibility.value = val === '1' ? 'private' : val === 'public' ? 'public' : 'all'
  },
)
function setVisibility(val: 'all' | 'public' | 'private') {
  visibility.value = val
  // 同步 URL 查询参数，便于刷新/分享保持筛选
  const query = { ...route.query }
  if (val === 'private') query.private = '1'
  else if (val === 'public') query.private = 'public'
  else delete query.private
  router.replace({ path: '/admin/bookmarks', query })
}

// --- selection state (bookmarks and categories are selected independently) ---
const selectedBookmarkIds = ref<Set<number>>(new Set())
const selectedCategoryIds = ref<Set<number>>(new Set())

watch([keyword, visibility], () => {
  selectedBookmarkIds.value = new Set()
  selectedCategoryIds.value = new Set()
})

function selectedIds(): number[] { return [...selectedBookmarkIds.value] }
function selectedCatIds(): number[] { return [...selectedCategoryIds.value] }
function clearBookmarkSelection() { selectedBookmarkIds.value = new Set() }
function clearCategorySelection() { selectedCategoryIds.value = new Set() }
function toggleBookmarkSel(id: number) {
  const next = new Set(selectedBookmarkIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selectedBookmarkIds.value = next
}

/** 某分类的全部子孙分类 id（不含自身）。 */
function descendantCatIds(id: number): number[] {
  const out: number[] = []
  const find = (cats: Category[]): Category | undefined => {
    for (const c of cats) {
      if (c.id === id) return c
      const hit = find(c.children ?? [])
      if (hit) return hit
    }
    return undefined
  }
  const collect = (node: Category) => {
    for (const child of node.children ?? []) {
      out.push(child.id)
      collect(child)
    }
  }
  const node = find(categories.value)
  if (node) collect(node)
  return out
}

/** 分类子树（自身+子孙）下的全部书签 id。 */
function subtreeBookmarkIds(id: number): number[] {
  const catSet = new Set([id, ...descendantCatIds(id)])
  const out: number[] = []
  for (const [cid, list] of bookmarksByCat.value) {
    if (catSet.has(cid)) for (const b of list) out.push(b.id)
  }
  return out
}

/** 分类子树是否全部选中（自身、子孙分类与子树内书签都在各自选中集合中）。 */
function isCategoryFullySelected(id: number): boolean {
  const cats = [id, ...descendantCatIds(id)]
  if (!cats.every((cid) => selectedCategoryIds.value.has(cid))) return false
  return subtreeBookmarkIds(id).every((bid) => selectedBookmarkIds.value.has(bid))
}

/** 分类子树是否部分选中（有选中项但未全选）。 */
function isCategoryIndeterminate(id: number): boolean {
  const cats = [id, ...descendantCatIds(id)]
  const any = cats.some((cid) => selectedCategoryIds.value.has(cid))
    || subtreeBookmarkIds(id).some((bid) => selectedBookmarkIds.value.has(bid))
  return any && !isCategoryFullySelected(id)
}

/** 勾选/取消一个分类时，级联选中/取消其整棵子树（子分类 + 其下全部书签）。 */
function toggleCategorySel(id: number) {
  const select = !isCategoryFullySelected(id)
  const nextCats = new Set(selectedCategoryIds.value)
  const nextBms = new Set(selectedBookmarkIds.value)
  for (const cid of [id, ...descendantCatIds(id)]) {
    if (select) nextCats.add(cid)
    else nextCats.delete(cid)
  }
  for (const bid of subtreeBookmarkIds(id)) {
    if (select) nextBms.add(bid)
    else nextBms.delete(bid)
  }
  selectedCategoryIds.value = nextCats
  selectedBookmarkIds.value = nextBms
}

// --- tree expansion state (persisted per browser) ---
const EXPAND_KEY = 'navnext_admin_expanded_categories'
const expandedIds = ref<Set<number>>(new Set())
const expandedInitialized = ref(false)
function readExpanded(): Set<number> | null {
  try {
    const raw = localStorage.getItem(EXPAND_KEY)
    if (raw) {
      const arr = JSON.parse(raw)
      if (Array.isArray(arr)) {
        return new Set(arr.filter((n) => typeof n === 'number'))
      }
    }
  } catch { /* ignore */ }
  return null
}
function persistExpanded() {
  try {
    localStorage.setItem(EXPAND_KEY, JSON.stringify([...expandedIds.value]))
  } catch { /* ignore */ }
}
function toggleCategory(c: Category) {
  const next = new Set(expandedIds.value)
  if (next.has(c.id)) next.delete(c.id)
  else next.add(c.id)
  expandedIds.value = next
  persistExpanded()
}

// --- batch state ---
const batchBusy = ref(false)
const identifyingIds = reactive(new Set<number>())
const batchIdentifying = ref(false)
const identifyOpen = ref(false)
const identifyKeepExisting = ref(true)
const identifyProgress = reactive({ done: 0, total: 0 })
const moveOpen = ref(false)
const batchMoveTarget = ref(0)
const editBatchOpen = ref(false)
const batchEdit = reactive({
  privacy: '' as '' | 'public' | 'private',
  setSort: false, sortOrder: 0 as number,
  setDesc: false, description: '',
  addTagIds: [] as number[], removeTagIds: [] as number[],
})

// --- category batch state ---
const catMoveOpen = ref(false)
const catMoveParent = ref<number | null>(null)
const catEditOpen = ref(false)
const catEdit = reactive({ privacy: '' as '' | 'public' | 'private', setSort: false, sortOrder: 0 as number })
const catDeleteOpen = ref(false)
const catDeleteMode = ref<'move' | 'cascade'>('move')
const catDeleteTarget = ref<number | null>(null)

// --- bookmark dialog state ---
const dialogOpen = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const identifying = ref(false)
const uploadingIcon = ref(false)
const iconInput = ref<HTMLInputElement | null>(null)

// --- category dialog state ---
const catDialogOpen = ref(false)
const catEditingId = ref<number | null>(null)
const catSaving = ref(false)
const catUploadingIcon = ref(false)
const catIconInput = ref<HTMLInputElement | null>(null)

// --- import / export state ---
const importOpen = ref(false)
const importFile = ref<File | null>(null)
const importing = ref(false)
const importInput = ref<HTMLInputElement | null>(null)
const exporting = ref(false)

const form = reactive({
  title: '', urls: [''] as string[], category_id: 0 as number,
  sort_order: 0, is_private: false, public_description: '',
  private_description: '', icon_path: '', icon_url: '', tag_ids: [] as number[],
  tag_names: [] as string[],
})
const catForm = reactive({
  name: '', description: '', parent_id: null as number | null,
  sort_order: 0, is_public: true, icon: '',
})

function addUrl() { form.urls.push('') }
function removeUrl(index: number) {
  if (form.urls.length > 1) form.urls.splice(index, 1)
}

/** 带缩进前缀的分类下拉列表 */
const flatCategories = computed(() => {
  const out: Category[] = []
  const walk = (nodes: Category[], depth = 0) => {
    for (const n of nodes) {
      out.push({ ...n, name: `${'— '.repeat(depth)}${n.name}` })
      if (n.children?.length) walk(n.children, depth + 1)
    }
  }
  walk(categories.value)
  return out
})
/** 所有原始分类节点（无缩进前缀） */
const allFlat = computed(() => {
  const out: Category[] = []
  const walk = (nodes: Category[]) => { for (const n of nodes) { out.push(n); if (n.children?.length) walk(n.children) } }
  walk(categories.value)
  return out
})
const categoryName = (id: number) => flatCategories.value.find((c) => c.id === id)?.name.replace(/^— /, '') ?? '未分类'

const bookmarksByCat = computed(() => {
  const map = new Map<number, AdminBookmark[]>()
  for (const b of bookmarks.value) {
    const list = map.get(b.category_id)
    if (list) list.push(b)
    else map.set(b.category_id, [b])
  }
  for (const list of map.values()) list.sort((a, b) => b.sort_order - a.sort_order || a.id - b.id)
  return map
})

const keywordLower = computed(() => keyword.value.trim().toLowerCase())
const hasFilter = computed(() => keywordLower.value !== '' || visibility.value !== 'all')

function bookmarkMatches(b: AdminBookmark): boolean {
  if (visibility.value === 'private' && !b.is_private) return false
  if (visibility.value === 'public' && b.is_private) return false
  const q = keywordLower.value
  if (!q) return true
  return (b.title ?? '').toLowerCase().includes(q)
    || (b.url ?? '').toLowerCase().includes(q)
    || (b.urls ?? []).some((u) => u.toLowerCase().includes(q))
    || (b.public_description ?? '').toLowerCase().includes(q)
}

const matchedByCat = computed(() => {
  if (!hasFilter.value) return bookmarksByCat.value
  const map = new Map<number, AdminBookmark[]>()
  for (const [cid, list] of bookmarksByCat.value) {
    const filtered = list.filter(bookmarkMatches)
    if (filtered.length) map.set(cid, filtered)
  }
  return map
})

const filteredCount = computed(() => {
  let total = 0
  for (const list of matchedByCat.value.values()) total += list.length
  return total
})

/** Categories that should be shown while filtering (own or descendant bookmarks match). */
const includedCatIds = computed<Set<number> | null>(() => {
  if (!hasFilter.value) return null
  const set = new Set<number>()
  const walk = (nodes: Category[]): boolean => {
    let any = false
    for (const c of nodes) {
      const own = (matchedByCat.value.get(c.id)?.length ?? 0) > 0
      const child = walk(c.children ?? [])
      if (own || child) { set.add(c.id); any = true }
    }
    return any
  }
  walk(categories.value)
  return set
})

const treeRows = computed<TreeRow[]>(() => {
  const rows: TreeRow[] = []
  const filterSet = includedCatIds.value
  const forceExpand = hasFilter.value
  const isIncluded = (c: Category) => !filterSet || filterSet.has(c.id)
  const walk = (nodes: Category[], depth: number, ancestors: boolean[]) => {
    const visible = nodes.filter(isIncluded)
    visible.forEach((c, index) => {
      const isLast = index === visible.length - 1
      const subcats = (c.children ?? []).filter(isIncluded)
      const bs = matchedByCat.value.get(c.id) ?? []
      const hasChildren = subcats.length > 0 || bs.length > 0
      const expanded = forceExpand || expandedIds.value.has(c.id)
      rows.push({
        key: `c-${c.id}`, type: 'category', id: c.id, depth, category: c,
        hasChildren, expanded, isLast, ancestors,
        subCount: c.children?.length ?? 0,
        bookmarkCount: bookmarksByCat.value.get(c.id)?.length ?? 0,
      })
      if (hasChildren && expanded) {
        const childAncestors = [...ancestors, !isLast]
        walk(subcats, depth + 1, childAncestors)
        bs.forEach((b, bi) => {
          rows.push({
            key: `b-${b.id}`, type: 'bookmark', id: b.id, depth: depth + 1, bookmark: b,
            isLast: bi === bs.length - 1, ancestors: childAncestors,
          })
        })
      }
    })
  }
  walk(categories.value, 0, [])
  return rows
})

/** 全选：覆盖全部书签与全部分类（不受搜索/展开状态影响）。 */
const allBookmarkIds = computed(() => bookmarks.value.map((b) => b.id))
const allCatIds = computed(() => allFlat.value.map((c) => c.id))
const hasAnyItem = computed(() => allBookmarkIds.value.length > 0 || allCatIds.value.length > 0)
const allSelected = computed(
  () => hasAnyItem.value
    && allBookmarkIds.value.every((id) => selectedBookmarkIds.value.has(id))
    && allCatIds.value.every((id) => selectedCategoryIds.value.has(id)),
)
const someSelected = computed(
  () => selectedBookmarkIds.value.size > 0 || selectedCategoryIds.value.size > 0,
)
function toggleSelectAll(val: string | number | boolean) {
  if (val) {
    selectedBookmarkIds.value = new Set(allBookmarkIds.value)
    selectedCategoryIds.value = new Set(allCatIds.value)
  } else {
    selectedBookmarkIds.value = new Set()
    selectedCategoryIds.value = new Set()
  }
}

const expandableIds = computed(() => {
  const ids: number[] = []
  for (const c of allFlat.value) {
    const hasSub = !!(c.children && c.children.length)
    const hasBm = (bookmarksByCat.value.get(c.id)?.length ?? 0) > 0
    if (hasSub || hasBm) ids.push(c.id)
  }
  return ids
})
const allExpanded = computed(
  () => expandableIds.value.length > 0 && expandableIds.value.every((id) => expandedIds.value.has(id)),
)
function toggleAllExpand() {
  expandedIds.value = allExpanded.value ? new Set() : new Set(expandableIds.value)
  persistExpanded()
}

function pruneSelection() {
  const bmIds = new Set(bookmarks.value.map((b) => b.id))
  const catIds = new Set(allFlat.value.map((c) => c.id))
  selectedBookmarkIds.value = new Set([...selectedBookmarkIds.value].filter((id) => bmIds.has(id)))
  selectedCategoryIds.value = new Set([...selectedCategoryIds.value].filter((id) => catIds.has(id)))
}

async function load() {
  loading.value = true
  try {
    const [b, c, t] = await Promise.all([api.adminBookmarks(), api.adminCategories(true), api.adminTags()])
    bookmarks.value = b.code === 0 && b.data ? b.data : []
    categories.value = c.code === 0 && c.data ? c.data : []
    tags.value = t.code === 0 && t.data ? t.data : []
    if (!expandedInitialized.value) {
      const saved = readExpanded()
      expandedIds.value = saved ?? new Set(categories.value.map((cat) => cat.id))
      expandedInitialized.value = true
    }
    pruneSelection()
  } finally {
    loading.value = false
  }
}
onMounted(load)

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return '—'
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

type IconLike = { icon_path?: string | null; icon_url?: string | null }
function iconSrc(item: IconLike): string {
  if (item.icon_path) return assetUrl(item.icon_path)
  return item.icon_url || ''
}
function onIconError(e: Event) {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
}

// ================= categories =================
const catIconPresets = ['📁', '🌐', '💼', '🤖', '🎮', '📚', '🔧', '💡', '⭐', '🔒']
function catIconSrc(icon: string | null): string {
  if (!icon) return ''
  if (icon.startsWith('data/') || icon.startsWith('/data/')) return assetUrl(icon)
  if (/^https?:\/\//i.test(icon)) return icon
  return ''
}
function isCatImageIcon(icon: string | null): boolean {
  return !!catIconSrc(icon) || /\.(png|jpe?g|gif|svg|webp|ico)$/i.test(icon ?? '')
}
const disabledCatParentIds = computed(() => {
  const ids = new Set<number>()
  if (!catEditingId.value) return ids
  ids.add(catEditingId.value)
  let changed = true
  while (changed) {
    changed = false
    for (const c of allFlat.value) {
      if (c.parent_id != null && ids.has(c.parent_id) && !ids.has(c.id)) {
        ids.add(c.id)
        changed = true
      }
    }
  }
  return ids
})

function openCatCreate(parentId: number | null = null) {
  catEditingId.value = null
  Object.assign(catForm, { name: '', description: '', parent_id: parentId, sort_order: 0, is_public: true, icon: '' })
  catDialogOpen.value = true
}
function openCatEdit(c: Category) {
  const original = allFlat.value.find((x) => x.id === c.id) ?? c
  catEditingId.value = original.id
  Object.assign(catForm, {
    name: original.name.replace(/^— /, ''), description: original.description,
    parent_id: original.parent_id, sort_order: original.sort_order,
    is_public: original.is_public, icon: original.icon ?? '',
  })
  catDialogOpen.value = true
}
function catPickIcon() { catIconInput.value?.click() }
async function onCatIconFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  catUploadingIcon.value = true
  try {
    const res = await api.uploadCategoryIcon(file)
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '图标上传失败'); return }
    catForm.icon = res.data.icon_path
    ElMessage.success('图标已上传')
  } finally {
    catUploadingIcon.value = false
    input.value = ''
  }
}
async function saveCat() {
  if (!catForm.name.trim()) { ElMessage.warning('请输入分类名称'); return }
  catSaving.value = true
  const data = {
    name: catForm.name, description: catForm.description, parent_id: catForm.parent_id,
    sort_order: catForm.sort_order, is_public: catForm.is_public, icon: catForm.icon || null,
  }
  const res = catEditingId.value
    ? await api.updateCategory(catEditingId.value, data)
    : await api.createCategory(data)
  catSaving.value = false
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success('已保存')
  catDialogOpen.value = false
  if (catForm.parent_id) {
    const next = new Set(expandedIds.value)
    next.add(catForm.parent_id)
    expandedIds.value = next
    persistExpanded()
  }
  await load()
}

/** 同级上移 / 下移：重排后统一写入同级 sort_order 并持久化 */
async function moveCat(c: Category, direction: 'up' | 'down') {
  const parent = c.parent_id ?? null
  const siblings = allFlat.value
    .filter((x) => (x.parent_id ?? null) === parent)
    .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id)
  const index = siblings.findIndex((x) => x.id === c.id)
  const target = direction === 'up' ? index - 1 : index + 1
  if (index < 0 || target < 0 || target >= siblings.length) return
  const moved = siblings.splice(index, 1)[0]
  siblings.splice(target, 0, moved)
  const items = siblings.map((s, i) => ({
    id: s.id, category_id: s.parent_id ?? 0, parent_id: s.parent_id, sort_order: i,
  }))
  const res = await api.reorderCategories(items)
  if (res.code !== 0) { ElMessage.error(res.message || '排序失败'); return }
  ElMessage.success('排序已更新')
  await load()
}

async function removeCat(c: Category) {
  try {
    await ElMessageBox.confirm(`删除分类「${c.name}」？其下书签可选择转移到其他分类。`, '确认删除', { type: 'warning' })
  } catch { return }
  let target: number | undefined
  if (allFlat.value.length > 1) {
    try {
      const { value } = await ElMessageBox.prompt('输入接收书签的分类 ID（留空则转移到上级；含书签时必填）', '转移书签', {
        inputPattern: /^\d*$/, inputErrorMessage: '请输入数字 ID', confirmButtonText: '确定', cancelButtonText: '直接级联删除',
      })
      target = value ? Number(value) : undefined
    } catch { /* user chose cascade */ }
  }
  const res = await api.deleteCategory(c.id, target ? 'move' : 'cascade', target)
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success('已删除')
  await load()
}

/** 选中的分类及其子孙，作为移动/删除目标时排除，避免形成环或自删除 */
const selectedCatsWithDescendants = computed<Set<number>>(() => {
  const ids = new Set(selectedCatIds())
  let changed = true
  while (changed) {
    changed = false
    for (const c of allFlat.value) {
      if (c.parent_id != null && ids.has(c.parent_id) && !ids.has(c.id)) { ids.add(c.id); changed = true }
    }
  }
  return ids
})

function openCatBatchMove() {
  if (!selectedCategoryIds.value.size) { ElMessage.warning('请先选择分类'); return }
  catMoveParent.value = null
  catMoveOpen.value = true
}
async function confirmCatBatchMove() {
  const ids = selectedCatIds()
  batchBusy.value = true
  try {
    const res = await api.batchMoveCategories(ids, catMoveParent.value)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已移动 ${ids.length} 个分类`)
    catMoveOpen.value = false
    clearCategorySelection()
    await load()
  } finally { batchBusy.value = false }
}

function openCatBatchEdit() {
  if (!selectedCategoryIds.value.size) { ElMessage.warning('请先选择分类'); return }
  Object.assign(catEdit, { privacy: '', setSort: false, sortOrder: 0 })
  catEditOpen.value = true
}
async function confirmCatBatchEdit() {
  const ids = selectedCatIds()
  const changes: { is_public?: boolean; sort_order?: number } = {}
  if (catEdit.privacy) changes.is_public = catEdit.privacy === 'public'
  if (catEdit.setSort) changes.sort_order = catEdit.sortOrder
  if (!Object.keys(changes).length) { ElMessage.warning('请至少设置一项要修改的内容'); return }
  batchBusy.value = true
  try {
    const res = await api.batchUpdateCategories(ids, changes)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已修改 ${ids.length} 个分类`)
    catEditOpen.value = false
    clearCategorySelection()
    await load()
  } finally { batchBusy.value = false }
}

function openCatBatchDelete() {
  if (!selectedCategoryIds.value.size) { ElMessage.warning('请先选择分类'); return }
  catDeleteMode.value = 'move'
  catDeleteTarget.value = null
  catDeleteOpen.value = true
}
async function confirmCatBatchDelete() {
  const ids = selectedCatIds()
  const target = catDeleteMode.value === 'move' ? (catDeleteTarget.value ?? undefined) : undefined
  batchBusy.value = true
  try {
    const res = await api.batchDeleteCategories(ids, catDeleteMode.value, target)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已删除 ${ids.length} 个分类`)
    catDeleteOpen.value = false
    clearCategorySelection()
    await load()
  } finally { batchBusy.value = false }
}

async function catBatchRecognize() {
  const ids = selectedCatIds()
  if (!ids.length) { ElMessage.warning('请先选择分类'); return }
  batchBusy.value = true
  try {
    const res = await api.batchRecognizeCategories(ids)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已为 ${res.data?.updated ?? 0} 个分类补全图标（仅识别未设置图标的分类）`)
    clearCategorySelection()
    await load()
  } finally { batchBusy.value = false }
}

// ================= bookmarks =================
function openCreate(categoryId?: number) {
  editingId.value = null
  Object.assign(form, {
    title: '', urls: [''], category_id: categoryId ?? flatCategories.value[0]?.id ?? 0,
    sort_order: 0, is_private: false, public_description: '',
    private_description: '', icon_path: '', icon_url: '', tag_ids: [], tag_names: [],
  })
  dialogOpen.value = true
}
function openEdit(b: AdminBookmark) {
  editingId.value = b.id
  Object.assign(form, {
    title: b.title, urls: b.urls?.length ? [...b.urls] : [b.url], category_id: b.category_id,
    sort_order: b.sort_order, is_private: b.is_private, public_description: b.public_description,
    private_description: b.private_description, icon_path: b.icon_path ?? '', icon_url: b.icon_url ?? '',
    tag_ids: b.tags.map((t) => t.id), tag_names: [],
  })
  dialogOpen.value = true
}
function removePendingTag(name: string) {
  form.tag_names = form.tag_names.filter((n) => n !== name)
}

function looksLikeCode(text: string): boolean {
  const s = (text || '').trim()
  if (!s) return false
  if (/<[a-z!/][^>]*>/i.test(s)) return true
  if (/<!--|-->|function\s*\(|document\.|window\.|emulateie|chrome=1|http-equiv/i.test(s)) return true
  const codeChars = (s.match(/[{}<>;=\\`|]/g) || []).length
  return s.length >= 10 && codeChars / s.length > 0.08
}

async function identify() {
  if (!form.urls[0]?.trim()) { ElMessage.warning('请先输入网址'); return }
  identifying.value = true
  try {
    const res = await api.identify(form.urls[0].trim())
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '识别失败'); return }
    // 链接名称始终由用户自己填写，识别不写入名称。
    if ((!form.public_description.trim() || looksLikeCode(form.public_description)) && res.data.description) {
      form.public_description = res.data.description
    }
    if (!form.icon_url && !form.icon_path) form.icon_url = res.data.icon_url
    if (res.data.notice) {
      ElMessage({ type: 'warning', message: res.data.notice, duration: 6000, showClose: true })
      return
    }
    const suggestedTags = (res.data.tags ?? []).map((t) => t.trim()).filter(Boolean)
    const pendingTags: string[] = []
    for (const name of suggestedTags) {
      const existing = tags.value.find((t) => t.name.toLowerCase() === name.toLowerCase())
      if (existing) {
        if (!form.tag_ids.includes(existing.id)) form.tag_ids.push(existing.id)
      } else if (!pendingTags.some((n) => n.toLowerCase() === name.toLowerCase())) {
        pendingTags.push(name)
      }
    }
    form.tag_names = pendingTags
    const hints: string[] = []
    if (res.data.description_source === 'ai') hints.push('AI 已生成公开描述')
    if (suggestedTags.length) hints.push(`AI 推荐 ${suggestedTags.length} 个标签`)
    ElMessage.success(hints.length ? `识别完成，${hints.join('，')}` : '识别完成，已填充空白字段')
  } finally {
    identifying.value = false
  }
}

function pickIcon() { iconInput.value?.click() }
async function onIconFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploadingIcon.value = true
  try {
    const res = await api.uploadBookmarkIcon(file)
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '图标上传失败'); return }
    form.icon_path = res.data.icon_path
    ElMessage.success('图标已上传')
  } finally {
    uploadingIcon.value = false
    input.value = ''
  }
}
function clearIcon() { form.icon_path = '' }

async function save() {
  const urls = form.urls.map((u) => u.trim()).filter(Boolean)
  if (!form.title.trim() || !urls.length) { ElMessage.warning('名称和网址为必填项'); return }
  if (!form.category_id) { ElMessage.warning('请选择所属分类'); return }
  saving.value = true
  const data: BookmarkInput & { icon_path?: string | null } = {
    title: form.title, url: urls[0], urls,
    category_id: form.category_id, sort_order: form.sort_order, is_private: form.is_private,
    public_description: form.public_description, private_description: form.private_description,
    icon_url: form.icon_url || null, icon_path: form.icon_path || null,
    tag_ids: form.tag_ids, tag_names: form.tag_names,
  }
  const res = editingId.value
    ? await api.updateBookmark(editingId.value, data)
    : await api.createBookmark(data)
  saving.value = false
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success(editingId.value ? '已保存' : '已添加')
  dialogOpen.value = false
  // 展开目标分类，便于立即看到新增 / 调整后的书签
  const next = new Set(expandedIds.value)
  next.add(form.category_id)
  expandedIds.value = next
  persistExpanded()
  await load()
}

async function remove(b: AdminBookmark) {
  try {
    await ElMessageBox.confirm(`确定删除书签「${b.title}」吗？`, '确认删除', { type: 'warning' })
  } catch { return }
  const res = await api.deleteBookmark(b.id)
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success('已删除')
  await load()
}

// --- bookmark batch operations ---
async function batchDelete() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择书签'); return }
  try {
    await ElMessageBox.confirm(`确定删除选中的 ${ids.length} 个书签吗？`, '批量删除', { type: 'warning' })
  } catch { return }
  batchBusy.value = true
  try {
    const res = await api.batchDeleteBookmarks(ids)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已删除 ${ids.length} 个书签`)
    clearBookmarkSelection()
    await load()
  } finally { batchBusy.value = false }
}

function openBatchMove() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择书签'); return }
  batchMoveTarget.value = flatCategories.value[0]?.id ?? 0
  moveOpen.value = true
}
async function confirmBatchMove() {
  const ids = selectedIds()
  if (!batchMoveTarget.value) { ElMessage.warning('请选择目标分类'); return }
  batchBusy.value = true
  try {
    const res = await api.batchMoveBookmarks(ids, batchMoveTarget.value)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已将 ${ids.length} 个书签移动到「${categoryName(batchMoveTarget.value)}」`)
    moveOpen.value = false
    const next = new Set(expandedIds.value)
    next.add(batchMoveTarget.value)
    expandedIds.value = next
    persistExpanded()
    clearBookmarkSelection()
    await load()
  } finally { batchBusy.value = false }
}

function openBatchIdentify() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择书签'); return }
  identifyKeepExisting.value = true
  identifyOpen.value = true
}

async function runPool<T>(items: T[], limit: number, worker: (item: T) => Promise<void>) {
  let cursor = 0
  const runners = Array.from({ length: Math.min(limit, items.length) }, async () => {
    while (cursor < items.length) {
      const item = items[cursor++]
      await worker(item)
    }
  })
  await Promise.all(runners)
}

async function confirmBatchIdentify() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择书签'); return }
  const replaceExisting = !identifyKeepExisting.value
  identifyOpen.value = false
  batchBusy.value = true
  batchIdentifying.value = true
  identifyProgress.total = ids.length
  identifyProgress.done = 0
  const stats = { changed: 0, unchanged: 0, failed: 0, protected: 0, tagsAdded: 0 }
  try {
    await runPool(ids, 3, async (id) => {
      identifyingIds.add(id)
      try {
        const res = await api.identifyBookmark(id, replaceExisting)
        if (res.code !== 0 || !res.data) {
          stats.failed += 1
          return
        }
        const idx = bookmarks.value.findIndex((b) => b.id === id)
        if (idx !== -1) bookmarks.value.splice(idx, 1, res.data.bookmark)
        stats.tagsAdded += res.data.added_tags?.length ?? 0
        if (res.data.notice) stats.protected += 1
        else if (res.data.changed) stats.changed += 1
        else stats.unchanged += 1
      } catch {
        stats.failed += 1
      } finally {
        identifyingIds.delete(id)
        identifyProgress.done += 1
      }
    })
    const parts = [`更新 ${stats.changed} 个`]
    if (stats.tagsAdded) parts.push(`自动添加 ${stats.tagsAdded} 个标签`)
    if (stats.unchanged) parts.push(`无变化 ${stats.unchanged} 个`)
    if (stats.protected) parts.push(`受站点保护 ${stats.protected} 个`)
    if (stats.failed) parts.push(`失败 ${stats.failed} 个`)
    ElMessage({
      type: stats.failed || stats.protected ? 'warning' : 'success',
      message: stats.protected
        ? `识别完成：${parts.join('，')}（受保护的站点请手动填写标题和描述）`
        : `识别完成：${parts.join('，')}`,
      duration: stats.protected ? 6000 : 3000,
      showClose: stats.protected > 0,
    })
    clearBookmarkSelection()
    await load()
  } finally {
    batchIdentifying.value = false
    batchBusy.value = false
    identifyProgress.done = 0
    identifyProgress.total = 0
  }
}

function openBatchEdit() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择书签'); return }
  Object.assign(batchEdit, {
    privacy: '', setSort: false, sortOrder: 0, setDesc: false, description: '',
    addTagIds: [], removeTagIds: [],
  })
  editBatchOpen.value = true
}
async function confirmBatchEdit() {
  const ids = selectedIds()
  const changes: {
    is_private?: boolean
    sort_order?: number
    public_description?: string
    add_tag_ids?: number[]
    remove_tag_ids?: number[]
  } = {}
  if (batchEdit.privacy) changes.is_private = batchEdit.privacy === 'private'
  if (batchEdit.setSort) changes.sort_order = batchEdit.sortOrder
  if (batchEdit.setDesc) changes.public_description = batchEdit.description
  if (batchEdit.addTagIds.length) changes.add_tag_ids = batchEdit.addTagIds
  if (batchEdit.removeTagIds.length) changes.remove_tag_ids = batchEdit.removeTagIds
  if (!Object.keys(changes).length) { ElMessage.warning('请至少设置一项要修改的内容'); return }
  batchBusy.value = true
  try {
    const res = await api.batchUpdateBookmarks(ids, changes)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已修改 ${ids.length} 个书签`)
    editBatchOpen.value = false
    clearBookmarkSelection()
    await load()
  } finally { batchBusy.value = false }
}

// --- import / export ---
function pickImportFile() { importInput.value?.click() }
function onImportFileChange(e: Event) {
  importFile.value = (e.target as HTMLInputElement).files?.[0] ?? null
}
function openImport() {
  importFile.value = null
  if (importInput.value) importInput.value.value = ''
  importOpen.value = true
}
async function confirmImport() {
  if (!importFile.value) { ElMessage.warning('请先选择 OneNav 导出的 JSON 文件'); return }
  importing.value = true
  try {
    const text = await importFile.value.text()
    const parsed = JSON.parse(text)
    const res = await api.importOnenav(parsed)
    if (res.code !== 0) { ElMessage.error(res.message || '导入失败'); return }
    const d = res.data
    ElMessage.success(
      `导入完成：新增分类 ${d?.categories_created ?? 0} 个，复用 ${d?.categories_reused ?? 0} 个；新增书签 ${d?.bookmarks_created ?? 0} 个，跳过 ${d?.bookmarks_skipped ?? 0} 个`,
    )
    importOpen.value = false
    importFile.value = null
    await load()
  } catch (err) {
    ElMessage.error(`导入失败：${err instanceof Error ? err.message : '文件格式错误'}`)
  } finally {
    importing.value = false
  }
}

function countOnenav(nodes: OnenavCategory[]): { categories: number; bookmarks: number } {
  let categories = 0
  let bookmarks = 0
  for (const node of nodes) {
    categories += 1
    bookmarks += node.links.length
    const sub = countOnenav(node.children)
    categories += sub.categories
    bookmarks += sub.bookmarks
  }
  return { categories, bookmarks }
}

function fileStamp(d = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
}

async function exportOnenav() {
  const ids = selectedIds()
  exporting.value = true
  try {
    const res = await api.exportOnenav(ids.length ? ids : undefined)
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '导出失败'); return }
    const data = res.data
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `navnext-onenav-${fileStamp()}.json`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    const stat = countOnenav(data.categories ?? [])
    ElMessage.success(
      `已导出 ${stat.bookmarks} 个书签、${stat.categories} 个分类${ids.length ? '（仅所选书签）' : ''}`,
    )
  } catch (err) {
    ElMessage.error(`导出失败：${err instanceof Error ? err.message : '未知错误'}`)
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <div class="bookmarks-page">
    <div class="page-head">
      <div class="page-title">
        <h2>书签管理</h2>
        <p>像 Windows 文件夹一样树形管理：在任意分类上直接新建子分类或书签，点击箭头 / 名称展开折叠，支持批量操作与 OneNav 导入导出</p>
      </div>
      <div class="head-actions">
        <el-button @click="toggleAllExpand">
          <el-icon><component :is="allExpanded ? Fold : Expand" /></el-icon>
          {{ allExpanded ? '折叠全部' : '展开全部' }}
        </el-button>
        <el-button :loading="exporting" title="未勾选时导出全部书签，勾选时仅导出所选书签（OneNav 格式 JSON）" @click="exportOnenav">
          <el-icon v-if="!exporting"><Upload /></el-icon> {{ selectedBookmarkIds.size ? `导出所选 (${selectedBookmarkIds.size})` : '导出' }}
        </el-button>
        <el-button @click="openImport"><el-icon><Download /></el-icon> 导入</el-button>
        <el-button @click="openCatCreate()"><el-icon><FolderAdd /></el-icon> 新增分类</el-button>
        <el-button type="primary" @click="openCreate()"><el-icon><Plus /></el-icon> 新增书签</el-button>
      </div>
    </div>

    <div class="toolbar">
      <el-input v-model="keyword" placeholder="搜索标题 / 网址 / 描述" clearable class="search-input" :prefix-icon="Search" />
      <div class="seg-control" role="group" aria-label="可见性筛选">
        <button type="button" :class="{ active: visibility === 'all' }" @click="setVisibility('all')">全部</button>
        <button type="button" :class="{ active: visibility === 'public' }" @click="setVisibility('public')">公开</button>
        <button type="button" :class="{ active: visibility === 'private' }" @click="setVisibility('private')">私有</button>
      </div>
      <span class="result-count">共 <strong>{{ filteredCount }}</strong> / {{ bookmarks.length }} 个书签 · {{ allFlat.length }} 个分类</span>
    </div>

    <div v-if="selectedBookmarkIds.size || selectedCategoryIds.size" class="batch-bar">
      <template v-if="selectedBookmarkIds.size">
        <span class="batch-count">书签 {{ selectedBookmarkIds.size }}</span>
        <el-button size="small" :icon="Folder" :loading="batchBusy" @click="openBatchMove">移动到</el-button>
        <el-button size="small" :icon="MagicStick" :loading="batchBusy" @click="openBatchIdentify">识别</el-button>
        <el-button size="small" :icon="Tools" :disabled="batchBusy" @click="openBatchEdit">修改</el-button>
        <el-button size="small" type="danger" :icon="Delete" :loading="batchBusy" @click="batchDelete">删除</el-button>
        <el-button size="small" text :disabled="batchBusy" @click="clearBookmarkSelection">取消选择</el-button>
      </template>
      <span v-if="selectedBookmarkIds.size && selectedCategoryIds.size" class="batch-sep"></span>
      <template v-if="selectedCategoryIds.size">
        <span class="batch-count">分类 {{ selectedCategoryIds.size }}</span>
        <el-button size="small" :icon="Folder" :loading="batchBusy" @click="openCatBatchMove">移动到</el-button>
        <el-button size="small" :icon="MagicStick" :loading="batchBusy" @click="catBatchRecognize">识别图标</el-button>
        <el-button size="small" :icon="Tools" :disabled="batchBusy" @click="openCatBatchEdit">修改</el-button>
        <el-button size="small" type="danger" :icon="Delete" :loading="batchBusy" @click="openCatBatchDelete">删除</el-button>
        <el-button size="small" text :disabled="batchBusy" @click="clearCategorySelection">取消选择</el-button>
      </template>
      <span v-if="batchIdentifying" class="batch-progress">正在识别 {{ identifyProgress.done }}/{{ identifyProgress.total }}</span>
    </div>

    <div class="tree-panel" v-loading="loading">
      <div class="list-head">
        <span class="cell-sel">
          <el-checkbox
            :model-value="allSelected"
            :indeterminate="someSelected && !allSelected"
            :disabled="!hasAnyItem"
            title="全选 / 取消全选（全部分类与书签）"
            @change="toggleSelectAll"
          />
        </span>
        <span class="cell-main">分类 / 书签</span>
        <span class="cell-desc">描述</span>
        <span class="cell-tags">标签</span>
        <span class="cell-vis">可见性</span>
        <span class="cell-weight">权重</span>
        <span class="cell-actions">操作</span>
      </div>

      <div v-if="treeRows.length" class="tree-body">
        <template v-for="row in treeRows" :key="row.key">
          <div
            v-if="row.type === 'category' && row.category"
            class="tree-row cat-row"
            :class="{ selected: selectedCategoryIds.has(row.id) || isCategoryIndeterminate(row.id) }"
          >
            <span class="cell-sel">
              <el-checkbox
                :model-value="isCategoryFullySelected(row.id)"
                :indeterminate="isCategoryIndeterminate(row.id)"
                title="勾选后自动选中该分类下全部子分类与书签"
                @change="toggleCategorySel(row.id)"
              />
            </span>
            <div class="cell-main cat-main">
              <span
                v-for="(cont, i) in row.ancestors ?? []"
                :key="i"
                class="tree-vline"
                :class="{ cont }"
              ></span>
              <span v-if="row.depth > 0" class="tree-elbow" :class="{ last: row.isLast }"></span>
              <button
                v-if="row.hasChildren"
                type="button"
                class="tree-toggle"
                :class="{ open: row.expanded }"
                :title="row.expanded ? '收起' : '展开'"
                :aria-label="row.expanded ? '收起' : '展开'"
                @click.stop="toggleCategory(row.category)"
              >
                <el-icon><CaretRight /></el-icon>
              </button>
              <span v-else class="tree-toggle placeholder"></span>
              <button
                type="button"
                class="cat-title-btn"
                :class="{ clickable: row.hasChildren }"
                @click="row.hasChildren && toggleCategory(row.category)"
              >
                <span class="cate-icon">
                  <img v-if="isCatImageIcon(row.category.icon)" :src="catIconSrc(row.category.icon)" alt="" referrerpolicy="no-referrer" />
                  <span v-else-if="row.category.icon" class="cate-emoji">{{ row.category.icon }}</span>
                  <span v-else class="cate-letter">{{ (row.category.name || '?').slice(0, 1).toUpperCase() }}</span>
                </span>
                <span class="cate-name">{{ row.category.name }}</span>
              </button>
              <span v-if="row.subCount" class="cate-count">{{ row.subCount }} 子类</span>
              <span class="cate-count">{{ row.bookmarkCount }} 书签</span>
            </div>
            <span class="cell-desc desc-text" :title="row.category.description || ''">{{ row.category.description || '—' }}</span>
            <span class="cell-tags muted">—</span>
            <span class="cell-vis">
              <span class="vis-pill" :class="row.category.is_public ? 'public' : 'private'">
                <i></i>{{ row.category.is_public ? '公开' : '私有' }}
              </span>
            </span>
            <span class="cell-weight"><span class="weight-chip">{{ row.category.sort_order }}</span></span>
            <div class="cell-actions row-actions cat-actions">
              <el-button link type="primary" :icon="FolderAdd" title="新增子分类" @click="openCatCreate(row.category.id)" />
              <el-button link type="primary" :icon="DocumentAdd" title="在此分类新增书签" @click="openCreate(row.category.id)" />
              <el-button link type="primary" :icon="Edit" title="编辑分类" @click="openCatEdit(row.category)" />
              <el-button link type="primary" :icon="Top" title="上移" @click="moveCat(row.category, 'up')" />
              <el-button link type="primary" :icon="Bottom" title="下移" @click="moveCat(row.category, 'down')" />
              <el-button link type="danger" :icon="Delete" title="删除分类" @click="removeCat(row.category)" />
            </div>
          </div>

          <div
            v-else-if="row.type === 'bookmark' && row.bookmark"
            class="tree-row bm-row"
            :class="{ selected: selectedBookmarkIds.has(row.id) }"
          >
            <span class="cell-sel">
              <el-checkbox
                :model-value="selectedBookmarkIds.has(row.id)"
                :disabled="identifyingIds.has(row.id)"
                @change="toggleBookmarkSel(row.id)"
              />
            </span>
            <div class="cell-main bm-main">
              <span
                v-for="(cont, i) in row.ancestors ?? []"
                :key="i"
                class="tree-vline"
                :class="{ cont }"
              ></span>
              <span v-if="row.depth > 0" class="tree-elbow" :class="{ last: row.isLast }"></span>
              <span class="bm-icon">
                <span v-if="identifyingIds.has(row.id)" class="bm-icon-loading" title="正在识别…">
                  <el-icon class="identify-spin"><Loading /></el-icon>
                </span>
                <template v-else>
                  <span class="bm-icon-letter">{{ (row.bookmark.title || '?').slice(0, 1).toUpperCase() }}</span>
                  <img
                    v-if="iconSrc(row.bookmark)"
                    :src="iconSrc(row.bookmark)"
                    class="bm-icon-img"
                    alt=""
                    referrerpolicy="no-referrer"
                    @error="onIconError"
                  />
                </template>
              </span>
              <div class="bm-text" :title="`添加：${formatDate(row.bookmark.created_at)}　修改：${formatDate(row.bookmark.updated_at)}`">
                <div class="bm-title-row">
                  <span class="bm-title">{{ row.bookmark.title }}</span>
                  <span v-if="row.bookmark.is_private" class="pill private">私有</span>
                  <span v-if="(row.bookmark.urls?.length ?? 0) > 1" class="pill count">{{ row.bookmark.urls.length }} 个网址</span>
                  <span v-if="identifyingIds.has(row.id)" class="pill working">识别中</span>
                </div>
                <div class="bm-url" :title="row.bookmark.url">{{ row.bookmark.url }}</div>
              </div>
            </div>
            <span class="cell-desc desc-text" :title="row.bookmark.public_description || ''">{{ row.bookmark.public_description || '—' }}</span>
            <div class="cell-tags tag-cell">
              <el-tag
                v-for="t in row.bookmark.tags.slice(0, 2)"
                :key="t.id"
                size="small"
                class="tag-chip"
                :style="t.color ? { color: t.color, backgroundColor: t.color + '1f', borderColor: t.color + '55' } : undefined"
              >{{ t.name }}</el-tag>
              <span v-if="row.bookmark.tags.length > 2" class="tag-more">+{{ row.bookmark.tags.length - 2 }}</span>
              <span v-if="!row.bookmark.tags.length" class="muted">—</span>
            </div>
            <span class="cell-vis">
              <span class="vis-pill" :class="row.bookmark.is_private ? 'private' : 'public'">
                <i></i>{{ row.bookmark.is_private ? '私有' : '公开' }}
              </span>
            </span>
            <span class="cell-weight"><span class="weight-chip">{{ row.bookmark.sort_order }}</span></span>
            <div class="cell-actions row-actions">
              <el-button link type="primary" :icon="Edit" :disabled="identifyingIds.has(row.id)" @click="openEdit(row.bookmark)">编辑</el-button>
              <el-button link type="danger" :icon="Delete" :disabled="identifyingIds.has(row.id)" @click="remove(row.bookmark)">删除</el-button>
            </div>
          </div>
        </template>
      </div>
      <div v-else class="tree-empty">
        {{ categories.length || bookmarks.length ? '没有匹配的书签，试试调整搜索关键词或筛选条件' : '还没有分类或书签，点击右上角「新增分类」或「新增书签」开始' }}
      </div>
    </div>

    <!-- ===== bookmark dialog ===== -->
    <el-dialog v-model="dialogOpen" :title="editingId ? '编辑书签' : '新增书签'" width="min(680px, 95vw)" destroy-on-close>
      <el-form label-position="top" size="default">
        <el-form-item label="网址 URL" required>
          <div class="url-editor">
            <div v-for="i in form.urls.length" :key="i" class="url-row">
              <el-input
                v-model="form.urls[i - 1]"
                :placeholder="i === 1 ? 'https://example.com（主网址）' : `备用网址 ${i - 1}`"
              >
                <template v-if="i === 1" #append>
                  <el-button :loading="identifying" @click="identify"><el-icon><MagicStick /></el-icon> 识别</el-button>
                </template>
              </el-input>
              <el-button
                v-if="i > 1"
                text
                type="danger"
                :icon="Delete"
                title="删除该网址"
                @click="removeUrl(i - 1)"
              />
            </div>
            <el-button class="url-add-btn" :icon="Plus" @click="addUrl">添加网址</el-button>
          </div>
        </el-form-item>
        <el-form-item label="链接名称" required><el-input v-model="form.title" placeholder="网站名称" /></el-form-item>
        <el-row :gutter="16">
          <el-col :span="12">
            <el-form-item label="所属分类" required>
              <el-select v-model="form.category_id" placeholder="选择分类" style="width: 100%">
                <el-option v-for="c in flatCategories" :key="c.id" :label="c.name" :value="c.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12"><el-form-item label="权重"><el-input-number v-model="form.sort_order" :min="0" style="width: 100%" /></el-form-item></el-col>
        </el-row>
        <el-form-item label="图标">
          <div class="icon-editor">
            <div class="icon-preview-box">
              <span v-if="identifying" class="icon-preview icon-preview-loading" title="正在识别…">
                <el-icon class="identify-spin"><Loading /></el-icon>
              </span>
              <img v-else-if="iconSrc(form)" :src="iconSrc(form)" class="icon-preview" alt="icon" referrerpolicy="no-referrer" />
              <span v-else class="letter-preview">{{ form.title ? form.title.slice(0, 1).toUpperCase() : '?' }}</span>
              <span class="muted icon-hint">{{ identifying ? '正在识别…' : form.icon_path ? '已上传自定义图标' : form.icon_url ? '使用网站图标' : '默认字母图标' }}</span>
            </div>
            <div class="icon-actions">
              <input ref="iconInput" type="file" accept="image/*" class="hidden-file" @change="onIconFileChange" />
              <el-button size="small" :loading="uploadingIcon" @click="pickIcon"><el-icon><Upload /></el-icon> 上传图标</el-button>
              <el-button size="small" :loading="identifying" @click="identify"><el-icon><MagicStick /></el-icon> 自动获取</el-button>
              <el-button v-if="form.icon_path" size="small" text type="danger" @click="clearIcon">清除上传图标</el-button>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="图标链接"><el-input v-model="form.icon_url" placeholder="https://.../favicon.ico （可选）" /></el-form-item>
        <el-form-item label="公有描述"><el-input v-model="form.public_description" type="textarea" :rows="2" placeholder="所有人可见" /></el-form-item>
        <el-form-item label="私有描述"><el-input v-model="form.private_description" type="textarea" :rows="2" placeholder="仅管理员可见" /></el-form-item>
        <el-form-item label="标签">
          <el-select v-model="form.tag_ids" multiple filterable placeholder="选择标签" style="width: 100%">
            <el-option v-for="t in tags" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
          <div v-if="form.tag_names.length" class="ai-tag-suggest">
            <span class="ai-tag-label">AI 建议新标签</span>
            <el-tag v-for="name in form.tag_names" :key="name" size="small" closable @close="removePendingTag(name)">{{ name }}</el-tag>
            <span class="ai-tag-tip">保存时自动创建</span>
          </div>
        </el-form-item>
        <el-form-item label="是否私有"><el-switch v-model="form.is_private" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">{{ editingId ? '保存' : '添加' }}</el-button>
      </template>
    </el-dialog>

    <!-- ===== category dialog ===== -->
    <el-dialog v-model="catDialogOpen" :title="catEditingId ? '编辑分类' : '新增分类'" width="min(560px, 95vw)" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="分类名称" required><el-input v-model="catForm.name" /></el-form-item>
        <el-form-item label="父级分类">
          <el-select v-model="catForm.parent_id" clearable placeholder="无（作为顶级分类）" style="width: 100%">
            <el-option
              v-for="c in flatCategories"
              :key="c.id"
              :label="c.name"
              :value="c.id"
              :disabled="disabledCatParentIds.has(c.id)"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="图标">
          <div class="icon-picker">
            <div class="preset-row">
              <button
                v-for="p in catIconPresets"
                :key="p"
                type="button"
                class="preset-icon"
                :class="{ active: catForm.icon === p }"
                @click="catForm.icon = p"
              >{{ p }}</button>
            </div>
            <div class="icon-actions">
              <input ref="catIconInput" type="file" accept="image/*" class="hidden-file" @change="onCatIconFileChange" />
              <el-button size="small" :loading="catUploadingIcon" @click="catPickIcon"><el-icon><Upload /></el-icon> 上传图标</el-button>
              <el-button size="small" text type="danger" @click="catForm.icon = ''">清除</el-button>
            </div>
            <div class="icon-current">
              <img v-if="isCatImageIcon(catForm.icon)" :src="catIconSrc(catForm.icon)" class="category-avatar" alt="icon" />
              <span v-else-if="catForm.icon" class="category-emoji">{{ catForm.icon }}</span>
              <span v-else class="muted">未设置图标</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="catForm.description" type="textarea" :rows="2" /></el-form-item>
        <el-row :gutter="16">
          <el-col :span="12"><el-form-item label="权重"><el-input-number v-model="catForm.sort_order" :min="0" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="是否公开"><el-switch v-model="catForm.is_public" /></el-form-item></el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="catDialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="catSaving" @click="saveCat">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importOpen" title="导入 OneNav 数据" width="min(480px, 95vw)" destroy-on-close>
      <p class="import-tip">选择 OneNav 导出的 JSON 文件，导入后将自动创建分类与书签。</p>
      <input ref="importInput" type="file" accept=".json,application/json" class="hidden-file" @change="onImportFileChange" />
      <div class="import-row">
        <el-button @click="pickImportFile"><el-icon><Upload /></el-icon> 选择文件</el-button>
        <span class="import-filename">{{ importFile?.name || '未选择文件' }}</span>
      </div>
      <template #footer>
        <el-button @click="importOpen = false">取消</el-button>
        <el-button type="primary" :loading="importing" @click="confirmImport">开始导入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="identifyOpen" title="批量识别书签" width="min(520px, 95vw)" destroy-on-close>
      <p class="dialog-tip">
        将访问选中的 {{ selectedBookmarkIds.size }} 个网址，用识别结果补全描述与图标；
        链接名称始终使用你填写的内容，识别不会修改。已有公开描述若为网页代码，会自动替换为清洗后的摘要；启用「自动打标签」后会追加 AI 推荐的标签。
      </p>
      <el-checkbox v-model="identifyKeepExisting">保留已有内容（有值的不替换）</el-checkbox>
      <p class="dialog-hint">
        {{ identifyKeepExisting
          ? '已有的描述、图标以及手动上传的图标都会保留，仅补全空白字段；名称不会改动。'
          : '关闭后将用识别结果覆盖已有的公开描述和图标链接；名称始终保留、手动上传的图标不会被替换。' }}
      </p>
      <template #footer>
        <el-button @click="identifyOpen = false">取消</el-button>
        <el-button type="primary" :icon="MagicStick" @click="confirmBatchIdentify">开始识别</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="moveOpen" title="批量移动到分类" width="min(420px, 95vw)" destroy-on-close>
      <p class="dialog-tip">将选中的 {{ selectedBookmarkIds.size }} 个书签移动到以下分类：</p>
      <el-select v-model="batchMoveTarget" placeholder="选择目标分类" style="width: 100%">
        <el-option v-for="c in flatCategories" :key="c.id" :label="c.name" :value="c.id" />
      </el-select>
      <template #footer>
        <el-button @click="moveOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmBatchMove">确定移动</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="editBatchOpen" title="批量修改书签" width="min(520px, 95vw)" destroy-on-close>
      <p class="dialog-tip">仅勾选的项会被修改，未勾选的字段保持原样。将应用于选中的 {{ selectedBookmarkIds.size }} 个书签。</p>
      <el-form label-position="top" size="default">
        <el-form-item label="公开 / 私有">
          <el-radio-group v-model="batchEdit.privacy">
            <el-radio-button value="">不修改</el-radio-button>
            <el-radio-button value="public">公开</el-radio-button>
            <el-radio-button value="private">私有</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="batchEdit.setSort">统一设置权重</el-checkbox>
          <el-input-number v-if="batchEdit.setSort" v-model="batchEdit.sortOrder" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="batchEdit.setDesc">统一设置公有描述</el-checkbox>
          <el-input v-if="batchEdit.setDesc" v-model="batchEdit.description" type="textarea" :rows="2" placeholder="所有人可见" />
        </el-form-item>
        <el-form-item label="添加标签">
          <el-select v-model="batchEdit.addTagIds" multiple filterable clearable placeholder="选择要添加的标签" style="width: 100%">
            <el-option v-for="t in tags" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="移除标签">
          <el-select v-model="batchEdit.removeTagIds" multiple filterable clearable placeholder="选择要移除的标签" style="width: 100%">
            <el-option v-for="t in tags" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editBatchOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmBatchEdit">确定修改</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="catMoveOpen" title="批量移动分类到父级" width="min(440px, 95vw)" destroy-on-close>
      <p class="dialog-tip">将选中的 {{ selectedCategoryIds.size }} 个分类移动到以下父级（选择"无"则为顶级分类）。所选分类及其子孙不可作为目标。</p>
      <el-select v-model="catMoveParent" clearable placeholder="无（作为顶级分类）" style="width: 100%">
        <el-option
          v-for="c in flatCategories"
          :key="c.id"
          :label="c.name"
          :value="c.id"
          :disabled="selectedCatsWithDescendants.has(c.id)"
        />
      </el-select>
      <template #footer>
        <el-button @click="catMoveOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmCatBatchMove">确定移动</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="catEditOpen" title="批量修改分类" width="min(460px, 95vw)" destroy-on-close>
      <p class="dialog-tip">仅勾选的项会被修改。将应用于选中的 {{ selectedCategoryIds.size }} 个分类。</p>
      <el-form label-position="top">
        <el-form-item label="公开 / 私有">
          <el-radio-group v-model="catEdit.privacy">
            <el-radio-button value="">不修改</el-radio-button>
            <el-radio-button value="public">公开</el-radio-button>
            <el-radio-button value="private">私有</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item>
          <el-checkbox v-model="catEdit.setSort">统一设置权重</el-checkbox>
          <el-input-number v-if="catEdit.setSort" v-model="catEdit.sortOrder" :min="0" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="catEditOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmCatBatchEdit">确定修改</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="catDeleteOpen" title="批量删除分类" width="min(480px, 95vw)" destroy-on-close>
      <p class="dialog-tip">删除选中的 {{ selectedCategoryIds.size }} 个分类（若某个分类是另一个所选分类的子孙，则只删除上层）。</p>
      <el-form label-position="top">
        <el-form-item label="删除方式">
          <el-radio-group v-model="catDeleteMode">
            <el-radio-button value="move">转移书签后删除</el-radio-button>
            <el-radio-button value="cascade">级联删除（含书签）</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="catDeleteMode === 'move'" label="接收书签的分类">
          <el-select v-model="catDeleteTarget" clearable placeholder="留空则转移到各自上级（含书签时可能为必填）" style="width: 100%">
            <el-option
              v-for="c in flatCategories"
              :key="c.id"
              :label="c.name"
              :value="c.id"
              :disabled="selectedCatsWithDescendants.has(c.id)"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="catDeleteOpen = false">取消</el-button>
        <el-button type="danger" :loading="batchBusy" @click="confirmCatBatchDelete">确定删除</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; margin-bottom: 18px; flex-wrap: wrap; }
.page-title { min-width: 0; }
.page-title h2 { margin: 0 0 6px; font-size: 26px; font-weight: 800; letter-spacing: -0.025em; }
.page-title p { margin: 0; color: var(--navnext-text-2); font-size: 13px; }
.head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.head-actions :deep(.el-button + .el-button) { margin-left: 0; }

.toolbar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 12px 14px; margin-bottom: 14px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 16px; box-shadow: var(--navnext-shadow-sm);
}
.search-input { width: 260px; flex: 1 1 200px; max-width: 340px; }
.seg-control {
  display: inline-flex; padding: 3px; gap: 2px; border-radius: 10px;
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}
.seg-control button {
  border: 0; background: none; cursor: pointer; padding: 5px 12px; border-radius: 7px;
  font-family: inherit; font-size: 12.5px; font-weight: 600; color: var(--navnext-text-2);
  transition: background .16s ease, color .16s ease, box-shadow .16s ease;
}
.seg-control button:hover { color: var(--navnext-primary); }
.seg-control button.active {
  background: var(--navnext-surface); color: var(--navnext-primary);
  box-shadow: 0 1px 4px rgba(23, 27, 38, .1);
}
.result-count { margin-left: auto; font-size: 12px; color: var(--navnext-text-2); white-space: nowrap; }
.result-count strong { color: var(--navnext-text); font-weight: 700; }

.batch-bar {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; padding: 10px 14px;
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 32%, transparent);
  background: linear-gradient(135deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-accent) 8%, var(--navnext-surface)));
  border-radius: 14px;
}
.batch-count { font-weight: 700; font-size: 13px; margin-right: 2px; color: var(--navnext-primary); }
.batch-sep { width: 1px; height: 20px; background: color-mix(in srgb, var(--navnext-primary) 28%, transparent); margin: 0 4px; }
.batch-progress { margin-left: auto; font-size: 12px; font-weight: 600; color: var(--navnext-primary); }

.tree-panel {
  --cols: 26px minmax(240px, 1.5fr) minmax(150px, 1.1fr) 132px 82px 58px 186px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 18px; box-shadow: var(--navnext-shadow-sm);
  overflow: hidden;
}
.list-head,
.tree-row {
  display: grid; grid-template-columns: var(--cols); align-items: center; gap: 10px;
  padding: 0 14px;
}
.list-head {
  padding-top: 11px; padding-bottom: 9px;
  border-bottom: 1px solid var(--navnext-border);
  font-size: 11.5px; font-weight: 700; letter-spacing: .04em; color: var(--navnext-text-3);
  background: color-mix(in srgb, var(--navnext-surface-2) 55%, transparent);
}
.list-head .cell-sel,
.tree-row .cell-sel { display: flex; align-items: center; justify-content: center; }
.list-head .cell-actions { text-align: right; }

.tree-row {
  padding-top: 6px; padding-bottom: 6px;
  border-bottom: 1px solid color-mix(in srgb, var(--navnext-border) 62%, transparent);
  transition: background .14s ease;
}
.tree-row:last-child { border-bottom: 0; }
.tree-row:hover { background: color-mix(in srgb, var(--navnext-primary) 4%, transparent); }
.tree-row.selected { background: color-mix(in srgb, var(--navnext-primary) 7%, transparent); }
.cat-row {
  background: color-mix(in srgb, var(--navnext-primary) 4%, var(--navnext-surface));
  min-height: 48px;
}
.cat-row:hover { background: color-mix(in srgb, var(--navnext-primary) 8%, var(--navnext-surface)); }
.cat-row.selected { background: color-mix(in srgb, var(--navnext-primary) 12%, var(--navnext-surface)); }
.bm-row { min-height: 50px; }

.cell-sel, .cell-main, .cell-desc, .cell-tags, .cell-vis, .cell-weight, .cell-actions { min-width: 0; }
.cell-desc, .cell-tags { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block; }
.cell-tags.tag-cell { display: flex; align-items: center; flex-wrap: nowrap; overflow: hidden; gap: 4px; }
.cell-vis { display: flex; align-items: center; }
.cell-weight { display: flex; align-items: center; }
.cell-actions { display: flex; align-items: center; justify-content: flex-end; }

.cat-main, .bm-main { display: flex; align-items: center; min-width: 0; }
/* Windows 资源管理器式树形引导线：竖线表示祖先层级，肘线表示当前节点 */
.tree-vline, .tree-elbow {
  position: relative; flex-shrink: 0; width: 20px; align-self: stretch;
  margin-top: -7px; margin-bottom: -7px;
}
.tree-vline.cont::before,
.tree-elbow::before {
  content: ''; position: absolute; left: 9px; top: 0; bottom: 0; width: 1.5px;
  background: var(--navnext-border-strong);
}
.tree-elbow.last::before { bottom: 50%; }
.tree-elbow::after {
  content: ''; position: absolute; left: 9px; top: 50%; width: 11px; height: 1.5px;
  background: var(--navnext-border-strong);
}
.tree-toggle {
  width: 24px; height: 24px; flex-shrink: 0; padding: 0; border: 0; border-radius: 7px;
  background: none; color: var(--navnext-text-3); cursor: pointer;
  display: grid; place-items: center; margin-right: 3px;
  transition: background .15s ease, color .15s ease;
}
.tree-toggle .el-icon { font-size: 13px; transition: transform .18s ease; }
.tree-toggle.open .el-icon { transform: rotate(90deg); }
.tree-toggle:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.tree-toggle.placeholder { visibility: hidden; pointer-events: none; }
.cat-title-btn {
  display: inline-flex; align-items: center; gap: 8px; min-width: 0; padding: 0 4px;
  border: 0; background: none; color: inherit; font-family: inherit; cursor: default; text-align: left;
  border-radius: 8px;
}
.cat-title-btn.clickable { cursor: pointer; }
.cate-icon {
  width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0; display: grid; place-items: center;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 10%, var(--navnext-surface)));
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 12%, transparent);
  color: var(--navnext-primary); overflow: hidden;
}
.cate-icon img { width: 100%; height: 100%; object-fit: contain; padding: 4px; background: var(--navnext-surface); }
.cate-emoji { font-size: 15px; line-height: 1; }
.cate-letter { font-weight: 750; font-size: 13px; }
.cate-name {
  font-weight: 700; font-size: 13.5px; color: var(--navnext-text);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.cate-count {
  flex-shrink: 0; margin-left: 6px; padding: 2px 7px; border-radius: 999px;
  font-size: 10.5px; font-weight: 600; color: var(--navnext-text-3);
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}

.bm-icon {
  position: relative; width: 34px; height: 34px; border-radius: 10px; flex-shrink: 0;
  display: grid; place-items: center; overflow: hidden;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 10%, var(--navnext-surface)));
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 12%, transparent);
  color: var(--navnext-primary);
}
.bm-icon-img {
  position: absolute; inset: 0; width: 100%; height: 100%;
  object-fit: contain; padding: 6px; background: var(--navnext-surface);
}
.bm-icon-letter { font-weight: 750; font-size: 14px; }
.bm-icon-loading { display: grid; place-items: center; font-size: 16px; }
.bm-text { min-width: 0; flex: 1; margin-left: 9px; }
.bm-title-row { display: flex; align-items: center; gap: 6px; min-width: 0; }
.bm-title { font-weight: 650; font-size: 13.5px; color: var(--navnext-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bm-url {
  margin-top: 2px; font-size: 11.5px; color: var(--navnext-text-3);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.pill {
  flex-shrink: 0; font-size: 10.5px; font-weight: 650; line-height: 1;
  padding: 3px 7px; border-radius: 999px; white-space: nowrap;
}
.pill.private { color: var(--navnext-warning); background: color-mix(in srgb, var(--navnext-warning) 14%, transparent); }
.pill.count { color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.pill.working { color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.vis-pill {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 650;
  padding: 3px 9px; border-radius: 999px; white-space: nowrap;
}
.vis-pill i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.vis-pill.public { color: var(--navnext-success); background: color-mix(in srgb, var(--navnext-success) 13%, transparent); }
.vis-pill.private { color: var(--navnext-warning); background: color-mix(in srgb, var(--navnext-warning) 14%, transparent); }
.weight-chip {
  display: inline-grid; place-items: center; min-width: 28px; padding: 3px 8px; border-radius: 7px;
  font-size: 12px; font-weight: 650; font-variant-numeric: tabular-nums;
  color: var(--navnext-text-2); background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}
.desc-text { color: var(--navnext-text-2); font-size: 12.5px; }
.muted { color: var(--navnext-text-3); }
.tag-more { font-size: 11px; color: var(--navnext-text-3); font-weight: 600; flex-shrink: 0; }
.tag-chip {
  flex-shrink: 0; max-width: 90px; overflow: hidden;
  border-style: solid; border-width: 1px; font-weight: 600;
  background: var(--navnext-surface-2); color: var(--navnext-text-2); border-color: var(--navnext-border);
}
.row-actions { display: inline-flex; align-items: center; gap: 2px; white-space: nowrap; }
.row-actions :deep(.el-button + .el-button) { margin-left: 0; }
.row-actions :deep(.el-button) { padding: 4px 5px; height: auto; font-size: 12.5px; }
.cat-actions :deep(.el-button) { padding: 5px 6px; }
.identify-spin { animation: navnext-spin 1s linear infinite; }
@keyframes navnext-spin { to { transform: rotate(360deg); } }

.tree-empty { padding: 42px 16px; text-align: center; color: var(--navnext-text-3); font-size: 13px; }

.dialog-tip { margin: 0 0 14px; font-size: 13px; color: var(--navnext-text-2); line-height: 1.6; }
.dialog-hint { margin: 8px 0 0; font-size: 12px; color: var(--navnext-text-2); line-height: 1.6; }
.ai-tag-suggest { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-top: 8px; width: 100%; }
.ai-tag-label { font-size: 12px; color: var(--navnext-primary); font-weight: 600; }
.ai-tag-tip { font-size: 12px; color: var(--navnext-text-2); }
.icon-editor { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; width: 100%; }
.icon-preview-box { display: flex; align-items: center; gap: 10px; }
.icon-preview, .letter-preview { width: 40px; height: 40px; border-radius: 10px; display: grid; place-items: center; }
.icon-preview { object-fit: contain; border: 1px solid var(--navnext-border); background: var(--navnext-surface-2, var(--navnext-bg)); }
.icon-preview-loading { color: var(--navnext-primary); background: var(--navnext-primary-soft); border-color: var(--navnext-primary); font-size: 20px; }
.letter-preview { background: var(--navnext-primary-soft); color: var(--navnext-primary); font-weight: 700; font-size: 18px; }
.icon-hint { font-size: 12px; }
.icon-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.hidden-file { display: none; }
.url-editor { width: 100%; display: flex; flex-direction: column; gap: 8px; }
.url-row { display: flex; align-items: center; gap: 6px; }
.url-row .el-input { flex: 1; }
.url-add-btn { align-self: flex-start; }
.import-tip { margin: 0 0 14px; color: var(--navnext-text-2); font-size: 13px; line-height: 1.6; }
.import-row { display: flex; align-items: center; gap: 12px; }
.import-filename { font-size: 13px; color: var(--navnext-text-2); }

.icon-picker { display: flex; flex-direction: column; gap: 12px; width: 100%; }
.preset-row { display: flex; flex-wrap: wrap; gap: 8px; }
.preset-icon {
  width: 36px; height: 36px; border-radius: 10px; border: 1px solid var(--navnext-border);
  background: var(--navnext-surface); font-size: 18px; cursor: pointer;
  transition: transform .15s ease, border-color .15s ease, box-shadow .15s ease;
}
.preset-icon:hover { transform: translateY(-2px); box-shadow: var(--navnext-shadow-sm); }
.preset-icon.active {
  border-color: var(--navnext-primary); background: var(--navnext-primary-soft);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--navnext-primary) 16%, transparent);
}
.icon-current { display: flex; align-items: center; min-height: 28px; }
.category-avatar, .category-emoji { width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; }
.category-avatar { object-fit: contain; border: 1px solid var(--navnext-border); }
.category-emoji { font-size: 17px; background: var(--navnext-primary-soft); }

@media (max-width: 1160px) {
  .tree-panel { --cols: 26px minmax(200px, 1.6fr) 78px 56px 178px; }
  .cell-desc, .cell-tags { display: none !important; }
}
@media (max-width: 720px) {
  .page-head { align-items: flex-start; }
  .head-actions { width: 100%; }
  .toolbar { padding: 10px; gap: 8px; }
  .search-input { max-width: none; flex-basis: 100%; }
  .result-count { margin-left: 0; width: 100%; }
  .page-title h2 { font-size: 22px; }
  .tree-panel { --cols: 26px minmax(0, 1fr) 54px 116px; }
  .cell-vis { display: none !important; }
}
</style>
