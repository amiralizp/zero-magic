import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { loginApiV1AuthLoginPost, meApiV1AuthMeGet } from '@/client/sdk.gen'
import type { MeResponse } from '@/client/types.gen'
import { setAuthToken } from '@/api/authToken'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(null)
  const user = ref<MeResponse | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  const isAuthenticated = computed(() => Boolean(token.value && user.value))

  function applyToken(value: string | null) {
    token.value = value
    setAuthToken(value)
  }

  async function login(username: string, password: string) {
    loading.value = true
    error.value = null
    try {
      const { data, error: err } = await loginApiV1AuthLoginPost({
        body: { username, password },
      })
      if (err || !data) {
        error.value = 'نام کاربری یا رمز عبور نادرست است.'
        return false
      }
      applyToken(data.access_token)
      const me = await meApiV1AuthMeGet()
      if (me.error || !me.data) {
        applyToken(null)
        user.value = null
        error.value = 'دریافت اطلاعات کاربر ناموفق بود.'
        return false
      }
      user.value = me.data
      return true
    } catch {
      error.value = 'خطا در ارتباط با سرور.'
      return false
    } finally {
      loading.value = false
    }
  }

  function logout() {
    applyToken(null)
    user.value = null
    error.value = null
  }

  return { token, user, loading, error, isAuthenticated, login, logout }
})
