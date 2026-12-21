<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Check, Key, Lock } from '@element-plus/icons-vue'
import { api } from '@/services/api'

const props = defineProps<{ modelValue: boolean; username?: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', value: boolean): void }>()

const open = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const form = reactive({ next: '', confirm: '' })
const saving = ref(false)

watch(
  () => props.modelValue,
  (value) => {
    if (value) Object.assign(form, { next: '', confirm: '' })
  },
)

const lengthOk = computed(() => form.next.length >= 8)
const mismatch = computed(() => form.confirm.length > 0 && form.confirm !== form.next)

async function submit() {
  if (!lengthOk.value) {
    ElMessage.warning('新密码长度至少 8 位')
    return
  }
  if (form.next !== form.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  saving.value = true
  try {
    const res = await api.changeOwnPassword(form.next)
    if (res.code !== 0) {
      ElMessage.error(res.message || '修改密码失败')
      return
    }
    ElMessage.success('密码已修改，下次登录请使用新密码')
    open.value = false
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="open"
    title="修改密码"
    width="min(440px, 94vw)"
    align-center
    append-to-body
    destroy-on-close
  >
    <div class="cp-head">
      <div class="cp-avatar"><el-icon><Key /></el-icon></div>
      <div>
        <div class="cp-title">{{ username ? `账号：${username}` : '当前登录账号' }}</div>
        <div class="cp-sub">已登录状态下可直接设置新密码，修改后下次登录请使用新密码。</div>
      </div>
    </div>
    <el-form label-position="top" class="cp-form" @submit.prevent>
      <el-form-item label="新密码" required>
        <el-input
          v-model="form.next"
          type="password"
          show-password
          autocomplete="new-password"
          placeholder="至少 8 位字符"
          :prefix-icon="Lock"
        />
        <div class="cp-hint" :class="{ ok: lengthOk }">
          <span class="cp-dot"></span>
          {{ lengthOk ? '密码长度符合要求' : '密码长度至少 8 位' }}
        </div>
      </el-form-item>
      <el-form-item label="确认新密码" required>
        <el-input
          v-model="form.confirm"
          type="password"
          show-password
          autocomplete="new-password"
          placeholder="再次输入新密码"
          :prefix-icon="Lock"
          @keyup.enter="submit"
        />
        <div v-if="mismatch" class="cp-hint error"><span class="cp-dot"></span>两次输入的密码不一致</div>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="open = false">取消</el-button>
      <el-button type="primary" :icon="Check" :loading="saving" @click="submit">确认修改</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.cp-head {
  display: flex; align-items: center; gap: 12px; margin-bottom: 18px;
  padding: 12px 14px; border-radius: 12px;
  background: var(--navnext-primary-soft);
  border: 1px solid color-mix(in srgb, var(--navnext-primary) 18%, transparent);
}
.cp-avatar {
  width: 38px; height: 38px; border-radius: 11px; flex-shrink: 0;
  display: grid; place-items: center; font-size: 18px;
  color: #fff; background: linear-gradient(135deg, #4b63e8, #6b5ae8);
  box-shadow: 0 6px 14px rgba(75, 99, 232, .28);
}
.cp-title { font-size: 13.5px; font-weight: 700; }
.cp-sub { margin-top: 2px; font-size: 12px; color: var(--navnext-text-2); line-height: 1.5; }
.cp-hint {
  display: flex; align-items: center; gap: 6px; margin-top: 6px;
  font-size: 12px; color: var(--navnext-text-2); line-height: 1.4;
}
.cp-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; opacity: .7; }
.cp-hint.ok { color: var(--navnext-success); }
.cp-hint.error { color: var(--navnext-danger); }
</style>
