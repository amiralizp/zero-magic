<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useToast } from 'primevue/usetoast'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import Tag from 'primevue/tag'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import Checkbox from 'primevue/checkbox'
import { useMetaStore } from '@/stores/meta'
import { useActorsStore } from '@/stores/actors'
import { useAuthStore } from '@/stores/auth'
import { client } from '@/api/client'

const meta = useMetaStore()
const actors = useActorsStore()
const auth = useAuthStore()
const toast = useToast()

const isAdmin = computed(() => Boolean(auth.user?.is_admin))
const showInviteDialog = ref(false)
const inviteForm = ref({ role: 'human' as 'human' | 'agent', isAdmin: false, expiresInHours: 48 })
const inviteSaving = ref(false)
const inviteError = ref<string | null>(null)
const inviteResult = ref<{ token: string; expires_at: string; role: string; is_admin: boolean } | null>(null)

const roleOptions = [
  { label: 'کاربر انسانی', value: 'human' },
  { label: 'عامل هوشمند', value: 'agent' },
]

function openInviteDialog() {
  inviteForm.value = { role: 'human', isAdmin: false, expiresInHours: 48 }
  inviteError.value = null
  inviteResult.value = null
  showInviteDialog.value = true
}
void [isAdmin, openInviteDialog];

async function createInvite() {
  inviteError.value = null
  inviteResult.value = null
  inviteSaving.value = true
  try {
    const body = {
      role: inviteForm.value.role,
      is_admin: inviteForm.value.role === 'human' ? inviteForm.value.isAdmin : false,
      expires_in_hours: inviteForm.value.expiresInHours,
    }
    const { data, error, response } = await client.post({
      url: '/api/v1/auth/invites',
      body,
    })
    if (error || !data) {
      const msg = (error as any)?.error?.message || 'ایجاد لینک دعوت ناموفق بود.'
      if (response?.status === 403) inviteError.value = 'فقط مدیر سیستم می‌تواند لینک دعوت ایجاد کند.'
      else inviteError.value = String(msg)
      return
    }
    inviteResult.value = data as any
    toast.add({ severity: 'success', summary: 'لینک دعوت ایجاد شد', life: 2500 })
  } catch {
    inviteError.value = 'خطا در ارتباط با سرور.'
  } finally {
    inviteSaving.value = false
  }
}

function inviteLink(token: string) {
  return `${window.location.origin}/invite/${token}`
}

async function copyInviteLink() {
  if (!inviteResult.value?.token) return
  try {
    await navigator.clipboard.writeText(inviteLink(inviteResult.value.token))
    toast.add({ severity: 'success', summary: 'لینک کپی شد', life: 2000 })
  } catch {
    toast.add({ severity: 'warn', summary: 'کپی خودکار انجام نشد', detail: 'لینک را به‌صورت دستی کپی کنید.', life: 3500 })
  }
}

onMounted(() => {
  void meta.fetchMeta()
  void actors.fetchActors()
})

const stages = computed(() => {
  const m = meta.data as any
  const t = m?.transitions
  if (t && typeof t === 'object') return Object.keys(t)
  return ['spec', 'ready', 'building', 'checks', 'validation', 'done']
})

const transitions = computed<Record<string, string[]>>(() => {
  const m = meta.data as any
  return (m?.transitions && typeof m.transitions === 'object') ? m.transitions : {}
})

const humanOnly = computed<Array<[string, string]>>(() => {
  const m = meta.data as any
  const raw = m?.human_only_transitions
  if (!Array.isArray(raw)) return []
  return raw.filter((x: unknown) => Array.isArray(x) && x.length === 2) as Array<[string, string]>
})

const limits = computed(() => {
  const m = meta.data as any
  return m?.limits && typeof m.limits === 'object' ? m.limits : null
})

const models = computed(() => {
  const m = meta.data as any
  return m?.models && typeof m.models === 'object' ? m.models : null
})

const stageLabel: Record<string, string> = {
  spec: 'مشخصات',
  ready: 'آماده',
  building: 'در حال ساخت',
  checks: 'بررسی',
  validation: 'اعتبارسنجی',
  done: 'انجام‌شده',
}

function roleLabel(actor: { role?: string; is_admin?: boolean }) {
  if (actor?.is_admin) return 'مدیر سیستم'
  if (actor?.role === 'agent') return 'عامل هوشمند'
  if (actor?.role === 'human') return 'کاربر انسانی'
  return 'نامشخص'
}

function roleSeverity(actor: { role?: string; is_admin?: boolean }) {
  if (actor?.is_admin) return 'warn'
  if (actor?.role === 'agent') return 'info'
  if (actor?.role === 'human') return 'success'
  return 'secondary'
}

const humanOnlyText = computed(() =>
  humanOnly.value.map(([from, to]) => `${stageLabel[from] || from} ← ${stageLabel[to] || to}`).join('، ')
)

const nameOrigin: Record<string, string> = {
  'human:ada': 'به افتخار آدا لاولیس، نخستین برنامه‌نویس تاریخ؛ نماد رهبری فنی و طراحی سیستم.',
  'human:grace': 'به افتخار گریس هاپر، پیشگام ساخت کامپایلر و مفهوم دیباگ؛ نماد دقت در بررسی و اعتبارسنجی.',
  'human:linus': 'به افتخار لینوس توروالدز، خالق لینوکس و گیت؛ نماد مهندسی عمل‌گرا و همکاری باز.',
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div>
      <h2 class="text-lg font-semibold m-0">قواعد و اطلاعات سیستم</h2>
      <p class="text-sm m-0 mt-1" style="color: var(--color-text-muted);">نقش‌ها، انتقال‌های مجاز، محدودیت‌ها و پیکربندی</p>
    </div>

    <Message v-if="meta.error" severity="error" :closable="false">{{ meta.error }}</Message>
    <div v-if="meta.loading" class="grid gap-3">
      <Skeleton height="10rem" border-radius="12px" />
      <Skeleton height="8rem" border-radius="12px" />
    </div>

    <div class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
      <h3 class="text-base font-semibold m-0 mb-3">نقش‌ها و دسترسی‌های کاربران</h3>
      <p class="text-sm m-0 mb-4" style="color: var(--color-text-muted);">
        نقش‌ها بر اساس RBAC واقعی بک‌اند هستند. «مدیر سیستم» یک کاربر انسانی با پرچم مدیریتی (<span dir="ltr">is_admin</span>) است.
      </p>
      <div class="grid gap-3 md:grid-cols-3">
        <div class="rounded-lg border p-4" style="border-color: var(--color-border); background: var(--surface-muted);">
          <div class="flex items-center gap-2 mb-2">
            <Tag value="مدیر سیستم" severity="warn" />
            <span class="text-sm font-medium">Admin</span>
          </div>
          <ul class="m-0 ps-5 text-sm leading-7" style="color: var(--color-text);">
            <li>دارای همه دسترسی‌های کاربر انسانی، به‌علاوه مسئولیت‌های مدیریتی و تصمیم‌گیری سیستمی.</li>
            <li>می‌تواند Spec/PRD ایجاد کند، تجزیه PRD را اجرا کند و انتقال‌های انسانی را انجام دهد.</li>
            <li>در تایید نهایی و سیاست‌های مدیریتی مرجع تصمیم‌گیرنده است (نمونه: <span dir="ltr">ada</span>).</li>
          </ul>
        </div>
        <div class="rounded-lg border p-4" style="border-color: var(--color-border); background: var(--surface-muted);">
          <div class="flex items-center gap-2 mb-2">
            <Tag value="کاربر انسانی" severity="success" />
            <span class="text-sm font-medium">Human</span>
          </div>
          <ul class="m-0 ps-5 text-sm leading-7" style="color: var(--color-text);">
            <li>می‌تواند کارت/Spec و PRD ایجاد کند و درخواست تجزیه PRD را ثبت کند.</li>
            <li>می‌تواند انتقال‌های فقط-انسانی را انجام دهد؛ از جمله تایید مشخصات، ارسال به اعتبارسنجی، بازگرداندن، و تایید نهایی به «انجام‌شده».</li>
            <li>سازنده همان کارت نمی‌تواند همان کارت را اعتبارسنجی کند (قانون جلوگیری از تایید کار خود) (نمونه: <span dir="ltr">grace</span>).</li>
          </ul>
        </div>
        <div class="rounded-lg border p-4" style="border-color: var(--color-border); background: var(--surface-muted);">
          <div class="flex items-center gap-2 mb-2">
            <Tag value="عامل هوشمند" severity="info" />
            <span class="text-sm font-medium">Agent</span>
          </div>
          <ul class="m-0 ps-5 text-sm leading-7" style="color: var(--color-text);">
            <li>می‌تواند روی کارت‌های مجاز کار کند، کارت را ادعا کند و انتقال‌های غیرانسانی مجاز (مانند ارسال برای بررسی) را انجام دهد.</li>
            <li>نمی‌تواند انتقال‌های فقط-انسانی را انجام دهد؛ از جمله انتقال نهایی به «انجام‌شده» یا تایید اعتبارسنجی.</li>
            <li>اگر کارت مسئول دارد، عامل فقط روی کارت متعلق به خودش می‌تواند انتقال انجام دهد.</li>
          </ul>
        </div>
      </div>
    </div>

    <template v-if="meta.data">
      <div class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
        <h3 class="text-base font-semibold m-0 mb-3">انتقال‌های مجاز مراحل</h3>
        <div class="overflow-auto">
          <table class="w-full text-sm" style="border-collapse: collapse;">
            <thead>
              <tr>
                <th class="text-start p-2 border-b" style="border-color: var(--color-border);">از مرحله</th>
                <th class="text-start p-2 border-b" style="border-color: var(--color-border);">به مرحله‌های مجاز</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in stages" :key="s">
                <td class="p-2 border-b" style="border-color: var(--color-border);"><Tag :value="stageLabel[s] || s" severity="secondary" /></td>
                <td class="p-2 border-b" style="border-color: var(--color-border);">
                  <div class="flex flex-wrap gap-2">
                    <Tag v-for="t in (transitions[s] || [])" :key="t" :value="stageLabel[t] || t" />
                    <span v-if="!(transitions[s] || []).length" style="color: var(--color-text-muted);">—</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="humanOnly.length" class="mt-3 text-sm" style="color: var(--color-text-muted);">
          <span class="font-medium" style="color: var(--color-text);">انتقال‌های فقط انسانی:</span>
          <span> {{ humanOnlyText }}</span>
        </div>
      </div>

      <div class="grid gap-4 md:grid-cols-2">
        <div class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
          <h3 class="text-base font-semibold m-0 mb-3">محدودیت‌ها</h3>
          <pre v-if="limits" class="text-xs m-0 p-3 rounded-lg overflow-auto" style="background: var(--surface-muted); direction: ltr; text-align: left;">{{ JSON.stringify(limits, null, 2) }}</pre>
          <div v-else class="text-sm" style="color: var(--color-text-muted);">اطلاعاتی موجود نیست.</div>
        </div>
        <div class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
          <h3 class="text-base font-semibold m-0 mb-3">مدل‌ها / پیکربندی</h3>
          <pre v-if="models" class="text-xs m-0 p-3 rounded-lg overflow-auto" style="background: var(--surface-muted); direction: ltr; text-align: left;">{{ JSON.stringify(models, null, 2) }}</pre>
          <div v-else class="text-sm" style="color: var(--color-text-muted);">اطلاعاتی موجود نیست.</div>
        </div>
      </div>
    </template>

    <div class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
      <h3 class="text-base font-semibold m-0 mb-3">لیست کاربران / کنشگران شناخته‌شده</h3>
      <Message v-if="actors.error" severity="error" :closable="false">{{ actors.error }}</Message>
      <div v-if="actors.loading" class="flex flex-col gap-2"><Skeleton height="2.5rem" /><Skeleton height="2.5rem" /></div>
      <div v-else-if="!actors.items.length" class="text-sm" style="color: var(--color-text-muted);">کاربری یافت نشد.</div>
      <div v-else class="overflow-auto">
        <table class="w-full text-sm" style="border-collapse: collapse;">
          <thead>
            <tr>
              <th class="text-start p-2 border-b" style="border-color: var(--color-border);">نام</th>
              <th class="text-start p-2 border-b" style="border-color: var(--color-border);">شناسه</th>
              <th class="text-start p-2 border-b" style="border-color: var(--color-border);">نقش</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="a in actors.items" :key="a.id" :style="a.id === auth.user?.actor_id ? 'background: var(--surface-muted);' : ''">
              <td class="p-2 border-b" style="border-color: var(--color-border);">
                <div class="flex flex-col gap-1">
                  <div class="flex items-center gap-2 flex-wrap">
                    <span class="font-medium">{{ a.display_name }}</span>
                    <Tag v-if="a.id === auth.user?.actor_id" value="شما" severity="contrast" />
                  </div>
                  <div v-if="nameOrigin[a.id]" class="text-xs leading-5" style="color: var(--color-text-muted);">
                    {{ nameOrigin[a.id] }}
                  </div>
                </div>
              </td>
              <td class="p-2 border-b" style="border-color: var(--color-border);"><span dir="ltr">{{ a.id }}</span></td>
              <td class="p-2 border-b" style="border-color: var(--color-border);">
                <Tag :value="roleLabel(a)" :severity="roleSeverity(a)" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Dialog v-model:visible="showInviteDialog" modal header="دعوت کاربر جدید" :style="{ width: 'min(640px, 96vw)' }">
      <div class="flex flex-col gap-4">
        <Message v-if="inviteError" severity="error" :closable="false">{{ inviteError }}</Message>

        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">نقش کاربر</span>
          <Select v-model="inviteForm.role" :options="roleOptions" option-label="label" option-value="value" class="w-full" :disabled="inviteSaving" />
        </label>

        <label v-if="inviteForm.role === 'human'" class="flex items-center gap-2">
          <Checkbox v-model="inviteForm.isAdmin" :binary="true" input-id="invite-admin" :disabled="inviteSaving" />
          <span for="invite-admin" class="text-sm">دسترسی مدیر سیستم</span>
        </label>

        <div class="text-xs" style="color: var(--color-text-muted);">لینک دعوت به‌صورت یک‌بارمصرف است و پس از انقضا یا استفاده معتبر نخواهد بود.</div>

        <div v-if="inviteResult" class="rounded-lg border p-3 flex flex-col gap-2" style="border-color: var(--color-border); background: var(--surface-muted);">
          <div class="text-sm font-medium">لینک دعوت (یک‌بار نمایش)</div>
          <div class="flex flex-col sm:flex-row gap-2">
            <InputText :model-value="inviteLink(inviteResult.token)" readonly class="w-full" dir="ltr" />
            <Button label="کپی لینک" icon="pi pi-copy" severity="secondary" @click="copyInviteLink" />
          </div>
          <div class="text-xs" style="color: var(--color-text-muted);">
            نقش: {{ inviteResult.role === 'agent' ? 'عامل هوشمند' : (inviteResult.is_admin ? 'مدیر سیستم' : 'کاربر انسانی') }}
          </div>
        </div>

        <div class="flex justify-end gap-2">
          <Button type="button" label="بستن" severity="secondary" text :disabled="inviteSaving" @click="showInviteDialog = false" />
          <Button type="button" label="ایجاد لینک دعوت" icon="pi pi-link" :loading="inviteSaving" :disabled="inviteSaving" @click="createInvite" />ite" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
