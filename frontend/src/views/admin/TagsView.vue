<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Edit, Delete, Search, CollectionTag } from '@element-plus/icons-vue'
import { api } from '@/services/api'
import type { Tag } from '@/types/models'

const tags = ref<Tag[]>([])
const loading = ref(true)
const keyword = ref('')
const dialogOpen = ref(false)
const editingId = ref<number | null>(null)
const saving = ref(false)
const form = reactive({ name: '', color: '#4f6ef7', sort_order: 0 })

const selecting = ref(false)
const selectedIds = ref<number[]>([])

const colorPresets = [
  '#4f6ef7', '#7c5cff', '#0ea5e9', '#10b981',
  '#f59e0b', '#ef4444', '#ec4899', '#64748b',
]

const filteredTags = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return tags.value
  return tags.value.filter((t) => t.name.toLowerCase().includes(q))
})

const selectedCount = computed(() => selectedIds.value.length)
const allFilteredSelected = computed(
  () => filteredTags.value.length > 0 && filteredTags.value.every((t) => selectedIds.value.includes(t.id)),
)
const partialSelected = computed(() => selectedCount.value > 0 && !allFilteredSelected.value)

function tagVars(t: Tag): Record<string, string> {
  return { '--tag-c': t.color || 'var(--navnext-primary)' }
}

async function load() {
  loading.value = true
  const res = await api.adminTags()
  tags.value = res.code === 0 && res.data ? res.data : []
  const validIds = new Set(tags.value.map((t) => t.id))
  selectedIds.value = selectedIds.value.filter((id) => validIds.has(id))
  if (!tags.value.length) selecting.value = false
  loading.value = false
}
onMounted(load)

function toggleSelecting() {
  selecting.value = !selecting.value
  if (!selecting.value) selectedIds.value = []
}

function isSelected(id: number): boolean {
  return selectedIds.value.includes(id)
}

function toggleSelect(id: number) {
  const idx = selectedIds.value.indexOf(id)
  if (idx >= 0) selectedIds.value.splice(idx, 1)
  else selectedIds.value.push(id)
}

function toggleSelectAll() {
  if (allFilteredSelected.value) {
    const visible = new Set(filteredTags.value.map((t) => t.id))
    selectedIds.value = selectedIds.value.filter((id) => !visible.has(id))
    return
  }
  const merged = new Set(selectedIds.value)
  for (const t of filteredTags.value) merged.add(t.id)
  selectedIds.value = Array.from(merged)
}

async function removeSelected() {
  const ids = [...selectedIds.value]
  if (!ids.length) return
  try {
    await ElMessageBox.confirm(
      `确定删除选中的 ${ids.length} 个标签吗？已关联的书签将不再显示这些标签。`,
      '批量删除标签',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  const res = await api.batchDeleteTags(ids)
  if (res.code !== 0) { ElMessage.error(res.message || '删除失败'); return }
  ElMessage.success(`已删除 ${ids.length} 个标签`)
  selectedIds.value = []
  await load()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, { name: '', color: '#4f6ef7', sort_order: 0 })
  dialogOpen.value = true
}
function openEdit(t: Tag) {
  editingId.value = t.id
  Object.assign(form, { name: t.name, color: t.color ?? '#4f6ef7', sort_order: t.sort_order })
  dialogOpen.value = true
}
async function save() {
  if (!form.name.trim()) { ElMessage.warning('请输入标签名称'); return }
  saving.value = true
  const data = { name: form.name.trim(), color: form.color || '#4f6ef7', sort_order: form.sort_order }
  const res = editingId.value ? await api.updateTag(editingId.value, data) : await api.createTag(data)
  saving.value = false
  if (res.code !== 0) { ElMessage.error(res.message); return }
  ElMessage.success('已保存')
  dialogOpen.value = false
  await load()
}
async function remove(t: Tag) {
  try {
    await ElMessageBox.confirm(`删除标签「${t.name}」？已关联的书签将不再显示该标签。`, '确认删除', {
      type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
    })
  } catch {
    return
  }
  const res = await api.deleteTag(t.id)
  if (res.code !== 0) { ElMessage.error(res.message); return }
  selectedIds.value = selectedIds.value.filter((id) => id !== t.id)
  ElMessage.success('已删除')
  await load()
}
</script>

<template>
  <div class="tags-page">
    <div class="page-head">
      <div class="page-title">
        <h2>标签管理</h2>
        <p>共 {{ tags.length }} 个标签，用于书签的补充分类与快速检索</p>
      </div>
      <el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon> 新增标签</el-button>
    </div>

    <div class="toolbar">
      <el-input
        v-model="keyword"
        placeholder="搜索标签名称"
        clearable
        class="search-input"
        :prefix-icon="Search"
      />
      <span class="result-count">显示 <strong>{{ filteredTags.length }}</strong> / {{ tags.length }} 个标签</span>
      <el-button
        v-if="tags.length"
        :type="selecting ? 'primary' : 'default'"
        @click="toggleSelecting"
      >{{ selecting ? '退出批量' : '批量管理' }}</el-button>
    </div>

    <transition name="batch-bar">
      <div v-if="selecting && tags.length" class="batch-bar">
        <el-checkbox
          :model-value="allFilteredSelected"
          :indeterminate="partialSelected"
          @change="toggleSelectAll"
        >全选当前列表</el-checkbox>
        <span class="batch-count">已选 <strong>{{ selectedCount }}</strong> 个标签</span>
        <el-button type="danger" :icon="Delete" :disabled="!selectedCount" @click="removeSelected">
          删除所选{{ selectedCount ? `（${selectedCount}）` : '' }}
        </el-button>
      </div>
    </transition>

    <div v-loading="loading" class="tag-panel">
      <div v-if="filteredTags.length" class="tag-grid">
        <div
          v-for="t in filteredTags"
          :key="t.id"
          class="tag-card"
          :class="{ selectable: selecting, selected: selecting && isSelected(t.id) }"
          :style="tagVars(t)"
          @click="selecting && toggleSelect(t.id)"
        >
          <div class="tag-card-top">
            <div class="tag-card-left">
              <span v-if="selecting" class="tag-check" @click.stop>
                <el-checkbox :model-value="isSelected(t.id)" @change="toggleSelect(t.id)" />
              </span>
              <span class="tag-pill"><i class="tag-dot"></i>{{ t.name }}</span>
            </div>
            <span class="tag-weight" title="权重">权重 {{ t.sort_order }}</span>
          </div>
          <div class="tag-card-bottom">
            <span class="tag-color" :title="t.color || '默认颜色'">
              <i class="color-chip" :style="{ background: t.color || 'var(--navnext-primary)' }"></i>
              {{ t.color || '默认' }}
            </span>
            <div class="tag-actions">
              <el-button link type="primary" :icon="Edit" @click.stop="openEdit(t)">编辑</el-button>
              <el-button link type="danger" :icon="Delete" @click.stop="remove(t)">删除</el-button>
            </div>
          </div>
        </div>
      </div>
      <div v-else-if="!loading" class="empty-block">
        <div class="empty-icon"><el-icon><CollectionTag /></el-icon></div>
        <p>{{ keyword ? `没有匹配“${keyword}”的标签` : '还没有标签，点击右上角「新增标签」创建第一个标签' }}</p>
      </div>
    </div>

    <el-dialog v-model="dialogOpen" :title="editingId ? '编辑标签' : '新增标签'" width="min(460px, 95vw)" align-center destroy-on-close>
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="标签名称" required>
          <el-input v-model="form.name" placeholder="例如：工具、AI、学习" maxlength="64" />
        </el-form-item>
        <el-form-item label="颜色">
          <div class="color-editor">
            <div class="color-presets">
              <button
                v-for="c in colorPresets"
                :key="c"
                type="button"
                class="swatch"
                :class="{ active: (form.color || '').toLowerCase() === c.toLowerCase() }"
                :style="{ background: c }"
                :title="c"
                :aria-label="`选择颜色 ${c}`"
                @click="form.color = c"
              ></button>
            </div>
            <div class="color-row">
              <el-color-picker v-model="form.color" />
              <span class="color-value">{{ form.color || '#4f6ef7' }}</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item label="权重">
          <el-input-number v-model="form.sort_order" :min="0" style="width: 100%" />
        </el-form-item>
        <div class="tag-preview">
          <span class="preview-label">效果预览</span>
          <span class="tag-pill preview" :style="{ '--tag-c': form.color || '#4f6ef7' }">
            <i class="tag-dot"></i>{{ form.name.trim() || '标签名称' }}
          </span>
        </div>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 18px; }
.page-title h2 { margin: 0 0 6px; font-size: 26px; font-weight: 800; letter-spacing: -0.025em; }
.page-title p { margin: 0; color: var(--navnext-text-2); font-size: 13px; }

.toolbar {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 12px 14px; margin-bottom: 14px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 16px; box-shadow: var(--navnext-shadow-sm);
}
.search-input { width: 280px; max-width: 100%; }
.result-count { margin-left: auto; font-size: 12px; color: var(--navnext-text-2); white-space: nowrap; }
.result-count strong { color: var(--navnext-text); font-weight: 700; }

.batch-bar {
  display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  padding: 10px 14px; margin-bottom: 14px;
  border-radius: 14px;
  background: color-mix(in srgb, var(--navnext-danger) 6%, var(--navnext-surface));
  border: 1px solid color-mix(in srgb, var(--navnext-danger) 28%, var(--navnext-border));
  box-shadow: var(--navnext-shadow-sm);
}
.batch-count { font-size: 12.5px; color: var(--navnext-text-2); }
.batch-count strong { color: var(--navnext-text); font-weight: 700; }
.batch-bar .el-button { margin-left: auto; }
.batch-bar-enter-active, .batch-bar-leave-active { transition: opacity .18s ease, transform .18s ease; }
.batch-bar-enter-from, .batch-bar-leave-to { opacity: 0; transform: translateY(-6px); }

.tag-panel {
  min-height: 220px; padding: 16px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 18px; box-shadow: var(--navnext-shadow-sm);
}
.tag-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(228px, 1fr)); gap: 12px;
}
.tag-card {
  display: flex; flex-direction: column; gap: 14px; padding: 13px 14px 10px;
  border-radius: 14px;
  background: linear-gradient(135deg, color-mix(in srgb, var(--tag-c) 9%, var(--navnext-surface)), var(--navnext-surface) 72%);
  border: 1px solid color-mix(in srgb, var(--tag-c) 22%, var(--navnext-border));
  transition: transform .16s ease, box-shadow .16s ease, border-color .16s ease;
}
.tag-card:hover {
  transform: translateY(-2px);
  border-color: color-mix(in srgb, var(--tag-c) 46%, var(--navnext-border));
  box-shadow: 0 10px 24px color-mix(in srgb, var(--tag-c) 15%, transparent);
}
.tag-card.selectable { cursor: pointer; }
.tag-card.selected {
  border-color: var(--tag-c);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--tag-c) 38%, transparent), 0 10px 24px color-mix(in srgb, var(--tag-c) 16%, transparent);
}
.tag-card-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-width: 0; }
.tag-card-left { display: inline-flex; align-items: center; gap: 8px; min-width: 0; }
.tag-check { display: inline-flex; align-items: center; flex-shrink: 0; }
.tag-check :deep(.el-checkbox) { height: auto; margin-right: 0; }
.tag-check :deep(.el-checkbox__label) { display: none; }
.tag-pill {
  display: inline-flex; align-items: center; gap: 6px; min-width: 0;
  padding: 4px 11px; border-radius: 999px;
  font-size: 12.5px; font-weight: 650; line-height: 1.4;
  color: var(--tag-c);
  background: color-mix(in srgb, var(--tag-c) 13%, var(--navnext-surface));
  border: 1px solid color-mix(in srgb, var(--tag-c) 32%, transparent);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.tag-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--tag-c); flex-shrink: 0; }
.tag-weight {
  flex-shrink: 0; font-size: 10.5px; font-weight: 600; color: var(--navnext-text-3);
  padding: 2px 7px; border-radius: 999px; background: var(--navnext-surface-2);
  border: 1px solid var(--navnext-border);
}
.tag-card-bottom {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding-top: 8px; border-top: 1px dashed color-mix(in srgb, var(--tag-c) 20%, var(--navnext-border));
}
.tag-color {
  display: inline-flex; align-items: center; gap: 6px; min-width: 0;
  font-size: 11px; color: var(--navnext-text-3); font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.color-chip { width: 10px; height: 10px; border-radius: 3px; flex-shrink: 0; box-shadow: inset 0 0 0 1px rgba(0, 0, 0, .08); }
.tag-actions { display: inline-flex; align-items: center; gap: 2px; flex-shrink: 0; }
.tag-actions :deep(.el-button + .el-button) { margin-left: 0; }
.tag-actions :deep(.el-button) { padding: 4px 5px; height: auto; font-size: 12.5px; }

.empty-block { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; padding: 56px 20px; color: var(--navnext-text-2); font-size: 13px; }
.empty-block p { margin: 0; }
.empty-icon {
  width: 56px; height: 56px; border-radius: 17px; display: grid; place-items: center; font-size: 26px;
  color: var(--navnext-primary); background: var(--navnext-primary-soft);
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 18%, transparent);
}

.color-editor { display: flex; flex-direction: column; gap: 10px; width: 100%; }
.color-presets { display: flex; flex-wrap: wrap; gap: 8px; }
.swatch {
  width: 26px; height: 26px; border-radius: 8px; border: 2px solid var(--navnext-surface);
  cursor: pointer; padding: 0; box-shadow: 0 0 0 1px var(--navnext-border);
  transition: transform .14s ease, box-shadow .14s ease;
}
.swatch:hover { transform: translateY(-2px); }
.swatch.active { box-shadow: 0 0 0 2px var(--navnext-surface), 0 0 0 4px var(--navnext-primary); }
.color-row { display: flex; align-items: center; gap: 10px; font-size: 13px; color: var(--navnext-text-2); }
.color-value { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: var(--navnext-text-2); }
.tag-preview {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px 12px; border-radius: 11px;
  background: var(--navnext-surface-2); border: 1px dashed var(--navnext-border-strong);
}
.preview-label { font-size: 12px; color: var(--navnext-text-3); }

@media (max-width: 720px) {
  .page-title h2 { font-size: 22px; }
  .search-input { width: 100%; }
  .result-count { margin-left: 0; }
  .tag-grid { grid-template-columns: 1fr 1fr; gap: 10px; }
  .tag-card { padding: 11px 11px 8px; }
}
@media (max-width: 480px) {
  .tag-grid { grid-template-columns: 1fr; }
}
</style>
