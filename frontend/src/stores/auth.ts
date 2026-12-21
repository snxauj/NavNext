/** Authentication state store. */
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api } from '@/services/api'
import type { AdminUser } from '@/types/models'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<AdminUser | null>(null)
  const checked = ref(false)
  const loading = ref(false)

  async function check() {
    const res = await api.me()
    user.value = res.code === 0 ? res.data : null
    checked.value = true
    return user.value
  }

  async function login(username: string, password: string): Promise<string | null> {
    loading.value = true
    try {
      const res = await api.login(username, password)
      if (res.code !== 0) return res.message || '登录失败'
      user.value = res.data
      return null
    } finally {
      loading.value = false
    }
  }

  async function logout() {
    await api.logout()
    user.value = null
  }

  const isLoggedIn = () => user.value !== null

  return { user, checked, loading, check, login, logout, isLoggedIn }
})
