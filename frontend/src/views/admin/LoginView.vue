<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock, ArrowLeft, Check } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'
import { useThemeStore } from '@/stores/theme'

const router = useRouter()
const auth = useAuthStore()
onMounted(() => useThemeStore().init())
const username = ref('admin')
const password = ref('')

async function onLogin() {
  if (!username.value || !password.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  const error = await auth.login(username.value, password.value)
  if (error) {
    ElMessage.error(error)
    return
  }
  ElMessage.success('登录成功')
  router.push('/admin/dashboard')
}
</script>

<template>
  <div class="login-page">
    <div class="login-shell">
      <section class="login-hero" aria-hidden="true">
        <div class="hero-grid"></div>
        <div class="hero-top">
          <span class="brand-mark">N</span>
          <span class="hero-brand">NavNext</span>
        </div>
        <div class="hero-copy">
          <p class="hero-eyebrow">Your Web, Your Way</p>
          <h1>下一站导航<br />收藏所需，直达所想</h1>
          <p class="hero-lead">把散落在浏览器里的常用网站，整理成清晰、顺手、只属于你的个人导航台。</p>
        </div>
        <ul class="hero-points">
          <li><el-icon><Check /></el-icon>多级分类与智能标签，查找更高效</li>
          <li><el-icon><Check /></el-icon>公有 / 私有说明，按登录权限分级可见</li>
          <li><el-icon><Check /></el-icon>AI 辅助识别书签信息，整理更省心</li>
        </ul>
        <div class="hero-foot">个人网址收藏与导航管理平台</div>
      </section>

      <section class="login-panel">
        <div class="login-brand">
          <span class="brand-mark mobile-mark">N</span>
          <h2>登录管理后台</h2>
          <p>使用管理员账号继续管理你的导航站</p>
        </div>
        <el-form size="large" class="login-form" @submit.prevent="onLogin">
          <div class="field-group">
            <label class="field-label" for="login-username">用户名</label>
            <el-input id="login-username" v-model="username" placeholder="请输入用户名" autocomplete="username">
              <template #prefix><el-icon><User /></el-icon></template>
            </el-input>
          </div>
          <div class="field-group">
            <label class="field-label" for="login-password">密码</label>
            <el-input
              id="login-password"
              v-model="password"
              type="password"
              placeholder="请输入密码"
              autocomplete="current-password"
              show-password
              @keyup.enter="onLogin"
            >
              <template #prefix><el-icon><Lock /></el-icon></template>
            </el-input>
          </div>
          <el-button type="primary" class="submit" :loading="auth.loading" @click="onLogin">
            登录后台
          </el-button>
        </el-form>
        <div class="login-divider"><span>或</span></div>
        <button class="back-link" @click="router.push('/')">
          <el-icon><ArrowLeft /></el-icon> 返回导航首页
        </button>
        <p class="login-note">还没有账号？登录后可在「系统设置 → 账号」中创建与管理账号。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  position: relative; min-height: 100vh; display: grid; place-items: center; padding: 28px 20px;
  background:
    radial-gradient(680px 420px at 12% 8%, color-mix(in srgb, var(--navnext-primary) 22%, transparent), transparent 65%),
    radial-gradient(620px 420px at 88% 92%, color-mix(in srgb, var(--navnext-accent) 18%, transparent), transparent 65%),
    var(--navnext-bg);
  overflow: hidden;
}
.login-page::before {
  content: ''; position: absolute; inset: 0; pointer-events: none;
  background-image: radial-gradient(color-mix(in srgb, var(--navnext-text-3) 26%, transparent) 1px, transparent 1px);
  background-size: 26px 26px;
  mask-image: radial-gradient(circle at center, transparent 25%, #000 100%);
  opacity: .5;
}
.login-shell {
  position: relative; z-index: 1;
  width: min(940px, 100%); min-height: 580px;
  display: grid; grid-template-columns: 1.04fr 0.96fr;
  background: var(--navnext-surface);
  border: 1px solid var(--navnext-border);
  border-radius: 28px; overflow: hidden;
  box-shadow: 0 34px 90px rgba(15, 20, 45, .18);
}

/* ---- hero panel ---- */
.login-hero {
  position: relative; display: flex; flex-direction: column; gap: 28px;
  padding: 40px 42px; color: #fff;
  background:
    radial-gradient(420px 300px at 85% -5%, rgba(124, 92, 255, .75), transparent 65%),
    radial-gradient(380px 300px at 0% 100%, rgba(56, 189, 248, .28), transparent 60%),
    linear-gradient(150deg, #1b2347 0%, #2e3ea8 52%, #4f46c8 100%);
}
.hero-grid {
  position: absolute; inset: 0; pointer-events: none;
  background-image:
    linear-gradient(rgba(255, 255, 255, .06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, .06) 1px, transparent 1px);
  background-size: 44px 44px;
  mask-image: linear-gradient(180deg, #000 0%, transparent 78%);
}
.hero-top { position: relative; display: flex; align-items: center; gap: 11px; }
.login-hero .brand-mark {
  width: 38px; height: 38px; border-radius: 12px;
  background: rgba(255, 255, 255, .16); border: 1px solid rgba(255, 255, 255, .28);
  box-shadow: none; backdrop-filter: blur(8px);
  display: grid; place-items: center; font-size: 19px; font-weight: 800; color: #fff;
}
.hero-brand { font-size: 18px; font-weight: 750; letter-spacing: -0.2px; }
.hero-copy { position: relative; margin-top: 8px; }
.hero-eyebrow {
  margin: 0 0 12px; font-size: 11px; font-weight: 700; letter-spacing: .22em;
  text-transform: uppercase; color: rgba(220, 228, 255, .78);
}
.hero-copy h1 {
  margin: 0; font-size: clamp(30px, 3.4vw, 42px); line-height: 1.24;
  font-weight: 800; letter-spacing: -0.02em; text-wrap: balance;
}
.hero-lead {
  margin: 16px 0 0; max-width: 360px; font-size: 14px; line-height: 1.8;
  color: rgba(226, 232, 255, .82);
}
.hero-points {
  position: relative; list-style: none; margin: 4px 0 0; padding: 0;
  display: flex; flex-direction: column; gap: 11px;
}
.hero-points li {
  display: flex; align-items: center; gap: 9px; font-size: 13px;
  color: rgba(235, 240, 255, .92);
}
.hero-points .el-icon {
  width: 20px; height: 20px; border-radius: 50%; flex-shrink: 0; font-size: 11px;
  background: rgba(255, 255, 255, .16); border: 1px solid rgba(255, 255, 255, .24);
  display: grid; place-items: center;
}
.hero-foot {
  position: relative; margin-top: auto; font-size: 12px;
  color: rgba(215, 224, 255, .62); letter-spacing: .04em;
}

/* ---- form panel ---- */
.login-panel {
  display: flex; flex-direction: column; justify-content: center;
  padding: 44px 46px; background: var(--navnext-surface);
}
.login-brand { margin-bottom: 26px; }
.login-brand .mobile-mark { display: none; }
.login-brand h2 { margin: 0 0 8px; font-size: 25px; font-weight: 800; letter-spacing: -0.02em; }
.login-brand p { margin: 0; color: var(--navnext-text-2); font-size: 13.5px; line-height: 1.6; }
.login-form { display: flex; flex-direction: column; gap: 18px; }
.field-group { display: flex; flex-direction: column; gap: 7px; }
.field-label { font-size: 12.5px; font-weight: 650; color: var(--navnext-text-2); }
.login-form :deep(.el-input__wrapper) { padding: 4px 14px; min-height: 46px; }
.login-form :deep(.el-input__prefix) { color: var(--navnext-text-3); font-size: 16px; margin-right: 2px; }
.submit { width: 100%; height: 46px; margin-top: 4px; font-weight: 700; font-size: 14.5px; border-radius: 12px; letter-spacing: .02em; }
.login-divider {
  display: flex; align-items: center; gap: 12px; margin: 22px 0 14px;
  color: var(--navnext-text-3); font-size: 11px;
}
.login-divider::before, .login-divider::after { content: ''; flex: 1; height: 1px; background: var(--navnext-border); }
.back-link {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  width: 100%; padding: 10px 12px; border: 1px solid var(--navnext-border);
  border-radius: 10px; background: var(--navnext-surface-2);
  cursor: pointer; color: var(--navnext-text-2); font-size: 13px; font-weight: 550;
  transition: border-color .16s ease, color .16s ease, background .16s ease;
}
.back-link:hover { color: var(--navnext-primary); border-color: var(--navnext-primary); background: var(--navnext-primary-soft); }
.login-note { margin: 16px 0 0; font-size: 11.5px; line-height: 1.65; color: var(--navnext-text-3); }

@media (max-width: 860px) {
  .login-shell { grid-template-columns: 1fr; min-height: 0; max-width: 460px; border-radius: 24px; }
  .login-hero { display: none; }
  .login-panel { padding: 34px 28px 30px; }
  .login-brand .mobile-mark {
    display: inline-grid; width: 46px; height: 46px; border-radius: 14px; margin-bottom: 16px;
    background: linear-gradient(135deg, var(--navnext-primary), var(--navnext-accent));
    color: #fff; font-size: 22px; box-shadow: 0 8px 20px color-mix(in srgb, var(--navnext-primary) 30%, transparent);
  }
  .login-brand h2 { font-size: 23px; }
}
@media (max-width: 420px) {
  .login-page { padding: 16px 12px; }
  .login-panel { padding: 28px 20px 24px; }
}
</style>
