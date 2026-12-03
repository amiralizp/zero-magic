<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import Textarea from 'primevue/textarea'
import InputText from 'primevue/inputtext'
import Tag from 'primevue/tag'
import { usePrdsStore } from '@/stores/prds'
import { useCardsStore } from '@/stores/cards'

const prds = usePrdsStore()
const cards = useCardsStore()
const toast = useToast()

const showCreate = ref(false)
const createForm = ref({ title: '', body: '' })
const createError = ref<string | null>(null)
const expanded = ref<Record<string, boolean>>({})

const emit = defineEmits<{ 'cards-changed': [] }>()

onMounted(() => {
  void prds.fetchPrds()
})

function toggleExpand(id: string) {
  expanded.value = { ...expanded.value, [id]: !expanded.value[id] }
}

async function submitCreate() {
  createError.value = null
  if (!createForm.value.title.trim() || !createForm.value.body.trim()) {
    createError.value = 'عنوان و متن PRD الزامی است.'
    return
  }
  const res = await prds.createPrd({ title: createForm.value.title.trim(), body: createForm.value.body.trim() })
  if (res.ok) {
    showCreate.value = false
    createForm.value = { title: '', body: '' }
    toast.add({ severity: 'success', summary: 'PRD ایجاد شد', life: 2500 })
  } else {
    const msg = (res.error as any)?.error?.message || (res.error as any)?.message || 'ایجاد PRD ناموفق بود.'
    createError.value = String(msg)
  }
}

async function runBreakdown(prdId: string) {
  const res = await prds.breakdown(prdId, {})
  if (res.ok && res.data) {
    toast.add({ severity: 'success', summary: 'تجزیه انجام شد', detail: `${res.data.cards.length} کارت ایجاد شد.`, life: 4000 })
    emit('cards-changed')
    void cards.fetchCards({ limit: 100 })
  } else {
    const msg = (res.error as any)?.error?.message || (res.error as any)?.message || 'تجزیه PRD ناموفق بود.'
    toast.add({ severity: 'error', summary: 'خطا', detail: String(msg), life: 5000 })
  }
}

function fmtTime(iso?: string) {
  if (!iso) return ''
  try { return new Date(iso).toLocaleString('fa-IR', { dateStyle: 'short', timeStyle: 'short' }) } catch { return iso }
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 class="text-lg font-semibold m-0">PRDها</h2>
        <p class="text-sm m-0 mt-1" style="color: var(--color-text-muted);">ایجاد سند محصول و تبدیل آن به کارت‌های قابل پیگیری</p>
      </div>
      <Button label="PRD جدید" icon="pi pi-plus" @click="showCreate = true" />
    </div>

    <Message v-if="prds.error" severity="error" :closable="false">{{ prds.error }}</Message>

    <div v-if="prds.loading" class="grid gap-3">
      <Skeleton height="8rem" border-radius="12px" />
      <Skeleton height="8rem" border-radius="12px" />
    </div>

    <div v-else-if="prds.items.length === 0" class="p-8 text-center rounded-xl border" style="background: var(--surface-card); border-color: var(--color-border);">
      <div class="text-base font-medium">هنوز PRD ثبت نشده است.</div>
      <p class="mt-2 text-sm mb-0" style="color: var(--color-text-muted);">با «PRD جدید» یک سند ایجاد کنید و سپس آن را تجزیه کنید.</p>
    </div>

    <div v-else class="grid gap-4">
      <div v-for="prd in prds.items" :key="prd.id" class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0">
            <div class="flex items-center gap-2 mb-2">
              <Tag :value="`#${prd.id}`" severity="secondary" />
              <span class="text-xs" style="color: var(--color-text-muted);">{{ fmtTime(prd.created_at) }}</span>
            </div>
            <h3 class="text-base font-semibold m-0 mb-2">{{ prd.title }}</h3>
            <div class="text-xs" style="color: var(--color-text-muted);">ایجادکننده: {{ prd.created_by.display_name }}</div>
          </div>
          <div class="flex flex-wrap gap-2">
            <Button label="نمایش متن" severity="secondary" text size="small" @click="toggleExpand(prd.id)" />
            <Button label="تجزیه به کارت" icon="pi pi-sitemap" size="small" :loading="prds.breaking[prd.id]" :disabled="prds.breaking[prd.id]" @click="runBreakdown(prd.id)" />
          </div>
        </div>
        <div v-if="expanded[prd.id]" class="mt-3 pt-3 border-t whitespace-pre-wrap leading-7 text-sm" style="border-color: var(--color-border);">{{ prd.body }}</div>
      </div>
    </div>

    <div v-if="prds.breakdownResult" class="rounded-xl border p-4" style="background: var(--surface-card); border-color: var(--color-border);">
      <div class="font-medium mb-2">آخرین نتیجه تجزیه</div>
      <div class="text-sm" style="color: var(--color-text-muted);">
        {{ prds.breakdownResult.cards.length }} کارت ایجاد شد (مدل: {{ prds.breakdownResult.model_used }}، {{ prds.breakdownResult.fallback_used ? 'با بازگشت به مدل جایگزین' : 'بدون بازگشت' }}).
      </div>
      <div v-if="prds.breakdownResult.warnings?.length" class="mt-2 text-sm" style="color: var(--color-warning);">
        <div class="font-medium">هشدارها:</div>
        <ul class="m-0 ps-5 mt-1">
          <li v-for="(w, i) in prds.breakdownResult.warnings" :key="i">{{ w }}</li>
        </ul>
      </div>
    </div>

    <Dialog v-model:visible="showCreate" modal header="PRD جدید" :style="{ width: 'min(760px, 96vw)' }">
      <form class="flex flex-col gap-4" @submit.prevent="submitCreate">
        <Message v-if="createError" severity="error" :closable="false">{{ createError }}</Message>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">عنوان</span>
          <InputText v-model="createForm.title" :disabled="prds.creating" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">متن PRD</span>
          <Textarea v-model="createForm.body" rows="10" auto-resize :disabled="prds.creating" required />
        </label>
        <div class="flex justify-end gap-2">
          <Button type="button" label="انصراف" severity="secondary" text :disabled="prds.creating" @click="showCreate = false" />
          <Button type="submit" label="ایجاد PRD" icon="pi pi-check" :loading="prds.creating" :disabled="prds.creating" />
        </div>
      </form>
    </Dialog>
  </div>
</template>
