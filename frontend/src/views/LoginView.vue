<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import Card from 'primevue/card'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Message from 'primevue/message'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const username = ref('')
const password = ref('')

async function onSubmit() {
  const ok = await auth.login(username.value, password.value)
  if (ok) {
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.replace(redirect)
  }
}
</script>

<template>
  <div class="min-h-screen flex items-center justify-center p-4" style="background: var(--color-bg);">
    <Card class="w-full max-w-md">
      <template #title>
        <div class="text-xl font-semibold" style="color: var(--color-text);">ورود به Gantry</div>
      </template>
      <template #content>
        <form class="flex flex-col gap-4" @submit.prevent="onSubmit">
          <Message v-if="auth.error" severity="error" :closable="false">{{ auth.error }}</Message>

          <label class="flex flex-col gap-2">
            <span class="text-sm font-medium">نام کاربری</span>
            <InputText v-model="username" autocomplete="username" :disabled="auth.loading" required />
          </label>

          <label class="flex flex-col gap-2">
            <span class="text-sm font-medium">رمز عبور</span>
            <Password
              v-model="password"
              :feedback="false"
              toggle-mask
              :disabled="auth.loading"
              input-class="w-full"
              class="w-full"
              autocomplete="current-password"
              required
            />
          </label>

          <Button
            type="submit"
            label="ورود"
            :loading="auth.loading"
            :disabled="auth.loading || !username || !password"
          />
        </form>
      </template>
    </Card>
  </div>
</template>
