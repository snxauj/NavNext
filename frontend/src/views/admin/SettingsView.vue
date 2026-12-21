<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  CaretRight, Check, CircleCheckFilled, Clock, Connection, Delete, Edit, Key, Lock, Plus, RefreshLeft, Setting, User, View, WarningFilled,
} from '@element-plus/icons-vue'
import { api } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import type {
  AIProfileInput, AIProfilePublic, AITestInput, AutoTagMode, DisplaySettings, FeatureSetting, SystemSettings, UserAccount,
} from '@/types/models'

const auth = useAuthStore()
const loading = ref(true)
const ais = ref<AIProfilePublic[]>([])
const features = ref<FeatureSetting[]>([])
const activeTab = ref<'ai' | 'features' | 'display' | 'users'>('ai')
const enabledFeatureCount = computed(() => features.value.filter((f) => f.enabled).length)
type FeatureSnapshot = { enabled: boolean; ai_id: string; prompt: string }
const savedFeatures = ref<Record<string, FeatureSnapshot>>({})

function snapshotFeatures(list: FeatureSetting[]): Record<string, FeatureSnapshot> {
  const map: Record<string, FeatureSnapshot> = {}
  for (const f of list) map[f.key] = { enabled: f.enabled, ai_id: f.ai_id, prompt: f.prompt }
  return map
}

function applySettings(data: SystemSettings) {
  ais.value = data.ais ?? []
  features.value = (data.features ?? []).map((f) => ({ ...f }))
  savedFeatures.value = snapshotFeatures(features.value)
  const mode: AutoTagMode = data.auto_tag_mode === 'auto_create' ? 'auto_create' : 'existing_only'
  autoTagMode.value = mode
  savedAutoTagMode.value = mode
  for (const f of features.value) {
    if (!(f.key in expandedFeatures.value)) expandedFeatures.value[f.key] = false
  }
}

async function load() {
  loading.value = true
  try {
    const [res] = await Promise.all([api.getAISettings(), loadDisplay(), loadUsers()])
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '加载设置失败'); return }
    applySettings(res.data)
  } finally {
    loading.value = false
  }
}
onMounted(load)

// --- AI profiles ---
const avatarGradients = [
  'linear-gradient(135deg, #4f6ef7, #7c5cff)',
  'linear-gradient(135deg, #0ea5e9, #2563eb)',
  'linear-gradient(135deg, #f59e0b, #ef4444)',
  'linear-gradient(135deg, #10b981, #0d9488)',
  'linear-gradient(135deg, #ec4899, #8b5cf6)',
]
function avatarGradient(index: number): string { return avatarGradients[index % avatarGradients.length] }
function avatarText(name: string): string { return (name || 'AI').trim().slice(0, 1).toUpperCase() }

function usedByFeatures(aiId: string): FeatureSetting[] {
  return features.value.filter((f) => f.ai_id === aiId)
}

function toInputBase(p: AIProfilePublic): AIProfileInput {
  // API key intentionally omitted: leaving it blank keeps the stored key.
  return { id: p.id, name: p.name, base_url: p.base_url, model: p.model, timeout: p.timeout }
}

const testingId = ref<string | null>(null)

async function testSaved(p: AIProfilePublic) {
  testingId.value = p.id
  try {
    const res = await api.testAISettings({
      id: p.id, base_url: p.base_url, model: p.model, timeout: p.timeout,
    })
    if (res.code !== 0 || !res.data) {
      ElMessage.error(`${p.name}：${res.message || '连接失败'}`)
      return
    }
    const reply = res.data.reply ? `，模型回复：${res.data.reply}` : ''
    ElMessage.success(`${p.name} 连接成功（${res.data.latency_ms} ms）${reply}`)
  } finally {
    testingId.value = null
  }
}

async function removeProfile(p: AIProfilePublic) {
  const used = usedByFeatures(p.id)
  const tip = used.length
    ? `该 AI 正被「${used.map((f) => f.name).join('、')}」使用，删除后对应功能会自动关闭，需要重新选择 AI。`
    : '删除后无法恢复，已保存的 API Key 也会一并移除。'
  try {
    await ElMessageBox.confirm(`确定删除 AI「${p.name}」吗？${tip}`, '删除 AI', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  const payloadAis = ais.value.filter((x) => x.id !== p.id).map(toInputBase)
  const res = await api.updateAISettings({ ais: payloadAis })
  if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '删除失败'); return }
  applySettings(res.data)
  ElMessage.success('AI 已删除')
}

// --- AI edit dialog ---
const dialogOpen = ref(false)
const editingId = ref<string | null>(null)
const dialogSaving = ref(false)
const dialogTesting = ref(false)
const provider = ref('')
const clearStoredKey = ref(false)
const editingMeta = reactive({ has_api_key: false, api_key_masked: '' })
const form = reactive({ name: '', base_url: '', api_key: '', model: '', timeout: 20 })

const presets = [
  { value: 'openai', label: 'OpenAI', base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
  { value: 'deepseek', label: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
  { value: 'qwen', label: '通义千问（DashScope）', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { value: 'zhipu', label: '智谱 AI', base_url: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-flash' },
  { value: 'ollama', label: 'Ollama（本地，无需 Key）', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' },
]

const keyPlaceholder = computed(() => {
  if (editingId.value) {
    if (editingMeta.has_api_key) {
      return clearStoredKey.value
        ? '保存后将清除已保存的 Key，也可直接填写新的 Key 替换'
        : `已配置：${editingMeta.api_key_masked}，留空保持不变`
    }
    return '未配置 API Key，可填写新的 Key（本地 Ollama 等可留空）'
  }
  return '填写 API Key（本地 Ollama 等无需鉴权的服务可留空）'
})

function openCreate() {
  editingId.value = null
  provider.value = ''
  clearStoredKey.value = false
  editingMeta.has_api_key = false
  editingMeta.api_key_masked = ''
  Object.assign(form, { name: '', base_url: '', api_key: '', model: '', timeout: 20 })
  dialogOpen.value = true
}

function openEdit(p: AIProfilePublic) {
  editingId.value = p.id
  provider.value = ''
  clearStoredKey.value = false
  editingMeta.has_api_key = p.has_api_key
  editingMeta.api_key_masked = p.api_key_masked
  Object.assign(form, {
    name: p.name,
    base_url: p.base_url,
    api_key: '',
    model: p.model,
    timeout: p.timeout || 20,
  })
  dialogOpen.value = true
}

function applyPreset(value: string) {
  if (!value) return
  const preset = presets.find((p) => p.value === value)
  if (!preset) return
  form.base_url = preset.base_url
  form.model = preset.model
  if (!form.name.trim()) form.name = preset.label.replace(/（.*?）/g, '').trim()
}

function validateForm(): boolean {
  if (!form.name.trim()) { ElMessage.warning('请填写 AI 名称'); return false }
  if (!form.base_url.trim()) { ElMessage.warning('请填写 AI 接口地址'); return false }
  if (!/^https?:\/\//i.test(form.base_url.trim())) { ElMessage.warning('接口地址需以 http:// 或 https:// 开头'); return false }
  if (!form.model.trim()) { ElMessage.warning('请填写模型名称'); return false }
  return true
}

async function testProfile() {
  if (!validateForm()) return
  dialogTesting.value = true
  try {
    const payload: AITestInput = {
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      timeout: form.timeout,
    }
    if (form.api_key.trim()) payload.api_key = form.api_key.trim()
    else if (editingId.value && !clearStoredKey.value) payload.id = editingId.value
    const res = await api.testAISettings(payload)
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '连接失败'); return }
    const reply = res.data.reply ? `，模型回复：${res.data.reply}` : ''
    ElMessage.success(`连接成功（${res.data.latency_ms} ms）${reply}`)
  } finally {
    dialogTesting.value = false
  }
}

async function saveProfile() {
  if (!validateForm()) return
  dialogSaving.value = true
  try {
    const base = {
      name: form.name.trim(),
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      timeout: form.timeout,
    }
    const newKey = form.api_key.trim()
    let payloadAis: AIProfileInput[]
    if (editingId.value) {
      const item: AIProfileInput = { id: editingId.value, ...base }
      if (newKey) item.api_key = newKey
      else if (clearStoredKey.value) item.clear_api_key = true
      payloadAis = ais.value.map((p) => (p.id === editingId.value ? item : toInputBase(p)))
    } else {
      const item: AIProfileInput = { ...base }
      if (newKey) item.api_key = newKey
      payloadAis = [...ais.value.map(toInputBase), item]
    }
    const res = await api.updateAISettings({ ais: payloadAis })
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '保存失败'); return }
    const wasEditing = Boolean(editingId.value)
    applySettings(res.data)
    dialogOpen.value = false
    ElMessage.success(wasEditing ? 'AI 配置已更新' : 'AI 已添加')
  } finally {
    dialogSaving.value = false
  }
}

// --- Features ---
const featureSavingKey = ref<string | null>(null)
const expandedFeatures = ref<Record<string, boolean>>({})
const autoTagMode = ref<AutoTagMode>('existing_only')
const savedAutoTagMode = ref<AutoTagMode>('existing_only')

function isFeatureExpanded(key: string): boolean {
  return Boolean(expandedFeatures.value[key])
}

function toggleFeatureExpand(key: string) {
  expandedFeatures.value[key] = !expandedFeatures.value[key]
}

function featureDirty(f: FeatureSetting): boolean {
  const s = savedFeatures.value[f.key]
  if (!s) return true
  if (s.enabled !== f.enabled || s.ai_id !== f.ai_id || s.prompt !== f.prompt) return true
  return f.key === 'auto_tag' && autoTagMode.value !== savedAutoTagMode.value
}

function onToggleFeature(f: FeatureSetting, val: string | number | boolean) {
  const enabled = Boolean(val)
  if (enabled) {
    if (!ais.value.length) { ElMessage.warning('请先在「AI 设置」中添加 AI 服务'); return }
    if (!f.ai_id || !ais.value.some((a) => a.id === f.ai_id)) f.ai_id = ais.value[0].id
  }
  f.enabled = enabled
}

function resetPrompt(f: FeatureSetting) {
  f.prompt = f.default_prompt
}

async function saveFeature(f: FeatureSetting) {
  if (f.enabled && !f.ai_id) { ElMessage.warning(`请先为「${f.name}」选择一个 AI`); return }
  if (f.enabled && !ais.value.some((a) => a.id === f.ai_id)) {
    ElMessage.warning('所选 AI 已不存在，请重新选择');
    return
  }
  featureSavingKey.value = f.key
  try {
    const res = await api.updateAISettings({
      features: [{
        key: f.key,
        enabled: f.enabled,
        ai_id: f.ai_id,
        ...(f.supports_prompt ? { prompt: f.prompt.trim() } : {}),
      }],
      ...(f.key === 'auto_tag' ? { auto_tag_mode: autoTagMode.value } : {}),
    })
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '保存失败'); return }
    applySettings(res.data)
    ElMessage.success(`「${f.name}」设置已保存`)
  } finally {
    featureSavingKey.value = null
  }
}

// --- Display settings ---
const displayForm = reactive<DisplaySettings>({
  show_tags: true,
  show_public_description: true,
  show_private_description: true,
  smart_description: true,
  collapse_categories_by_default: true,
})
const savedDisplay = ref<DisplaySettings>({ ...displayForm })
const displaySaving = ref(false)
const displayDirty = computed(() =>
  savedDisplay.value.show_tags !== displayForm.show_tags ||
  savedDisplay.value.show_public_description !== displayForm.show_public_description ||
  savedDisplay.value.show_private_description !== displayForm.show_private_description ||
  savedDisplay.value.smart_description !== displayForm.smart_description ||
  savedDisplay.value.collapse_categories_by_default !== displayForm.collapse_categories_by_default,
)

async function loadDisplay() {
  const res = await api.getDisplaySettings()
  if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '加载显示设置失败'); return }
  Object.assign(displayForm, res.data)
  savedDisplay.value = { ...res.data }
}

async function saveDisplay() {
  displaySaving.value = true
  try {
    const res = await api.updateDisplaySettings({ ...displayForm })
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '保存失败'); return }
    Object.assign(displayForm, res.data)
    savedDisplay.value = { ...res.data }
    ElMessage.success('显示设置已保存')
  } finally {
    displaySaving.value = false
  }
}

// --- Accounts ---
const users = ref<UserAccount[]>([])
const usersLoading = ref(false)

async function loadUsers() {
  usersLoading.value = true
  try {
    const res = await api.adminUsers()
    if (res.code !== 0 || !res.data) { ElMessage.error(res.message || '加载账号失败'); return }
    users.value = res.data
  } finally {
    usersLoading.value = false
  }
}

const userDialogOpen = ref(false)
const userSaving = ref(false)
const userForm = reactive({ username: '', password: '', confirm: '' })

function openCreateUser() {
  Object.assign(userForm, { username: '', password: '', confirm: '' })
  userDialogOpen.value = true
}

async function submitCreateUser() {
  const username = userForm.username.trim()
  if (username.length < 2) { ElMessage.warning('用户名至少 2 个字符'); return }
  if (userForm.password.length < 8) { ElMessage.warning('密码长度至少 8 位'); return }
  if (userForm.password !== userForm.confirm) { ElMessage.warning('两次输入的密码不一致'); return }
  userSaving.value = true
  try {
    const res = await api.createUser({ username, password: userForm.password })
    if (res.code !== 0) { ElMessage.error(res.message || '创建账号失败'); return }
    ElMessage.success('账号已创建')
    userDialogOpen.value = false
    await loadUsers()
  } finally {
    userSaving.value = false
  }
}

const passwordDialogOpen = ref(false)
const passwordSaving = ref(false)
const passwordTarget = ref<UserAccount | null>(null)
const passwordForm = reactive({ newPassword: '', confirm: '' })

function isSelf(u: UserAccount): boolean {
  return auth.user?.username === u.username
}

function openResetPassword(u: UserAccount) {
  passwordTarget.value = u
  Object.assign(passwordForm, { newPassword: '', confirm: '' })
  passwordDialogOpen.value = true
}

async function submitResetPassword() {
  const target = passwordTarget.value
  if (!target) return
  if (passwordForm.newPassword.length < 8) { ElMessage.warning('密码长度至少 8 位'); return }
  if (passwordForm.newPassword !== passwordForm.confirm) { ElMessage.warning('两次输入的密码不一致'); return }
  passwordSaving.value = true
  try {
    const res = await api.updateUserPassword(target.id, passwordForm.newPassword)
    if (res.code !== 0) { ElMessage.error(res.message || '重置密码失败'); return }
    ElMessage.success(`已重置「${target.username}」的密码`)
    passwordDialogOpen.value = false
  } finally {
    passwordSaving.value = false
  }
}

async function removeUser(u: UserAccount) {
  if (isSelf(u)) return
  try {
    await ElMessageBox.confirm(
      `确定删除账号「${u.username}」吗？删除后该账号将无法登录，且操作不可恢复。`,
      '删除账号',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  const res = await api.deleteUser(u.id)
  if (res.code !== 0) {
    ElMessage.error(res.message || '删除账号失败')
    return
  }
  ElMessage.success(`账号「${u.username}」已删除`)
  await loadUsers()
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleString()
}
</script>

<template>
  <div class="settings-page">
    <div class="page-head">
      <h2>系统设置</h2>
      <p>管理可用的 AI 服务、功能、前台显示内容与后台账号</p>
    </div>

    <el-card shadow="never" class="settings-card" v-loading="loading">
      <el-tabs v-model="activeTab" class="settings-tabs">
        <el-tab-pane name="ai">
          <template #label>
            <span class="tab-label">
              <el-icon><Connection /></el-icon>
              <span>AI 设置</span>
              <span class="tab-count">{{ ais.length }}</span>
            </span>
          </template>
          <div class="tab-body">
            <div class="section-head">
              <div class="section-title">
                <div class="section-icon"><el-icon><Connection /></el-icon></div>
                <div>
                  <h3>AI 设置</h3>
                  <p>可添加多个兼容 OpenAI Chat Completions 协议的 AI 服务；编辑时 API Key 留空会保持不变。</p>
                </div>
              </div>
              <el-button type="primary" :icon="Plus" @click="openCreate">新增 AI</el-button>
            </div>

            <div v-if="!ais.length" class="empty-block">
              <div class="empty-icon"><el-icon><Connection /></el-icon></div>
              <p>还没有配置 AI 服务</p>
              <el-button type="primary" :icon="Plus" @click="openCreate">新增 AI</el-button>
            </div>
            <div v-else class="ai-list">
              <div v-for="(p, idx) in ais" :key="p.id" class="ai-card">
                <div class="ai-avatar" :style="{ background: avatarGradient(idx) }">{{ avatarText(p.name) }}</div>
                <div class="ai-main">
                  <div class="ai-name-row">
                    <span class="ai-name">{{ p.name }}</span>
                    <span
                      v-for="f in usedByFeatures(p.id)"
                      :key="f.key"
                      class="usage-chip"
                      :class="{ off: !f.enabled }"
                    >{{ f.name }}{{ f.enabled ? '' : '（未启用）' }}</span>
                  </div>
                  <div class="ai-url" :title="p.base_url">{{ p.base_url }}</div>
                  <div class="ai-meta">
                    <span class="meta-item mono-chip">{{ p.model }}</span>
                    <span class="meta-item"><el-icon><Clock /></el-icon>{{ p.timeout }}s</span>
                    <span class="meta-item" :class="{ muted: !p.has_api_key }">
                      <el-icon><Key /></el-icon>{{ p.has_api_key ? `Key：${p.api_key_masked}` : '未配置 Key' }}
                    </span>
                  </div>
                </div>
                <div class="ai-actions">
                  <el-button size="small" :icon="Connection" :loading="testingId === p.id" @click="testSaved(p)">测试连接</el-button>
                  <el-button size="small" :icon="Edit" @click="openEdit(p)">编辑</el-button>
                  <el-button size="small" type="danger" plain :icon="Delete" @click="removeProfile(p)">删除</el-button>
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane name="features">
          <template #label>
            <span class="tab-label">
              <el-icon><Setting /></el-icon>
              <span>功能</span>
              <span class="tab-count" :class="{ on: enabledFeatureCount > 0 }">{{ enabledFeatureCount }}/{{ features.length }}</span>
            </span>
          </template>
          <div class="tab-body">
            <div class="section-head">
              <div class="section-title">
                <div class="section-icon"><el-icon><Setting /></el-icon></div>
                <div>
                  <h3>功能</h3>
                  <p>启用需要的功能，并选择它使用的 AI 服务；后续新增功能会自动出现在这里。</p>
                </div>
              </div>
            </div>

            <div v-if="!features.length" class="empty-block">
              <p>暂无可用功能</p>
            </div>
            <div v-else class="feature-list">
              <div v-for="f in features" :key="f.key" class="feature-card" :class="{ active: f.enabled, expanded: isFeatureExpanded(f.key) }">
                <div class="feature-head" @click="toggleFeatureExpand(f.key)">
                  <button
                    type="button"
                    class="collapse-toggle"
                    :aria-expanded="isFeatureExpanded(f.key)"
                    :aria-label="isFeatureExpanded(f.key) ? '收起设置' : '展开设置'"
                  >
                    <el-icon :class="{ expanded: isFeatureExpanded(f.key) }"><CaretRight /></el-icon>
                  </button>
                  <div class="feature-title">
                    <div class="feature-name-row">
                      <span class="feature-name">{{ f.name }}</span>
                      <span class="status-pill" :class="{ on: f.enabled }">
                        <span class="status-dot"></span>{{ f.enabled ? '已启用' : '未启用' }}
                      </span>
                      <span v-if="featureDirty(f)" class="dirty-badge">
                        <el-icon><WarningFilled /></el-icon>未保存
                      </span>
                    </div>
                    <p class="feature-desc">{{ f.description }}</p>
                  </div>
                  <div class="feature-head-actions" @click.stop>
                    <span class="collapse-hint">{{ isFeatureExpanded(f.key) ? '收起' : '展开设置' }}</span>
                    <el-switch
                      :model-value="f.enabled"
                      :disabled="!ais.length && !f.enabled"
                      inline-prompt
                      active-text="启用"
                      inactive-text="关闭"
                      @change="onToggleFeature(f, $event)"
                    />
                  </div>
                </div>

                <el-collapse-transition>
                  <div v-show="isFeatureExpanded(f.key)" class="feature-body">
                  <div class="field-block">
                    <div class="field-label">使用的 AI</div>
                    <el-select
                      v-model="f.ai_id"
                      :placeholder="ais.length ? '请选择 AI 服务' : '请先在「AI 设置」中添加 AI 服务'"
                      :disabled="!ais.length"
                      style="width: 100%"
                    >
                      <el-option v-for="a in ais" :key="a.id" :label="`${a.name}（${a.model}）`" :value="a.id" />
                    </el-select>
                    <div v-if="!ais.length" class="field-hint warn">
                      <el-icon><WarningFilled /></el-icon>
                      <span>还没有可用的 AI，请先到「AI 设置」中添加。</span>
                      <el-button link type="primary" size="small" @click="activeTab = 'ai'">前往 AI 设置</el-button>
                    </div>
                    <div v-else-if="f.enabled && !f.ai_id" class="field-hint warn">
                      <el-icon><WarningFilled /></el-icon> 请选择一个 AI 后保存。
                    </div>
                  </div>

                  <div v-if="f.key === 'auto_tag'" class="field-block">
                    <div class="field-label">标签使用方式</div>
                    <div class="mode-options" role="radiogroup" aria-label="标签使用方式">
                      <button
                        type="button"
                        role="radio"
                        :aria-checked="autoTagMode === 'existing_only'"
                        class="mode-option"
                        :class="{ active: autoTagMode === 'existing_only' }"
                        @click="autoTagMode = 'existing_only'"
                      >
                        <span class="mode-radio"></span>
                        <span class="mode-text">
                          <span class="mode-title">
                            仅使用标签管理中的已有标签
                            <span class="mode-default">默认</span>
                          </span>
                          <span class="mode-desc">AI 推荐标签时，只匹配并关联「标签管理」中已存在的标签；不在标签管理中的标签会被忽略，不会自动创建。</span>
                        </span>
                      </button>
                      <button
                        type="button"
                        role="radio"
                        :aria-checked="autoTagMode === 'auto_create'"
                        class="mode-option"
                        :class="{ active: autoTagMode === 'auto_create' }"
                        @click="autoTagMode = 'auto_create'"
                      >
                        <span class="mode-radio"></span>
                        <span class="mode-text">
                          <span class="mode-title">自动创建新标签并加入标签管理</span>
                          <span class="mode-desc">AI 推荐的新标签会自动添加到「标签管理」中，并关联到对应书签。</span>
                        </span>
                      </button>
                    </div>
                  </div>

                  <div v-if="f.supports_prompt" class="field-block">
                    <div class="field-label-row">
                      <span class="field-label">系统提示词</span>
                      <el-button link type="primary" size="small" :icon="RefreshLeft" @click="resetPrompt(f)">恢复默认</el-button>
                    </div>
                    <el-input v-model="f.prompt" type="textarea" :rows="4" placeholder="留空使用默认提示词" />
                  </div>

                  <div class="feature-foot">
                    <span v-if="featureDirty(f)" class="dirty-hint"><el-icon><WarningFilled /></el-icon> 有未保存的修改</span>
                    <span v-else class="saved-hint"><el-icon><CircleCheckFilled /></el-icon> 已保存</span>
                    <el-button
                      type="primary"
                      :icon="Check"
                      :loading="featureSavingKey === f.key"
                      :disabled="!featureDirty(f)"
                      @click="saveFeature(f)"
                    >保存设置</el-button>
                  </div>
                  </div>
                </el-collapse-transition>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane name="display">
          <template #label>
            <span class="tab-label">
              <el-icon><View /></el-icon>
              <span>显示设置</span>
            </span>
          </template>
          <div class="tab-body">
            <div class="section-head">
              <div class="section-title">
                <div class="section-icon"><el-icon><View /></el-icon></div>
                <div>
                  <h3>显示设置</h3>
                  <p>控制前台书签卡片中显示的内容；私有说明仅登录后可见，且受下方开关共同控制。</p>
                </div>
              </div>
            </div>

            <div class="display-list">
              <div class="display-item" :class="{ on: displayForm.show_tags }">
                <div class="display-info">
                  <div class="display-name-row">
                    <span class="display-name">显示标签</span>
                    <span class="status-pill" :class="{ on: displayForm.show_tags }">
                      <span class="status-dot"></span>{{ displayForm.show_tags ? '已开启' : '已关闭' }}
                    </span>
                  </div>
                  <p>在书签卡片底部显示书签关联的标签。</p>
                </div>
                <el-switch v-model="displayForm.show_tags" />
              </div>

              <div class="display-item" :class="{ on: displayForm.smart_description }">
                <div class="display-info">
                  <div class="display-name-row">
                    <span class="display-name">智能显示描述</span>
                    <span class="status-pill" :class="{ on: displayForm.smart_description }">
                      <span class="status-dot"></span>{{ displayForm.smart_description ? '已开启' : '已关闭' }}
                    </span>
                  </div>
                  <p>开启后每书签只显示一条描述：登录且有私有描述时优先显示私有描述，否则显示公有描述，都没有则不显示（绝不显示网址）；此时下方「显示公有说明 / 显示私有说明」两个开关不再生效。关闭后则回到由这两个开关分别控制的模式。</p>
                </div>
                <el-switch v-model="displayForm.smart_description" />
              </div>

              <div class="display-item" :class="{ on: displayForm.show_public_description && !displayForm.smart_description, muted: displayForm.smart_description }">
                <div class="display-info">
                  <div class="display-name-row">
                    <span class="display-name">显示公有说明</span>
                    <span class="status-pill" :class="{ on: displayForm.show_public_description && !displayForm.smart_description }">
                      <span class="status-dot"></span>{{ displayForm.show_public_description && !displayForm.smart_description ? '已开启' : '已关闭' }}
                    </span>
                    <span v-if="displayForm.smart_description" class="display-tag">智能显示中，暂不生效</span>
                  </div>
                  <p>在书签卡片中显示公有描述内容（仅在智能显示关闭时生效）。</p>
                </div>
                <el-switch v-model="displayForm.show_public_description" :disabled="displayForm.smart_description" />
              </div>

              <div class="display-item" :class="{ on: displayForm.show_private_description && !displayForm.smart_description, muted: displayForm.smart_description }">
                <div class="display-info">
                  <div class="display-name-row">
                    <span class="display-name">显示私有说明</span>
                    <span class="status-pill" :class="{ on: displayForm.show_private_description && !displayForm.smart_description }">
                      <span class="status-dot"></span>{{ displayForm.show_private_description && !displayForm.smart_description ? '已开启' : '已关闭' }}
                    </span>
                    <span class="display-tag"><el-icon><Lock /></el-icon>仅登录后可见</span>
                    <span v-if="displayForm.smart_description" class="display-tag">智能显示中，暂不生效</span>
                  </div>
                  <p>在书签卡片中显示私有描述；未登录访客看不到私有说明，服务端也不会向未登录访客下发该字段（仅在智能显示关闭时生效）。</p>
                </div>
                <el-switch v-model="displayForm.show_private_description" :disabled="displayForm.smart_description" />
              </div>

              <div class="display-item" :class="{ on: displayForm.collapse_categories_by_default }">
                <div class="display-info">
                  <div class="display-name-row">
                    <span class="display-name">分类默认折叠</span>
                    <span class="status-pill" :class="{ on: displayForm.collapse_categories_by_default }">
                      <span class="status-dot"></span>{{ displayForm.collapse_categories_by_default ? '已开启' : '已关闭' }}
                    </span>
                  </div>
                  <p>开启后，前台页面左侧分类树默认收起子分类，仅显示顶级分类，点击箭头可展开；关闭后默认展开所有顶级分类。</p>
                </div>
                <el-switch v-model="displayForm.collapse_categories_by_default" />
              </div>
            </div>

            <div class="display-foot">
              <span v-if="displayDirty" class="dirty-hint"><el-icon><WarningFilled /></el-icon> 有未保存的修改</span>
              <span v-else class="saved-hint"><el-icon><CircleCheckFilled /></el-icon> 已保存</span>
              <el-button
                type="primary"
                :icon="Check"
                :loading="displaySaving"
                :disabled="!displayDirty"
                @click="saveDisplay"
              >保存设置</el-button>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane name="users">
          <template #label>
            <span class="tab-label">
              <el-icon><User /></el-icon>
              <span>账号</span>
              <span class="tab-count">{{ users.length }}</span>
            </span>
          </template>
          <div class="tab-body">
            <div class="section-head">
              <div class="section-title">
                <div class="section-icon"><el-icon><User /></el-icon></div>
                <div>
                  <h3>账号管理</h3>
                  <p>创建新的后台账号，为其他账号重置密码或删除账号；修改本人密码请点击右上角头像，在账户菜单中选择「修改密码」。</p>
                </div>
              </div>
              <el-button type="primary" :icon="Plus" @click="openCreateUser">新增账号</el-button>
            </div>

            <div v-loading="usersLoading" class="user-list">
              <div v-for="u in users" :key="u.id" class="user-card">
                <div class="user-avatar">{{ avatarText(u.username) }}</div>
                <div class="user-main">
                  <div class="user-name-row">
                    <span class="user-name">{{ u.username }}</span>
                    <span v-if="auth.user?.username === u.username" class="usage-chip">当前登录</span>
                    <span v-if="!u.is_active" class="usage-chip off">已停用</span>
                  </div>
                  <div class="user-meta">
                    <span class="meta-item"><el-icon><Clock /></el-icon>创建于 {{ formatTime(u.created_at) }}</span>
                    <span class="meta-item"><el-icon><Key /></el-icon>最近登录：{{ formatTime(u.last_login_at) }}</span>
                  </div>
                </div>
                <div class="ai-actions">
                  <span v-if="isSelf(u)" class="self-hint"><el-icon><Lock /></el-icon>本人密码请在右上角账户菜单修改</span>
                  <template v-else>
                    <el-button size="small" :icon="Key" @click="openResetPassword(u)">重置密码</el-button>
                    <el-button size="small" type="danger" plain :icon="Delete" @click="removeUser(u)">删除</el-button>
                  </template>
                </div>
              </div>
              <div v-if="!users.length && !usersLoading" class="empty-block">
                <p>暂无账号</p>
              </div>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <el-dialog
      v-model="dialogOpen"
      :title="editingId ? '编辑 AI' : '新增 AI'"
      width="min(600px, 95vw)"
      align-center
      destroy-on-close
    >
      <el-form label-position="top" class="ai-form" @submit.prevent>
        <el-form-item label="服务商预设">
          <el-select v-model="provider" placeholder="选择预设，自动填充接口地址与模型（可选）" clearable style="width: 100%" @change="applyPreset">
            <el-option v-for="p in presets" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="form.name" maxlength="50" placeholder="例如：DeepSeek、通义千问、本地 Ollama" />
        </el-form-item>
        <el-form-item label="接口地址 Base URL" required>
          <el-input v-model="form.base_url" placeholder="https://api.openai.com/v1" />
          <div class="field-hint">兼容 OpenAI Chat Completions 协议，会自动补全 <code>/chat/completions</code>。</div>
        </el-form-item>
        <el-form-item label="API Key">
          <el-input
            v-model="form.api_key"
            type="password"
            show-password
            autocomplete="new-password"
            :placeholder="keyPlaceholder"
          />
          <div v-if="editingId && editingMeta.has_api_key" class="field-hint key-hint">
            <template v-if="clearStoredKey">
              <span class="warn-text"><el-icon><WarningFilled /></el-icon> 保存后将清除已保存的 Key</span>
              <el-button link type="primary" size="small" @click="clearStoredKey = false">撤销</el-button>
            </template>
            <template v-else>
              <span>已保存 Key：{{ editingMeta.api_key_masked }}</span>
              <el-button link type="danger" size="small" @click="clearStoredKey = true">清除已保存的 Key</el-button>
            </template>
          </div>
        </el-form-item>
        <el-row :gutter="16">
          <el-col :xs="24" :sm="14">
            <el-form-item label="模型名称" required>
              <el-input v-model="form.model" placeholder="gpt-4o-mini" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :sm="10">
            <el-form-item label="请求超时（秒）">
              <el-input-number v-model="form.timeout" :min="3" :max="120" :step="1" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <template #footer>
        <div class="dialog-footer">
          <el-button :icon="Connection" :loading="dialogTesting" @click="testProfile">测试连接</el-button>
          <div class="dialog-footer-right">
            <el-button @click="dialogOpen = false">取消</el-button>
            <el-button type="primary" :icon="Check" :loading="dialogSaving" @click="saveProfile">保存</el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <el-dialog
      v-model="userDialogOpen"
      title="新增账号"
      width="min(440px, 95vw)"
      align-center
      destroy-on-close
    >
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="用户名" required>
          <el-input v-model="userForm.username" maxlength="64" placeholder="至少 2 个字符" autocomplete="off" />
        </el-form-item>
        <el-form-item label="密码" required>
          <el-input v-model="userForm.password" type="password" show-password autocomplete="new-password" placeholder="至少 8 位" />
        </el-form-item>
        <el-form-item label="确认密码" required>
          <el-input v-model="userForm.confirm" type="password" show-password autocomplete="new-password" placeholder="再次输入密码" @keyup.enter="submitCreateUser" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="userDialogOpen = false">取消</el-button>
        <el-button type="primary" :icon="Check" :loading="userSaving" @click="submitCreateUser">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog
      v-model="passwordDialogOpen"
      :title="`重置密码 — ${passwordTarget?.username ?? ''}`"
      width="min(440px, 95vw)"
      align-center
      destroy-on-close
    >
      <div class="reset-tip">
        <el-icon><WarningFilled /></el-icon>
        <span>将为「{{ passwordTarget?.username }}」设置新密码，重置后请通知对方使用新密码登录。</span>
      </div>
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="新密码" required>
          <el-input v-model="passwordForm.newPassword" type="password" show-password autocomplete="new-password" placeholder="至少 8 位" />
        </el-form-item>
        <el-form-item label="确认新密码" required>
          <el-input v-model="passwordForm.confirm" type="password" show-password autocomplete="new-password" placeholder="再次输入新密码" @keyup.enter="submitResetPassword" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="passwordDialogOpen = false">取消</el-button>
        <el-button type="primary" :icon="Check" :loading="passwordSaving" @click="submitResetPassword">重置密码</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.settings-page { max-width: 1040px; }
.page-head { margin-bottom: 18px; }
.page-head h2 { margin: 0 0 6px; font-size: 26px; font-weight: 800; letter-spacing: -0.025em; }
.page-head p { margin: 0; color: var(--navnext-text-2); font-size: 13px; }
.settings-card { border-radius: 18px; margin-bottom: 18px; box-shadow: var(--navnext-shadow-sm); overflow: hidden; }
.settings-tabs :deep(.el-tabs__header) { margin-bottom: 0; padding: 0 18px; }
.settings-tabs :deep(.el-tabs__nav-wrap::after) { height: 1px; background: var(--navnext-border); }
.settings-tabs :deep(.el-tabs__nav) { gap: 4px; }
.settings-tabs :deep(.el-tabs__item) {
  height: 48px; font-size: 14px; color: var(--navnext-text-2); padding: 0 14px;
  border-radius: 10px 10px 0 0; transition: color .18s ease, background .18s ease;
}
.settings-tabs :deep(.el-tabs__item:hover) { color: var(--navnext-primary); background: color-mix(in srgb, var(--navnext-primary) 6%, transparent); }
.settings-tabs :deep(.el-tabs__item.is-active) { color: var(--navnext-primary); font-weight: 700; }
.settings-tabs :deep(.el-tabs__active-bar) { height: 3px; border-radius: 3px 3px 0 0; background: linear-gradient(90deg, var(--navnext-primary), var(--navnext-accent)); }
.tab-label { display: inline-flex; align-items: center; gap: 6px; }
.tab-label .el-icon { font-size: 15px; }
.tab-count {
  font-size: 11px; line-height: 1; padding: 3px 7px; border-radius: 999px;
  background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
  color: var(--navnext-text-2); font-weight: 600;
}
.tab-count.on,
.settings-tabs :deep(.el-tabs__item.is-active) .tab-count {
  background: var(--navnext-primary-soft); border-color: transparent; color: var(--navnext-primary);
}
.tab-body { padding: 20px 22px 22px; min-height: 240px; }
.section-head {
  display: flex; justify-content: space-between; align-items: flex-start; gap: 18px;
  padding-bottom: 16px; border-bottom: 1px solid var(--navnext-border); margin-bottom: 18px;
}
.section-title { display: flex; gap: 12px; align-items: flex-start; min-width: 0; }
.section-icon {
  width: 38px; height: 38px; border-radius: 11px; flex-shrink: 0;
  display: grid; place-items: center;
  background: linear-gradient(145deg, var(--navnext-primary-soft), color-mix(in srgb, var(--navnext-primary) 14%, var(--navnext-surface)));
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 14%, transparent);
  color: var(--navnext-primary); font-size: 18px;
}
.section-head h3 { margin: 0 0 4px; font-size: 16.5px; font-weight: 750; }
.section-head p { margin: 0; color: var(--navnext-text-2); font-size: 13px; line-height: 1.65; }
.section-head > .el-button { flex-shrink: 0; }

.empty-block {
  display: flex; flex-direction: column; align-items: center; gap: 10px;
  padding: 26px 12px 22px; color: var(--navnext-text-2); font-size: 13px;
}
.empty-block p { margin: 0; }
.empty-icon {
  width: 46px; height: 46px; border-radius: 14px; display: grid; place-items: center;
  background: var(--navnext-surface-2); border: 1px dashed var(--navnext-border);
  font-size: 22px; color: var(--navnext-primary);
}

.ai-list { display: flex; flex-direction: column; gap: 12px; }
.ai-card {
  display: flex; align-items: center; gap: 14px; padding: 15px 16px;
  border: 1px solid var(--navnext-border); border-radius: 14px;
  background: var(--navnext-surface-2);
  transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
}
.ai-card:hover { border-color: color-mix(in srgb, var(--navnext-primary) 55%, var(--navnext-border)); box-shadow: var(--navnext-shadow); transform: translateY(-1px); }
.ai-avatar {
  width: 44px; height: 44px; border-radius: 13px; flex-shrink: 0;
  display: grid; place-items: center; color: #fff; font-weight: 750; font-size: 16px;
  box-shadow: 0 6px 16px rgba(79, 110, 247, .24);
}
.ai-main { flex: 1; min-width: 0; }
.ai-name-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.ai-name { font-weight: 650; font-size: 14.5px; }
.usage-chip {
  font-size: 11px; line-height: 1; padding: 4px 8px; border-radius: 999px;
  background: var(--navnext-primary-soft); color: var(--navnext-primary); font-weight: 600;
}
.usage-chip.off { opacity: .6; }
.ai-url {
  margin-top: 4px; font-size: 12px; color: var(--navnext-text-2);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ai-meta {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  margin-top: 6px; font-size: 12px; color: var(--navnext-text-2);
}
.meta-item { display: inline-flex; align-items: center; gap: 4px; }
.meta-item .el-icon { font-size: 13px; }
.meta-item.muted { opacity: .75; }
.mono-chip {
  padding: 2px 7px; border-radius: 6px; background: var(--navnext-surface);
  border: 1px solid var(--navnext-border); color: var(--navnext-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
.ai-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; flex-wrap: wrap; justify-content: flex-end; }
.ai-actions :deep(.el-button + .el-button) { margin-left: 0; }

.feature-list { display: flex; flex-direction: column; gap: 14px; }
.feature-card {
  position: relative; overflow: hidden;
  border: 1px solid var(--navnext-border); border-radius: 14px; padding: 16px 18px 16px 22px;
  background: var(--navnext-surface-2);
  transition: border-color .18s ease, box-shadow .18s ease, background .18s ease;
}
.feature-card::before {
  content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 4px;
  background: transparent; transition: background .18s ease;
}
.feature-card.active {
  border-color: rgba(22, 163, 94, .5);
  background: color-mix(in srgb, var(--navnext-success) 7%, var(--navnext-surface-2));
  box-shadow: 0 4px 16px rgba(22, 163, 94, .12);
}
.feature-card.active::before { background: var(--navnext-success); }
.feature-head {
  display: flex; align-items: flex-start; gap: 12px;
  cursor: pointer; user-select: none;
}
.collapse-toggle {
  width: 24px; height: 24px; flex-shrink: 0; margin-top: 2px;
  display: grid; place-items: center; cursor: pointer; padding: 0;
  border: none; border-radius: 6px;
  background: transparent; color: var(--navnext-text-2);
  transition: color .18s ease, background .18s ease;
}
.collapse-toggle:hover { color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.collapse-toggle .el-icon { font-size: 16px; transition: transform .2s ease; }
.collapse-toggle .el-icon.expanded { transform: rotate(90deg); }
.feature-title { flex: 1; min-width: 0; }
.feature-name-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.feature-name { font-size: 15px; font-weight: 650; }
.status-pill {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 11px; font-weight: 600; padding: 3px 9px; border-radius: 999px;
  background: var(--navnext-border); color: var(--navnext-text-2);
}
.status-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.status-pill.on { background: rgba(34, 197, 94, .18); color: var(--navnext-success); }
.dirty-badge {
  display: inline-flex; align-items: center; gap: 3px;
  font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 999px;
  background: rgba(217, 119, 6, .14); color: var(--navnext-warning);
}
.dirty-badge .el-icon { font-size: 12px; }
.feature-desc { margin: 6px 0 0; color: var(--navnext-text-2); font-size: 13px; line-height: 1.65; }
.feature-head-actions {
  display: flex; align-items: center; gap: 10px;
  flex-shrink: 0; margin-top: 2px;
}
.collapse-hint { font-size: 12px; color: var(--navnext-text-2); white-space: nowrap; }
.feature-body {
  display: flex; flex-direction: column; gap: 14px;
  margin-top: 14px; padding-top: 14px; border-top: 1px dashed var(--navnext-border);
}
.field-label { font-size: 13px; font-weight: 600; margin-bottom: 6px; }
.field-label-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }
.field-label-row .field-label { margin-bottom: 0; }
.field-hint { display: flex; align-items: center; gap: 4px; width: 100%; margin-top: 6px; font-size: 12px; color: var(--navnext-text-2); line-height: 1.6; }
.field-hint.warn { color: var(--navnext-warning); }
.mode-options { display: flex; flex-direction: column; gap: 8px; }
.mode-option {
  display: flex; align-items: flex-start; gap: 10px; width: 100%; text-align: left;
  padding: 11px 12px; border-radius: 12px; cursor: pointer;
  border: 1px solid var(--navnext-border);
  background: var(--navnext-surface);
  color: inherit; font: inherit;
  transition: border-color .16s ease, background .16s ease, box-shadow .16s ease;
}
.mode-option:hover { border-color: color-mix(in srgb, var(--navnext-primary) 50%, var(--navnext-border)); }
.mode-option.active {
  border-color: color-mix(in srgb, var(--navnext-primary) 65%, var(--navnext-border));
  background: color-mix(in srgb, var(--navnext-primary) 7%, var(--navnext-surface));
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--navnext-primary) 35%, transparent);
}
.mode-radio {
  width: 16px; height: 16px; border-radius: 50%; flex-shrink: 0; margin-top: 2px;
  border: 2px solid var(--navnext-border-strong); background: var(--navnext-surface);
  position: relative; transition: border-color .16s ease;
}
.mode-option.active .mode-radio { border-color: var(--navnext-primary); }
.mode-option.active .mode-radio::after {
  content: ''; position: absolute; inset: 2px; border-radius: 50%;
  background: var(--navnext-primary);
}
.mode-text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.mode-title {
  display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap;
  font-size: 13.5px; font-weight: 650; color: var(--navnext-text);
}
.mode-default {
  font-size: 10.5px; font-weight: 600; padding: 2px 6px; border-radius: 999px;
  background: var(--navnext-primary-soft); color: var(--navnext-primary);
}
.mode-desc { font-size: 12px; line-height: 1.6; color: var(--navnext-text-2); }
.feature-foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.dirty-hint, .saved-hint { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; }
.dirty-hint { color: var(--navnext-warning); }
.saved-hint { color: var(--navnext-success); }

.ai-form { padding: 2px 2px 0; }

.display-list { display: flex; flex-direction: column; gap: 12px; }
.display-item {
  display: flex; align-items: center; justify-content: space-between; gap: 18px;
  padding: 15px 16px; border: 1px solid var(--navnext-border); border-radius: 14px;
  background: var(--navnext-surface-2);
  transition: border-color .18s ease, background .18s ease, box-shadow .18s ease;
}
.display-item:hover { box-shadow: var(--navnext-shadow-sm); }
.display-item.on {
  border-color: rgba(22, 163, 94, .45);
  background: color-mix(in srgb, var(--navnext-success) 5%, var(--navnext-surface-2));
}
.display-item.muted { opacity: .6; }
.display-info { min-width: 0; }
.display-name-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.display-name { font-size: 14px; font-weight: 650; }
.display-info p { margin: 5px 0 0; color: var(--navnext-text-2); font-size: 12.5px; line-height: 1.6; }
.display-tag {
  display: inline-flex; align-items: center; gap: 3px;
  font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 999px;
  background: var(--navnext-primary-soft); color: var(--navnext-primary);
}
.display-tag .el-icon { font-size: 12px; }
.display-item .el-switch { flex-shrink: 0; }
.display-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  margin-top: 16px; padding-top: 14px; border-top: 1px dashed var(--navnext-border);
}

.user-list { display: flex; flex-direction: column; gap: 12px; min-height: 60px; }
.user-card {
  display: flex; align-items: center; gap: 14px; padding: 15px 16px;
  border: 1px solid var(--navnext-border); border-radius: 14px;
  background: var(--navnext-surface-2);
  transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
}
.user-card:hover { border-color: color-mix(in srgb, var(--navnext-primary) 55%, var(--navnext-border)); box-shadow: var(--navnext-shadow); transform: translateY(-1px); }
.user-avatar {
  width: 44px; height: 44px; border-radius: 13px; flex-shrink: 0;
  display: grid; place-items: center; color: #fff; font-weight: 750; font-size: 16px;
  background: linear-gradient(135deg, #0ea5e9, var(--navnext-primary));
  box-shadow: 0 6px 16px rgba(79, 110, 247, .24);
}
.user-main { flex: 1; min-width: 0; }
.user-name-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.user-name { font-weight: 650; font-size: 14.5px; }
.user-meta {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  margin-top: 6px; font-size: 12px; color: var(--navnext-text-2);
}
.field-hint code {
  padding: 1px 5px; border-radius: 4px;
  background: var(--navnext-primary-soft); color: var(--navnext-primary);
}
.key-hint { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.warn-text { display: inline-flex; align-items: center; gap: 4px; color: var(--navnext-warning); }
.dialog-footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.dialog-footer-right { display: flex; align-items: center; gap: 8px; }
.dialog-footer-right :deep(.el-button + .el-button) { margin-left: 0; }
.self-hint {
  display: inline-flex; align-items: center; gap: 5px; font-size: 12px;
  color: var(--navnext-text-3); white-space: nowrap;
}
.self-hint .el-icon { font-size: 12px; }
.reset-tip {
  display: flex; align-items: flex-start; gap: 8px; margin-bottom: 16px;
  padding: 10px 12px; border-radius: 10px; font-size: 12.5px; line-height: 1.6;
  color: var(--navnext-warning);
  background: color-mix(in srgb, var(--navnext-warning) 10%, var(--navnext-surface));
  border: 1px solid color-mix(in srgb, var(--navnext-warning) 24%, transparent);
}
.reset-tip .el-icon { flex-shrink: 0; margin-top: 2px; font-size: 14px; }

@media (max-width: 720px) {
  .section-head { flex-direction: column; }
  .tab-body { padding: 16px 14px 18px; }
  .settings-tabs :deep(.el-tabs__header) { padding: 0 8px; }
  .ai-card { flex-wrap: wrap; }
  .user-card { flex-wrap: wrap; }
  .ai-actions { width: 100%; justify-content: flex-start; }
  .display-item { align-items: flex-start; }
  .feature-head { gap: 10px; }
  .collapse-hint { display: none; }
  .settings-tabs :deep(.el-tabs__item) { height: 42px; font-size: 13px; padding: 0 10px; }
}
</style>
