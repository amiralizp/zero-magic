<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Message from 'primevue/message'
import SelectButton from 'primevue/selectbutton'
import GantryLogo from '@/components/GantryLogo.vue'
import { useAuthStore } from '@/stores/auth'
import { useTheme } from '@/composables/useTheme'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const { theme, setTheme } = useTheme()

const themeOptions = [
  { label: 'روشن', value: 'light', icon: 'pi pi-sun' },
  { label: 'تاریک', value: 'dark', icon: 'pi pi-moon' },
  { label: 'حالت مطالعه', value: 'reading', icon: 'pi pi-book' },
]

const username = ref('')
const password = ref('')
const touched = ref(false)

const usernameError = computed(() => (touched.value && !username.value.trim() ? 'نام کاربری را وارد کنید.' : ''))
const passwordError = computed(() => (touched.value && !password.value ? 'رمز عبور را وارد کنید.' : ''))

async function onSubmit() {
  touched.value = true
  if (!username.value.trim() || !password.value) return
  const ok = await auth.login(username.value.trim(), password.value)
  if (ok) {
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.replace(redirect)
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center px-4 py-10 relative overflow-hidden" style="background: radial-gradient(ellipse at top, var(--color-accent-soft), var(--surface-canvas) 55%);">
    <div class="absolute inset-0 pointer-events-none" style="background: linear-gradient(180deg, color-mix(in srgb, var(--surface-card) 30%, transparent), transparent 40%);"></div>
    <div class="w-full max-w-md flex flex-col gap-6 relative">
      <div class="flex justify-center">
        <SelectButton
          :model-value="theme"
          :options="themeOptions"
          option-label="label"
          option-value="value"
          :allow-empty="false"
          aria-label="انتخاب پوسته"
          @update:model-value="(v) => setTheme(v)"
        >
          <template #option="slotProps">
            <span class="inline-flex items-center gap-2 text-sm">
              <i :class="slotProps.option.icon" aria-hidden="true"></i>
              <span>{{ slotProps.option.label }}</span>
            </span>
          </template>
        </SelectButton>
      </div>
      <div class="text-center flex flex-col gap-3">
        <div class="mx-auto">
          <GantryLogo :size="68" />
        </div>
        <div>
          <h1 class="m-0 text-2xl md:text-3xl font-semibold" style="color: var(--color-text); letter-spacing: -0.02em;">ورود به Gantry</h1>
          <p class="m-0 mt-2 text-sm leading-7" style="color: var(--color-text-muted);">فضای کاری آرام و شفاف برای مدیریت جریان کار تیم و نماینده‌ها.</p>
        </div>
      </div>

      <div class="rounded-2xl border p-6 md:p-7" style="background: var(--surface-card); border-color: var(--color-border); box-shadow: var(--shadow-card-hover);">
        <form class="flex flex-col gap-5" @submit.prevent="onSubmit" novalidate>
          <Message v-if="auth.error" :severity="auth.errorStatus === 429 ? 'warn' : 'error'" :closable="false">{{ auth.error }}</Message>

          <label class="flex flex-col gap-2">
            <span class="text-sm font-medium">نام کاربری</span>
            <InputText v-model="username" autocomplete="username" :disabled="auth.loading" :invalid="Boolean(usernameError)" placeholder="برای نمونه: ada" @input="auth.error = null" />
            <small v-if="usernameError" style="color: var(--color-danger);">{{ usernameError }}</small>
          </label>

          <label class="flex flex-col gap-2">
            <span class="text-sm font-medium">رمز عبور</span>
            <Password v-model="password" :feedback="false" toggle-mask :disabled="auth.loading" :invalid="Boolean(passwordError)" input-class="w-full" class="w-full" autocomplete="current-password" placeholder="رمز عبور خود را وارد کنید" @input="auth.error = null" />
            <small v-if="passwordError" style="color: var(--color-danger);">{{ passwordError }}</small>
          </label>

          <Button type="submit" label="ورود به فضای کاری" icon="pi pi-sign-in" :loading="auth.loading" :disabled="auth.loading" class="w-full" />
        </form>
      </div>

      <p class="m-0 text-center text-xs leading-6" style="color: var(--color-text-muted);">دسترسی بر اساس نقش تعیین می‌شود. همه عملیات حساس توسط سرور و قواعد برد کنترل می‌شود.</p>
    </div>
  </div>
</template>
