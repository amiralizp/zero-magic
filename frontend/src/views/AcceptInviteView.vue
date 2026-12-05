<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import GantryLogo from '@/components/GantryLogo.vue'
import { client } from '@/api/client'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const token = ref('')
const username = ref('')
const displayName = ref('')
const password = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref<string | null>(null)
const done = ref(false)

onMounted(() => {
  token.value = String(route.params.token || '')
  if (!token.value) {
    error.value = 'توکن دعوت نامعتبر است.'
  }
})

async function submit() {
  error.value = null
  if (!token.value) {
    error.value = 'توکن دعوت نامعتبر است.'
    return
  }
  if (!username.value.trim() || !displayName.value.trim() || !password.value || !confirmPassword.value) {
    error.value = 'همه فیلدها الزامی است.'
    return
  }
  if (password.value.length < 8) {
    error.value = 'رمز عبور باید حداقل ۸ کاراکتر باشد.'
    return
  }
  if (password.value !== confirmPassword.value) {
    error.value = 'تکرار رمز عبور هم‌خوانی ندارد.'
    return
  }
  loading.value = true
  try {
    const { data, error: err, response } = await client.post({
      url: '/api/v1/auth/accept-invite',
      body: {
        token: token.value,
        username: username.value.trim(),
        display_name: displayName.value.trim(),
        password: password.value,
      },
    })
    if (err || !data) {
      const code = (err as any)?.error?.code
      if (response?.status === 404 || code === 'invite_not_found') error.value = 'لینک دعوت نامعتبر است یا یافت نشد.'
      else if (code === 'invite_used') error.value = 'این لینک دعوت قبلاً استفاده شده است.'
      else if (code === 'invite_expired') error.value = 'این لینک دعوت منقضی شده است.'
      else if (code === 'username_taken') error.value = 'این نام کاربری قبلاً ثبت شده است.'
      else error.value = String((err as any)?.error?.message || 'فعال‌سازی حساب ناموفق بود.')
      return
    }
    done.value = true
    toast.add({ severity: 'success', summary: 'حساب با موفقیت فعال شد', life: 3000 })
    setTimeout(() => { void router.push('/login') }, 900)
  } catch {
    error.value = 'خطا در ارتباط با سرور.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center px-4 py-8" style="background: var(--surface-ground); color: var(--color-text);">
    <div class="w-full max-w-lg rounded-2xl border p-6 md:p-8" style="background: var(--surface-card); border-color: var(--color-border); box-shadow: var(--shadow-card);">
      <div class="flex flex-col items-center text-center gap-3 mb-6">
        <GantryLogo :size="48" />
        <div>
          <h1 class="text-2xl font-semibold m-0">فعال‌سازی حساب</h1>
          <p class="text-sm m-0 mt-2" style="color: var(--color-text-muted);">برای فعال‌سازی دعوت‌نامه، اطلاعات حساب خود را وارد کنید.</p>
        </div>
      </div>

      <Message v-if="done" severity="success" :closable="false">حساب شما فعال شد. در حال انتقال به صفحه ورود...</Message>

      <form v-else class="flex flex-col gap-4" @submit.prevent="submit">
        <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>

        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">نام کاربری</span>
          <InputText v-model="username" autocomplete="username" dir="ltr" :disabled="loading" required />
        </label>

        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">نام نمایشی</span>
          <InputText v-model="displayName" autocomplete="name" :disabled="loading" required />
        </label>

        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">رمز عبور</span>
          <InputText v-model="password" type="password" autocomplete="new-password" dir="ltr" :disabled="loading" required />
        </label>

        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">تکرار رمز عبور</span>
          <InputText v-model="confirmPassword" type="password" autocomplete="new-password" dir="ltr" :disabled="loading" required />
        </label>

        <div class="flex justify-end gap-2 pt-2">
          <Button type="button" label="بازگشت به ورود" severity="secondary" text :disabled="loading" @click="router.push('/login')" />
          <Button type="submit" label="فعال‌سازی حساب" icon="pi pi-check" :loading="loading" :disabled="loading" />
        </div>
      </form>
    </div>
  </div>
</template>
