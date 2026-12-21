<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Odometer, Document, CollectionTag, Setting, Moon, SwitchButton, HomeFilled,
  ArrowDown, Key,
} from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'
import ChangePasswordDialog from '@/components/ChangePasswordDialog.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const theme = useThemeStore()

const isLogin = computed(() => route.name === 'admin-login')
const activeMenu = computed(() => route.path)
const initial = computed(() => (auth.user?.username || 'A').trim().charAt(0).toUpperCase())
const passwordOpen = ref(false)

onMounted(async () => {
  if (!auth.checked) await auth.check()
  if (!auth.isLoggedIn() && !isLogin.value) router.replace('/admin/login')
})

async function logout() {
  await auth.logout()
  router.push('/admin/login')
}
function onAccountCommand(command: string | number | object) {
  if (command === 'password') passwordOpen.value = true
  else if (command === 'logout') logout()
}
function goHome() {
  router.push('/')
}
function toggleTheme() {
  theme.setTheme(theme.activeSlug === 'dark' ? 'default' : 'dark')
}
</script>

<template>
  <div v-if="isLogin" class="login-layout"><router-view /></div>
  <div v-else class="admin-layout">
    <aside class="sidebar">
      <button type="button" class="side-brand" @click="goHome" title="返回前台首页（NavNext · 下一站导航）">
        <span class="brand-mark">N</span>
        <span class="side-brand-text">
          <span class="side-brand-name">NavNext</span>
          <span class="side-brand-sub">管理后台</span>
        </span>
      </button>
      <div class="side-label">管理导航</div>
      <el-menu :default-active="activeMenu" class="side-menu" router>
        <el-menu-item index="/admin/dashboard"><el-icon><Odometer /></el-icon><span>仪表盘</span></el-menu-item>
        <el-menu-item index="/admin/bookmarks"><el-icon><Document /></el-icon><span>书签管理</span></el-menu-item>
        <el-menu-item index="/admin/tags"><el-icon><CollectionTag /></el-icon><span>标签管理</span></el-menu-item>
        <el-menu-item index="/admin/settings"><el-icon><Setting /></el-icon><span>系统设置</span></el-menu-item>
      </el-menu>
      <div class="side-bottom">
        <button class="side-link" @click="goHome"><el-icon><HomeFilled /></el-icon> 返回前台</button>
        <button class="side-link" @click="toggleTheme"><el-icon><Moon /></el-icon> 切换主题</button>
      </div>
    </aside>

    <div class="main-area">
      <header class="admin-topbar">
        <div class="crumb">
          <span class="crumb-dot"></span>
          <span>{{ route.meta.title ?? '管理后台' }}</span>
        </div>
        <div class="topbar-right">
          <el-dropdown trigger="click" placement="bottom-end" popper-class="account-pop" @command="onAccountCommand">
            <button type="button" class="account-btn" aria-label="账号菜单">
              <span class="user-avatar">{{ initial }}</span>
              <span class="account-meta">
                <span class="account-name">{{ auth.user?.username }}</span>
                <span class="account-role">管理员</span>
              </span>
              <el-icon class="account-caret"><ArrowDown /></el-icon>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="password" :icon="Key">修改密码</el-dropdown-item>
                <el-dropdown-item command="logout" :icon="SwitchButton" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </header>
      <div class="admin-content"><router-view /></div>
    </div>

    <ChangePasswordDialog v-model="passwordOpen" :username="auth.user?.username" />
  </div>
</template>

<style scoped>
.login-layout { min-height: 100vh; }
.admin-layout { display: flex; min-height: 100vh; background: var(--navnext-bg); }
.sidebar {
  width: 236px; flex-shrink: 0;
  background:
    radial-gradient(260px 200px at 0% 0%, color-mix(in srgb, var(--navnext-primary) 12%, transparent), transparent 72%),
    var(--navnext-surface);
  border-right: 1px solid var(--navnext-border);
  display: flex; flex-direction: column;
  position: sticky; top: 0; height: 100vh;
  z-index: 20;
}
.side-brand {
  width: 100%; height: 68px; display: flex; align-items: center; gap: 11px; padding: 0 20px;
  border: 0; border-bottom: 1px solid var(--navnext-border);
  background: none; color: inherit; font-family: inherit; text-align: left; cursor: pointer;
  transition: background .18s ease;
}
.side-brand:hover { background: var(--navnext-primary-soft); }
.side-brand:hover .brand-mark { transform: scale(1.06) rotate(-3deg); }
.brand-mark {
  width: 36px; height: 36px; flex-shrink: 0; border-radius: 12px;
  background: linear-gradient(135deg, #4b63e8, #6b5ae8);
  color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 18px;
  box-shadow: 0 8px 18px rgba(75, 99, 232, .34);
  transition: transform .18s ease;
}
.side-brand-text { display: flex; flex-direction: column; line-height: 1.15; }
.side-brand-name { font-weight: 800; font-size: 16.5px; letter-spacing: -0.3px; }
.side-brand-sub { font-size: 11px; color: var(--navnext-text-2); margin-top: 2px; letter-spacing: .06em; }
.side-label {
  padding: 20px 22px 8px; font-size: 11px; font-weight: 700;
  letter-spacing: .14em; color: var(--navnext-text-3);
}
.side-menu { border-right: 0 !important; flex: 1; padding: 0 10px; background: transparent !important; }
.side-menu :deep(.el-menu-item) {
  height: 44px; line-height: 44px; margin: 4px 0; padding: 0 13px !important;
  border-radius: 12px; color: var(--navnext-text-2); font-size: 13.5px; font-weight: 550;
  transition: background .16s ease, color .16s ease, box-shadow .16s ease;
}
.side-menu :deep(.el-menu-item .el-icon) { font-size: 17px; margin-right: 10px; }
.side-menu :deep(.el-menu-item:hover) { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.side-menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(135deg, #4b63e8, #6b5ae8);
  color: #fff; font-weight: 650;
  box-shadow: 0 8px 20px rgba(75, 99, 232, .32);
}
.side-bottom { padding: 12px 10px 14px; border-top: 1px solid var(--navnext-border); display: flex; flex-direction: column; gap: 2px; }
.side-link {
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 10px 13px;
  border: 0; background: none; cursor: pointer; border-radius: 10px;
  color: var(--navnext-text-2); font-size: 13px; font-weight: 500; font-family: inherit;
  transition: background .16s ease, color .16s ease;
}
.side-link:hover { background: var(--navnext-primary-soft); color: var(--navnext-primary); }
.main-area { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.admin-topbar {
  height: 68px; display: flex; align-items: center; justify-content: space-between;
  padding: 0 28px; position: sticky; top: 0; z-index: 15;
  background: color-mix(in srgb, var(--navnext-surface) 86%, transparent);
  border-bottom: 1px solid var(--navnext-border);
  backdrop-filter: blur(16px) saturate(1.4);
}
.crumb { display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 750; letter-spacing: -0.01em; }
.crumb-dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--navnext-primary); flex-shrink: 0;
  box-shadow: 0 0 0 4px color-mix(in srgb, var(--navnext-primary) 16%, transparent);
}
.topbar-right { display: flex; align-items: center; gap: 10px; }
.account-btn {
  display: inline-flex; align-items: center; gap: 9px; padding: 5px 10px 5px 5px;
  border-radius: 999px; border: 1px solid var(--navnext-border);
  background: var(--navnext-surface-2); color: inherit; font-family: inherit;
  cursor: pointer; transition: border-color .16s ease, box-shadow .16s ease, background .16s ease;
}
.account-btn:hover, .account-btn:focus-visible {
  border-color: color-mix(in srgb, var(--navnext-primary) 50%, var(--navnext-border));
  background: var(--navnext-surface);
  box-shadow: 0 4px 14px color-mix(in srgb, var(--navnext-primary) 14%, transparent);
}
.user-avatar {
  width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0;
  background: linear-gradient(135deg, #4b63e8, #6b5ae8);
  color: #fff; font-size: 12.5px; font-weight: 750;
  box-shadow: 0 4px 10px rgba(75, 99, 232, .28);
}
.account-meta { display: flex; flex-direction: column; align-items: flex-start; line-height: 1.15; text-align: left; }
.account-name { font-size: 13px; font-weight: 650; color: var(--navnext-text); max-width: 130px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.account-role { font-size: 10.5px; color: var(--navnext-text-3); margin-top: 2px; }
.account-caret { font-size: 12px; color: var(--navnext-text-3); margin-left: 1px; }
.admin-content {
  padding: 28px; flex: 1; min-width: 0;
  background:
    radial-gradient(900px 420px at 100% -10%, color-mix(in srgb, var(--navnext-primary) 8%, transparent), transparent 62%),
    radial-gradient(700px 360px at 0% 100%, color-mix(in srgb, var(--navnext-accent) 5%, transparent), transparent 65%),
    var(--navnext-bg);
}
@media (max-width: 700px) {
  .sidebar { width: 64px; }
  .side-brand { padding: 0 14px; justify-content: center; }
  .side-brand-text, .side-label, .side-menu span, .side-link { display: none; }
  .side-menu { padding: 12px 8px; }
  .side-menu :deep(.el-menu-item) { padding: 0 !important; justify-content: center; }
  .side-menu :deep(.el-menu-item .el-icon) { margin-right: 0; }
  .side-bottom { align-items: center; padding: 10px 8px 12px; }
  .side-link { justify-content: center; padding: 10px; }
  .admin-topbar { padding: 0 16px; height: 60px; }
  .account-meta, .account-caret { display: none; }
  .account-btn { padding: 3px; border: 0; background: none; }
  .admin-content { padding: 16px 14px; }
}
</style>
