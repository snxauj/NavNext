<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Document, Folder, CollectionTag, Lock, Plus, Setting, Right, Clock,
} from '@element-plus/icons-vue'
import { api } from '@/services/api'
import { useAuthStore } from '@/stores/auth'
import { assetUrl } from '@/utils/assetUrl'
import type { AdminBookmark, Category, Tag } from '@/types/models'

const router = useRouter()
const auth = useAuthStore()
const bookmarks = ref<AdminBookmark[]>([])
const categories = ref<Category[]>([])
const tags = ref<Tag[]>([])
const loading = ref(true)

onMounted(async () => {
  const [b, c, t] = await Promise.all([api.adminBookmarks(), api.adminCategories(), api.adminTags()])
  bookmarks.value = b.code === 0 && b.data ? b.data : []
  categories.value = c.code === 0 && c.data ? c.data : []
  tags.value = t.code === 0 && t.data ? t.data : []
  loading.value = false
})

const stats = computed(() => [
  { label: '书签总数', value: bookmarks.value.length, icon: Document, color: '#4f6ef7', to: '/admin/bookmarks' },
  { label: '分类总数', value: categories.value.length, icon: Folder, color: '#10b981', to: '/admin/bookmarks' },
  { label: '标签总数', value: tags.value.length, icon: CollectionTag, color: '#f59e0b', to: '/admin/tags' },
  {
    label: '私有书签',
    value: bookmarks.value.filter((b) => b.is_private).length,
    icon: Lock, color: '#ef4444',
    to: { path: '/admin/bookmarks', query: { private: '1' } },
  },
])

const categoryMap = computed(() => new Map(categories.value.map((c) => [c.id, c.name])))
const recent = computed(() => [...bookmarks.value].sort((a, b) => b.id - a.id).slice(0, 7))

function iconSrc(b: AdminBookmark): string {
  if (b.icon_path) return assetUrl(b.icon_path)
  return b.icon_url || ''
}
function initial(b: AdminBookmark): string {
  return (b.title || '?').trim().slice(0, 1).toUpperCase()
}
function onIconError(e: Event) {
  const img = e.target as HTMLImageElement
  img.style.display = 'none'
}
function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return '—'
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

const today = computed(() => {
  const d = new Date()
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日 · ${weekdays[d.getDay()]}`
})
</script>

<template>
  <div class="dashboard" v-loading="loading">
    <section class="welcome-banner">
      <div class="welcome-copy">
        <p class="welcome-eyebrow">{{ today }}</p>
        <h2>欢迎回来{{ auth.user?.username ? `，${auth.user.username}` : '' }}</h2>
        <p class="welcome-sub">这里是你导航站的实时概览，可以快速进入常用管理模块。</p>
        <div class="welcome-actions">
          <el-button type="primary" @click="router.push('/admin/bookmarks')">
            <el-icon><Plus /></el-icon> 添加书签
          </el-button>
          <el-button class="ghost-btn" @click="router.push('/admin/bookmarks')">
            <el-icon><Folder /></el-icon> 树形管理
          </el-button>
          <el-button class="ghost-btn" @click="router.push('/admin/settings')">
            <el-icon><Setting /></el-icon> 系统设置
          </el-button>
        </div>
      </div>
      <div class="welcome-art" aria-hidden="true">
        <div class="art-ring ring-1"></div>
        <div class="art-ring ring-2"></div>
        <div class="art-card">
          <span class="art-num">{{ bookmarks.length }}</span>
          <span class="art-label">已收录书签</span>
        </div>
      </div>
    </section>

    <div class="stat-grid">
      <div
        v-for="s in stats"
        :key="s.label"
        class="stat-card stat-card-link"
        :style="{ '--stat-color': s.color }"
        role="button"
        tabindex="0"
        @click="router.push(s.to)"
        @keydown.enter="router.push(s.to)"
      >
        <div class="stat-icon"><el-icon><component :is="s.icon" /></el-icon></div>
        <div class="stat-info">
          <div class="stat-value">{{ s.value }}</div>
          <div class="stat-label">{{ s.label }}</div>
        </div>
        <span class="stat-arrow">→</span>
      </div>
    </div>

    <div class="recent-panel">
      <div class="recent-head">
        <div>
          <h3>最近添加的书签</h3>
          <p>最新入库的 7 条书签记录</p>
        </div>
        <el-button link type="primary" @click="router.push('/admin/bookmarks')">
          查看全部 <el-icon><Right /></el-icon>
        </el-button>
      </div>

      <div v-if="recent.length" class="recent-list">
        <button
          v-for="b in recent"
          :key="b.id"
          type="button"
          class="recent-row"
          @click="router.push('/admin/bookmarks')"
        >
          <span class="recent-icon">
            <img v-if="iconSrc(b)" :src="iconSrc(b)" alt="" referrerpolicy="no-referrer" @error="onIconError" />
            <span v-else class="recent-letter">{{ initial(b) }}</span>
          </span>
          <span class="recent-main">
            <span class="recent-title">{{ b.title }}</span>
            <span class="recent-url">{{ b.url }}</span>
          </span>
          <span class="recent-cat">{{ categoryMap.get(b.category_id) ?? '未分类' }}</span>
          <span class="recent-vis" :class="b.is_private ? 'private' : 'public'">
            <i></i>{{ b.is_private ? '私有' : '公开' }}
          </span>
          <span class="recent-time"><el-icon><Clock /></el-icon>{{ formatDate(b.created_at) }}</span>
        </button>
      </div>
      <div v-else class="recent-empty">
        <div class="recent-empty-icon"><el-icon><Document /></el-icon></div>
        <p>还没有书签，去添加第一个吧</p>
        <el-button type="primary" @click="router.push('/admin/bookmarks')"><el-icon><Plus /></el-icon> 新增书签</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dashboard { display: flex; flex-direction: column; gap: 20px; }

.welcome-banner {
  position: relative; overflow: hidden;
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
  padding: 26px 30px; border-radius: 22px; color: #fff;
  background:
    radial-gradient(420px 260px at 88% -10%, rgba(124, 92, 255, .72), transparent 65%),
    radial-gradient(360px 260px at 0% 110%, rgba(56, 189, 248, .26), transparent 60%),
    linear-gradient(135deg, #1b2347 0%, #2f3fa8 55%, #4b46c8 100%);
  box-shadow: 0 18px 44px rgba(43, 58, 150, .28);
}
.welcome-copy { position: relative; z-index: 1; min-width: 0; }
.welcome-eyebrow { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: .04em; color: rgba(220, 228, 255, .78); }
.welcome-copy h2 { margin: 0; font-size: 26px; font-weight: 800; letter-spacing: -0.02em; }
.welcome-sub { margin: 8px 0 0; font-size: 13px; color: rgba(226, 232, 255, .82); line-height: 1.6; }
.welcome-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 18px; }
.welcome-actions :deep(.el-button + .el-button) { margin-left: 0; }
.welcome-actions :deep(.el-button--primary) {
  background: #fff; color: #2f3fa8; border-color: transparent;
  box-shadow: 0 8px 20px rgba(9, 14, 40, .24);
}
.welcome-actions :deep(.el-button--primary:hover) { background: #eef1ff; color: #26348f; }
.welcome-actions .ghost-btn {
  background: rgba(255, 255, 255, .12); border-color: rgba(255, 255, 255, .26); color: #fff;
}
.welcome-actions .ghost-btn:hover {
  background: rgba(255, 255, 255, .2); border-color: rgba(255, 255, 255, .4); color: #fff;
}
.welcome-art { position: relative; width: 190px; height: 132px; flex-shrink: 0; }
.art-ring { position: absolute; border-radius: 50%; border: 1px solid rgba(255, 255, 255, .16); }
.ring-1 { inset: -30px -10px -30px auto; width: 170px; height: 170px; }
.ring-2 { right: -40px; top: -50px; width: 220px; height: 220px; }
.art-card {
  position: absolute; right: 16px; top: 18px; width: 132px; padding: 16px 18px;
  border-radius: 18px; background: rgba(255, 255, 255, .14);
  border: 1px solid rgba(255, 255, 255, .24);
  backdrop-filter: blur(10px);
  display: flex; flex-direction: column; gap: 2px;
  box-shadow: 0 16px 34px rgba(9, 14, 40, .2);
}
.art-num { font-size: 34px; font-weight: 800; line-height: 1.1; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
.art-label { font-size: 12px; color: rgba(228, 234, 255, .8); }

.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.stat-card {
  position: relative; overflow: hidden;
  display: flex; align-items: center; gap: 15px; padding: 20px;
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 18px; box-shadow: var(--navnext-shadow-sm);
}
.stat-card::before {
  content: ''; position: absolute; left: 0; top: 18px; bottom: 18px; width: 3px;
  border-radius: 0 3px 3px 0; background: var(--stat-color); opacity: .85;
}
.stat-card::after {
  content: ''; position: absolute; right: -28px; top: -34px; width: 112px; height: 112px;
  border-radius: 50%; background: var(--stat-color); opacity: .08; pointer-events: none;
}
.stat-card-link { cursor: pointer; transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }
.stat-card-link:hover {
  transform: translateY(-3px); border-color: color-mix(in srgb, var(--stat-color) 48%, var(--navnext-border));
  box-shadow: 0 14px 30px color-mix(in srgb, var(--stat-color) 18%, transparent);
}
.stat-card-link:focus-visible { outline: 2px solid var(--navnext-primary); outline-offset: 2px; }
.stat-icon {
  width: 46px; height: 46px; border-radius: 14px; flex-shrink: 0;
  display: grid; place-items: center; font-size: 21px;
  color: var(--stat-color);
  background: color-mix(in srgb, var(--stat-color) 12%, var(--navnext-surface));
  border: 1px solid color-mix(in srgb, var(--stat-color) 18%, transparent);
}
.stat-info { min-width: 0; }
.stat-value { font-size: 28px; font-weight: 800; line-height: 1.1; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }
.stat-label { font-size: 12.5px; color: var(--navnext-text-2); margin-top: 5px; font-weight: 500; }
.stat-arrow {
  margin-left: auto; align-self: center; color: var(--stat-color); font-size: 16px;
  opacity: 0; transform: translateX(-4px); transition: opacity .18s ease, transform .18s ease;
}
.stat-card-link:hover .stat-arrow { opacity: .9; transform: translateX(0); }

.recent-panel {
  background: var(--navnext-surface); border: 1px solid var(--navnext-border);
  border-radius: 18px; box-shadow: var(--navnext-shadow-sm); padding: 6px 8px 8px;
}
.recent-head {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 14px 12px 12px;
}
.recent-head h3 { margin: 0; font-size: 15.5px; font-weight: 750; letter-spacing: -0.01em; }
.recent-head p { margin: 3px 0 0; font-size: 12px; color: var(--navnext-text-2); }
.recent-head :deep(.el-button .el-icon) { margin-left: 2px; }
.recent-list { display: flex; flex-direction: column; }
.recent-row {
  display: flex; align-items: center; gap: 12px; width: 100%; padding: 10px 12px;
  border: 0; border-radius: 12px; background: none; color: inherit; font-family: inherit;
  text-align: left; cursor: pointer; transition: background .15s ease;
}
.recent-row:hover { background: var(--navnext-surface-2); }
.recent-icon {
  width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0; display: grid; place-items: center;
  overflow: hidden; background: var(--navnext-surface-2); border: 1px solid var(--navnext-border);
  color: var(--navnext-primary);
}
.recent-icon img { width: 100%; height: 100%; object-fit: contain; padding: 6px; background: #fff; }
.recent-letter { font-weight: 750; font-size: 14px; }
.recent-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.recent-title { font-size: 13.5px; font-weight: 650; color: var(--navnext-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.recent-url { font-size: 11.5px; color: var(--navnext-text-3); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.recent-cat {
  flex-shrink: 0; max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: 11.5px; font-weight: 550; color: var(--navnext-text-2);
  padding: 3px 9px; border-radius: 7px; background: var(--navnext-surface-2);
  border: 1px solid var(--navnext-border);
}
.recent-vis {
  flex-shrink: 0; display: inline-flex; align-items: center; gap: 5px;
  font-size: 11.5px; font-weight: 650; padding: 3px 9px; border-radius: 999px;
}
.recent-vis i { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.recent-vis.public { color: var(--navnext-success); background: color-mix(in srgb, var(--navnext-success) 12%, transparent); }
.recent-vis.private { color: var(--navnext-warning); background: color-mix(in srgb, var(--navnext-warning) 14%, transparent); }
.recent-time {
  flex-shrink: 0; display: inline-flex; align-items: center; gap: 5px;
  font-size: 11.5px; color: var(--navnext-text-3); font-variant-numeric: tabular-nums;
}
.recent-empty { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 48px 20px; color: var(--navnext-text-2); font-size: 13px; }
.recent-empty p { margin: 0; }
.recent-empty-icon {
  width: 52px; height: 52px; border-radius: 16px; display: grid; place-items: center; font-size: 24px;
  color: var(--navnext-primary); background: var(--navnext-primary-soft);
}

@media (max-width: 900px) {
  .welcome-art { display: none; }
}
@media (max-width: 700px) {
  .welcome-banner { padding: 22px 20px; border-radius: 18px; }
  .welcome-copy h2 { font-size: 22px; }
  .stat-grid { grid-template-columns: 1fr 1fr; gap: 10px; }
  .stat-card { padding: 15px; gap: 10px; border-radius: 15px; }
  .stat-icon { width: 38px; height: 38px; font-size: 18px; border-radius: 11px; }
  .stat-value { font-size: 23px; }
  .stat-arrow { display: none; }
  .recent-cat, .recent-time { display: none; }
  .recent-panel { border-radius: 16px; padding: 4px 4px 6px; }
  .recent-head { padding: 12px 10px 8px; }
  .recent-row { padding: 9px 10px; gap: 10px; }
}
</style>
