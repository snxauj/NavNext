<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Edit, Delete, Top, Bottom, Upload, Expand, Fold, Tools, MagicStick, Folder, CaretRight } from '@element-plus/icons-vue'
import { api } from '@/services/api'
import { assetUrl } from '@/utils/assetUrl'
import type { Category } from '@/types/models'

interface VisibleRow {
  category: Category
  depth: number
  hasChildren: boolean
  expanded: boolean
  isLast: boolean
  /** For every ancestor level, whether that ancestor has following siblings. */
  ancestors: boolean[]
}

const categories = ref<Category[]>([])
const loading = ref(true)
const dialogOpen = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const uploadingIcon = ref(false)
const iconInput = ref<HTMLInputElement | null>(null)
const expandedIds = ref<Set<number>>(new Set())
const tableRef = ref<any>(null)
const selectedRows = ref<Category[]>([])

// --- batch state ---
const batchBusy = ref(false)
const moveOpen = ref(false)
const batchMoveParent = ref<number | null>(null)
const editBatchOpen = ref(false)
const batchEdit = reactive({ privacy: '' as '' | 'public' | 'private', setSort: false, sortOrder: 0 as number })
const deleteBatchOpen = ref(false)
const batchDeleteMode = ref<'move' | 'cascade'>('move')
const batchDeleteTarget = ref<number | null>(null)

function onSelectionChange(rows: VisibleRow[]) { selectedRows.value = rows.map((r) => r.category) }
function clearSelection() { tableRef.value?.clearSelection(); selectedRows.value = [] }
function selectedIds(): number[] { return selectedRows.value.map((c) => c.id) }
function rowKey(row: VisibleRow): number { return row.category.id }
function rowClassName({ row }: { row: VisibleRow }): string {
  return row.depth > 0 ? 'row-child' : 'row-root'
}

const form = reactive({
  name: '', description: '', parent_id: null as number | null,
  sort_order: 0, is_public: true, icon: '',
})

const iconPresets = ['📁', '🌐', '💼', '🤖', '🎮', '📚', '🔧', '💡', '⭐', '🔒']

function flat(nodes: Category[], depth = 0, out: Category[] = []): Category[] {
  for (const n of nodes) { out.push({ ...n, name: `${'— '.repeat(depth)}${n.name}` }); if (n.children?.length) flat(n.children, depth + 1, out) }
  return out
}
/** 用于父级分类下拉的缩进列表 */
const flatList = computed(() => flat(categories.value))
/** 原始节点（无缩进前缀），用于编辑取值、删除转移与排序 */
const allFlat = computed(() => {
  const out: Category[] = []
  const walk = (nodes: Category[]) => { for (const n of nodes) { out.push(n); if (n.children?.length) walk(n.children) } }
  walk(categories.value)
  return out
})

async function load() {
  loading.value = true
  const res = await api.adminCategories(true)
  categories.value = res.code === 0 && res.data ? res.data : []
  loading.value = false
}
onMounted(load)

/** Ids of all categories that have children, used by expand/collapse all. */
const parentIds = computed(() => allFlat.value.filter((c) => c.children && c.children.length).map((c) => c.id))
const allExpanded = computed(
  () => parentIds.value.length > 0 && parentIds.value.every((id) => expandedIds.value.has(id)),
)

function toggleExpand() {
  expandedIds.value = allExpanded.value ? new Set() : new Set(parentIds.value)
}
function toggleRow(row: VisibleRow) {
  if (!row.hasChildren) return
  const next = new Set(expandedIds.value)
  if (next.has(row.category.id)) next.delete(row.category.id)
  else next.add(row.category.id)
  expandedIds.value = next
}

/** Flatten the category tree into currently visible rows, keeping depth info for tree guides. */
const visibleRows = computed<VisibleRow[]>(() => {
  const rows: VisibleRow[] = []
  const walk = (nodes: Category[], depth: number, ancestors: boolean[]) => {
    nodes.forEach((c, index) => {
      const hasChildren = !!(c.children && c.children.length)
      const isLast = index === nodes.length - 1
      const expanded = expandedIds.value.has(c.id)
      rows.push({ category: c, depth, hasChildren, expanded, isLast, ancestors })
      if (hasChildren && expanded) {
        walk(c.children!, depth + 1, [...ancestors, !isLast])
      }
    })
  }
  walk(categories.value, 0, [])
  return rows
})

const disabledParentIds = computed(() => {
  const ids = new Set<number>()
  if (!editingId.value) return ids
  ids.add(editingId.value)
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

function iconSrc(icon: string | null): string {
  if (!icon) return ''
  if (icon.startsWith('data/') || icon.startsWith('/data/')) return assetUrl(icon)
  if (/^https?:\/\//i.test(icon)) return icon
  return ''
}
function isImageIcon(icon: string | null): boolean {
  return !!iconSrc(icon) || /\.(png|jpe?g|gif|svg|webp|ico)$/i.test(icon ?? '')
}

function openCreate(parentId: number | null = null) {
  editingId.value = null
  Object.assign(form, { name: '', description: '', parent_id: parentId, sort_order: 0, is_public: true, icon: '' })
  dialogOpen.value = true
}
function openEdit(c: Category) {
  // 表格绑定的是原始树节点；再从 allFlat 取一次，避免提交带缩进前缀的名称
  const original = allFlat.value.find((x) => x.id === c.id) ?? c
  editingId.value = original.id
  Object.assign(form, {
    name: original.name.replace(/^— /, ''), description: original.description,
    parent_id: original.parent_id, sort_order: original.sort_order,
    is_public: original.is_public, icon: original.icon ?? '',
  })
  dialogOpen.value = true
}
function pickIcon() { iconInput.value?.click() }
async function onIconFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploadingIcon.value = true
  try {
    const res = await api.uploadCategoryIcon(file)
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '图标上传失败'); return }
    form.icon = res.data.icon_path
    ElMessage.success('图标已上传')
  } finally {
    uploadingIcon.value = false
    input.value = ''
  }
}

async function save() {
  if (!form.name.trim()) { ElMessage.warning('请输入分类名称'); return }
  saving.value = true
  const data = {
    name: form.name, description: form.description, parent_id: form.parent_id,
    sort_order: form.sort_order, is_public: form.is_public, icon: form.icon || null,
  }
  const res = editingId.value ? await api.updateCategory(editingId.value, data) : await api.createCategory(data)
  saving.value = false
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success('已保存')
  dialogOpen.value = false
  await load()
}

/** 同级上移 / 下移：重排后统一写入同级 sort_order 并持久化 */
async function move(c: Category, direction: 'up' | 'down') {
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

async function remove(c: Category) {
  await ElMessageBox.confirm(`删除分类「${c.name}」？其下书签可选择转移到其他分类。`, '确认删除', { type: 'warning' })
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

// --- batch operations ---
/** 选中分类及其子孙的 id，作为移动/删除目标时需排除，避免形成环或自删除 */
const selectedWithDescendants = computed<Set<number>>(() => {
  const ids = new Set(selectedIds())
  let changed = true
  while (changed) {
    changed = false
    for (const c of allFlat.value) {
      if (c.parent_id != null && ids.has(c.parent_id) && !ids.has(c.id)) { ids.add(c.id); changed = true }
    }
  }
  return ids
})

async function batchDelete() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择分类'); return }
  batchDeleteMode.value = 'move'
  batchDeleteTarget.value = null
  deleteBatchOpen.value = true
}
async function confirmBatchDelete() {
  const ids = selectedIds()
  const target = batchDeleteMode.value === 'move' ? (batchDeleteTarget.value ?? undefined) : undefined
  batchBusy.value = true
  try {
    const res = await api.batchDeleteCategories(ids, batchDeleteMode.value, target)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已删除 ${ids.length} 个分类`)
    deleteBatchOpen.value = false
    clearSelection()
    await load()
  } finally { batchBusy.value = false }
}

function openBatchMove() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择分类'); return }
  batchMoveParent.value = null
  moveOpen.value = true
}
async function confirmBatchMove() {
  const ids = selectedIds()
  batchBusy.value = true
  try {
    const res = await api.batchMoveCategories(ids, batchMoveParent.value)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已移动 ${ids.length} 个分类`)
    moveOpen.value = false
    clearSelection()
    await load()
  } finally { batchBusy.value = false }
}

function openBatchEdit() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择分类'); return }
  Object.assign(batchEdit, { privacy: '', setSort: false, sortOrder: 0 })
  editBatchOpen.value = true
}
async function confirmBatchEdit() {
  const ids = selectedIds()
  const changes: { is_public?: boolean; sort_order?: number } = {}
  if (batchEdit.privacy) changes.is_public = batchEdit.privacy === 'public'
  if (batchEdit.setSort) changes.sort_order = batchEdit.sortOrder
  if (!Object.keys(changes).length) { ElMessage.warning('请至少设置一项要修改的内容'); return }
  batchBusy.value = true
  try {
    const res = await api.batchUpdateCategories(ids, changes)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已修改 ${ids.length} 个分类`)
    editBatchOpen.value = false
    clearSelection()
    await load()
  } finally { batchBusy.value = false }
}

async function batchRecognize() {
  const ids = selectedIds()
  if (!ids.length) { ElMessage.warning('请先选择分类'); return }
  batchBusy.value = true
  try {
    const res = await api.batchRecognizeCategories(ids)
    if (res.code !== 0) { ElMessage.error(res.message); return }
    ElMessage.success(`已为 ${res.data?.updated ?? 0} 个分类补全图标（仅识别未设置图标的分类）`)
    clearSelection()
    await load()
  } finally { batchBusy.value = false }
}
</script>

<template>
  <div class="categories-page">
    <div class="page-head">
      <div class="page-title">
        <h2>分类管理</h2>
        <p>支持无限级分类，点击箭头以树形展开子分类，同级可通过上下移动调整顺序</p>
      </div>
      <div class="head-actions">
        <el-button @click="toggleExpand">
          <el-icon><component :is="allExpanded ? Fold : Expand" /></el-icon>
          {{ allExpanded ? '折叠全部' : '展开全部' }}
        </el-button>
        <el-button type="primary" @click="openCreate()"><el-icon><Plus /></el-icon> 新增分类</el-button>
      </div>
    </div>

    <div v-if="selectedRows.length" class="batch-bar">
      <span class="batch-count">已选 {{ selectedRows.length }} 项</span>
      <el-button size="small" :icon="Folder" :loading="batchBusy" @click="openBatchMove">移动到</el-button>
      <el-button size="small" :icon="MagicStick" :loading="batchBusy" @click="batchRecognize">识别图标</el-button>
      <el-button size="small" :icon="Tools" @click="openBatchEdit">修改</el-button>
      <el-button size="small" type="danger" :icon="Delete" :loading="batchBusy" @click="batchDelete">删除</el-button>
      <el-button size="small" text @click="clearSelection">取消选择</el-button>
    </div>

    <div class="table-panel">
      <el-table
        ref="tableRef"
        :data="visibleRows"
        :row-key="rowKey"
        :row-class-name="rowClassName"
        v-loading="loading"
        size="small"
        empty-text="还没有分类，点击右上角「新增分类」开始创建"
        @selection-change="onSelectionChange"
      >
        <el-table-column type="selection" width="46" />
        <el-table-column label="分类名称" min-width="280">
          <template #default="{ row }">
            <div class="tree-cell" :class="{ child: row.depth > 0 }">
              <span
                v-for="(cont, i) in row.ancestors"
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
                :title="row.expanded ? '收起子分类' : '展开子分类'"
                :aria-label="row.expanded ? '收起子分类' : '展开子分类'"
                @click.stop="toggleRow(row)"
              >
                <el-icon><CaretRight /></el-icon>
              </button>
              <span v-else class="tree-toggle placeholder"></span>
              <span class="cate-icon">
                <img v-if="isImageIcon(row.category.icon)" :src="iconSrc(row.category.icon)" alt="" referrerpolicy="no-referrer" />
                <span v-else-if="row.category.icon" class="cate-emoji">{{ row.category.icon }}</span>
                <span v-else class="cate-letter">{{ (row.category.name || '?').slice(0, 1).toUpperCase() }}</span>
              </span>
              <span class="cate-name">{{ row.category.name }}</span>
              <span v-if="row.hasChildren" class="cate-count">{{ row.category.children?.length }} 个子类</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="描述" min-width="190" show-overflow-tooltip>
          <template #default="{ row }">
            <span :class="row.category.description ? 'desc-text' : 'muted'">{{ row.category.description || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="可见性" width="96">
          <template #default="{ row }">
            <span class="vis-pill" :class="row.category.is_public ? 'public' : 'private'">
              <i></i>{{ row.category.is_public ? '公开' : '私有' }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="权重" width="80">
          <template #default="{ row }"><span class="weight-chip">{{ row.category.sort_order }}</span></template>
        </el-table-column>
        <el-table-column label="操作" width="222" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button link type="primary" :icon="Plus" @click="openCreate(row.category.id)">子分类</el-button>
              <el-button link type="primary" :icon="Edit" @click="openEdit(row.category)">编辑</el-button>
              <el-button link type="primary" :icon="Top" title="上移" class="icon-only" @click="move(row.category, 'up')" />
              <el-button link type="primary" :icon="Bottom" title="下移" class="icon-only" @click="move(row.category, 'down')" />
              <el-button link type="danger" :icon="Delete" title="删除" class="icon-only" @click="remove(row.category)" />
            </div>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialogOpen" :title="editingId ? '编辑分类' : '新增分类'" width="min(560px, 95vw)" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="分类名称" required><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="父级分类">
          <el-select v-model="form.parent_id" clearable placeholder="无（作为顶级分类）" style="width: 100%">
            <el-option
              v-for="c in flatList"
              :key="c.id"
              :label="c.name"
              :value="c.id"
              :disabled="disabledParentIds.has(c.id)"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="图标">
          <div class="icon-picker">
            <div class="preset-row">
              <button
                v-for="p in iconPresets"
                :key="p"
                type="button"
                class="preset-icon"
                :class="{ active: form.icon === p }"
                @click="form.icon = p"
              >{{ p }}</button>
            </div>
            <div class="icon-actions">
              <input ref="iconInput" type="file" accept="image/*" class="hidden-file" @change="onIconFileChange" />
              <el-button size="small" :loading="uploadingIcon" @click="pickIcon"><el-icon><Upload /></el-icon> 上传图标</el-button>
              <el-button size="small" text type="danger" @click="form.icon = ''">清除</el-button>
            </div>
            <div class="icon-current">
              <img v-if="isImageIcon(form.icon)" :src="iconSrc(form.icon)" class="category-avatar" alt="icon" />
              <span v-else-if="form.icon" class="category-emoji">{{ form.icon }}</span>
              <span v-else class="muted">未设置图标</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>
        <el-row :gutter="16">
          <el-col :span="12"><el-form-item label="权重"><el-input-number v-model="form.sort_order" :min="0" style="width: 100%" /></el-form-item></el-col>
          <el-col :span="12"><el-form-item label="是否公开"><el-switch v-model="form.is_public" /></el-form-item></el-col>
        </el-row>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="moveOpen" title="批量移动到父级" width="min(440px, 95vw)" destroy-on-close>
      <p class="dialog-tip">将选中的 {{ selectedRows.length }} 个分类移动到以下父级（选择"无"则为顶级分类）。所选分类及其子孙不可作为目标。</p>
      <el-select v-model="batchMoveParent" clearable placeholder="无（作为顶级分类）" style="width: 100%">
        <el-option
          v-for="c in flatList"
          :key="c.id"
          :label="c.name"
          :value="c.id"
          :disabled="selectedWithDescendants.has(c.id)"
        />
      </el-select>
      <template #footer>
        <el-button @click="moveOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmBatchMove">确定移动</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="editBatchOpen" title="批量修改分类" width="min(460px, 95vw)" destroy-on-close>
      <p class="dialog-tip">仅勾选的项会被修改。将应用于选中的 {{ selectedRows.length }} 个分类。</p>
      <el-form label-position="top">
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
      </el-form>
      <template #footer>
        <el-button @click="editBatchOpen = false">取消</el-button>
        <el-button type="primary" :loading="batchBusy" @click="confirmBatchEdit">确定修改</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="deleteBatchOpen" title="批量删除分类" width="min(480px, 95vw)" destroy-on-close>
      <p class="dialog-tip">删除选中的 {{ selectedRows.length }} 个分类（若某个分类是另一个所选分类的子孙，则只删除上层）。</p>
      <el-form label-position="top">
        <el-form-item label="删除方式">
          <el-radio-group v-model="batchDeleteMode">
            <el-radio-button value="move">转移书签后删除</el-radio-button>
            <el-radio-button value="cascade">级联删除（含书签）</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="batchDeleteMode === 'move'" label="接收书签的分类">
          <el-select v-model="batchDeleteTarget" clearable placeholder="留空则转移到各自上级（含书签时可能为必填）" style="width: 100%">
            <el-option
              v-for="c in allFlat"
              :key="c.id"
              :label="c.name"
              :value="c.id"
              :disabled="selectedWithDescendants.has(c.id)"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="deleteBatchOpen = false">取消</el-button>
        <el-button type="danger" :loading="batchBusy" @click="confirmBatchDelete">确定删除</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 14px; flex-wrap: wrap; margin-bottom: 18px; }
.page-title h2 { margin: 0 0 6px; font-size: 26px; font-weight: 800; letter-spacing: -0.025em; }
.page-title p { margin: 0; color: var(--navnext-text-2); font-size: 13px; }
.head-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.head-actions :deep(.el-button + .el-button) { margin-left: 0; }
.batch-bar {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; padding: 10px 14px;
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 32%, transparent);
  background: linear-gradient(135deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-accent) 8%, var(--navnext-surface)));
  border-radius: 14px;
}
.batch-count { font-weight: 700; font-size: 13px; margin-right: 4px; color: var(--navnext-primary); }

.table-panel {
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 18px; box-shadow: var(--navnext-shadow-sm);
  padding: 6px 8px 8px; overflow: hidden;
}
.table-panel :deep(.el-table) { --el-table-header-bg-color: transparent; background: transparent; }
.table-panel :deep(.el-table th.el-table__cell) {
  background: transparent !important; border-bottom: 1px solid var(--navnext-border);
  padding: 10px 0 8px;
}
.table-panel :deep(.el-table td.el-table__cell) { padding: 10px 0; border-bottom-color: color-mix(in srgb, var(--navnext-border) 72%, transparent); }
.table-panel :deep(.el-table .el-table__row:last-child td.el-table__cell) { border-bottom: 0; }
.table-panel :deep(.el-table__row) { transition: background .14s ease; }
.table-panel :deep(.el-table__row:hover > td.el-table__cell) { background: color-mix(in srgb, var(--navnext-primary) 4%, transparent) !important; }
.table-panel :deep(.el-table-fixed-column--right) {
  background: var(--navnext-surface) !important;
  box-shadow: -8px 0 14px -12px rgba(15, 20, 35, .25);
}
.table-panel :deep(.el-table__row:hover .el-table-fixed-column--right) {
  background: color-mix(in srgb, var(--navnext-primary) 4%, var(--navnext-surface)) !important;
}
.table-panel :deep(.el-table tr.row-child > td.el-table__cell) {
  background: color-mix(in srgb, var(--navnext-primary) 4%, var(--navnext-surface)) !important;
}
.table-panel :deep(.el-table tr.row-child:hover > td.el-table__cell) {
  background: color-mix(in srgb, var(--navnext-primary) 8%, var(--navnext-surface)) !important;
}
.table-panel :deep(.el-table tr.row-child .el-table-fixed-column--right) {
  background: color-mix(in srgb, var(--navnext-primary) 4%, var(--navnext-surface)) !important;
}
.table-panel :deep(.el-table tr.row-child:hover .el-table-fixed-column--right) {
  background: color-mix(in srgb, var(--navnext-primary) 8%, var(--navnext-surface)) !important;
}
.table-panel :deep(.el-table th.el-table__cell.el-table-fixed-column--right) {
  background: var(--navnext-surface) !important;
  box-shadow: -8px 0 14px -12px rgba(15, 20, 35, .25);
}

.tree-cell { display: flex; align-items: center; min-width: 0; min-height: 34px; }
.tree-vline, .tree-elbow {
  position: relative; flex-shrink: 0; width: 20px; align-self: stretch;
  margin-top: -10px; margin-bottom: -10px;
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
  display: grid; place-items: center; margin-right: 2px;
  transition: background .15s ease, color .15s ease;
}
.tree-toggle .el-icon { font-size: 13px; transition: transform .18s ease; }
.tree-toggle.open .el-icon { transform: rotate(90deg); }
.tree-toggle:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.tree-toggle.placeholder { visibility: hidden; pointer-events: none; }
.cate-icon {
  width: 32px; height: 32px; border-radius: 10px; flex-shrink: 0; display: grid; place-items: center;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 10%, var(--navnext-surface)));
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 12%, transparent);
  color: var(--navnext-primary); overflow: hidden;
  transition: width .15s ease, height .15s ease;
}
.cate-icon img { width: 100%; height: 100%; object-fit: contain; padding: 5px; background: var(--navnext-surface); }
.cate-emoji { font-size: 16px; line-height: 1; }
.cate-letter { font-weight: 750; font-size: 13.5px; }
.tree-cell.child .cate-icon { width: 28px; height: 28px; border-radius: 8px; }
.tree-cell.child .cate-letter { font-size: 12px; }
.cate-name { margin-left: 9px; font-weight: 650; font-size: 13.5px; color: var(--navnext-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tree-cell.child .cate-name { font-weight: 550; font-size: 13px; color: var(--navnext-text-2); }
.cate-count {
  flex-shrink: 0; margin-left: 7px; padding: 2px 7px; border-radius: 999px;
  font-size: 10.5px; font-weight: 600; color: var(--navnext-text-3);
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}
.desc-text { color: var(--navnext-text-2); font-size: 12.5px; }
.muted { color: var(--navnext-text-3); }
.vis-pill {
  display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; font-weight: 650;
  padding: 3px 9px; border-radius: 999px; white-space: nowrap;
}
.vis-pill i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.vis-pill.public { color: var(--navnext-success); background: color-mix(in srgb, var(--navnext-success) 13%, transparent); }
.vis-pill.private { color: var(--navnext-warning); background: color-mix(in srgb, var(--navnext-warning) 14%, transparent); }
.weight-chip {
  display: inline-grid; place-items: center; min-width: 30px; padding: 3px 8px; border-radius: 7px;
  font-size: 12px; font-weight: 650; font-variant-numeric: tabular-nums;
  color: var(--navnext-text-2); background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
}
.row-actions { display: inline-flex; align-items: center; gap: 2px; white-space: nowrap; }
.row-actions :deep(.el-button + .el-button) { margin-left: 0; }
.row-actions :deep(.el-button) { padding: 4px 5px; height: auto; font-size: 12.5px; }
.row-actions :deep(.el-button.icon-only) { padding: 4px 6px; }

.dialog-tip { margin: 0 0 14px; font-size: 13px; color: var(--navnext-text-2); line-height: 1.6; }
.category-avatar, .letter-avatar, .category-emoji { width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; }
.category-avatar { object-fit: contain; border: 1px solid var(--navnext-border); }
.category-emoji { font-size: 17px; background: var(--navnext-primary-soft); }
.letter-avatar { background: var(--navnext-primary-soft); color: var(--navnext-primary); font-weight: 700; font-size: 12px; }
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
.icon-actions { display: flex; gap: 8px; align-items: center; }
.icon-current { display: flex; align-items: center; min-height: 28px; }
.hidden-file { display: none; }
.muted { color: var(--navnext-text-2); font-size: 12px; }

@media (max-width: 720px) {
  .page-head { align-items: flex-start; }
  .head-actions { width: 100%; }
  .page-title h2 { font-size: 22px; }
}
</style>
