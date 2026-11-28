<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import { useAuthStore } from '@/stores/auth'
import { useCardsStore } from '@/stores/cards'
import { useCommentsStore } from '@/stores/comments'
import type { CardRead, Stage } from '@/client/types.gen'

const STAGES: { value: Stage; label: string }[] = [
  { value: 'spec', label: 'مشخصات' },
  { value: 'ready', label: 'آماده' },
  { value: 'building', label: 'در حال ساخت' },
  { value: 'checks', label: 'بررسی' },
  { value: 'validation', label: 'اعتبارسنجی' },
  { value: 'done', label: 'انجام‌شده' },
]

const STAGE_LABEL = Object.fromEntries(STAGES.map((s) => [s.value, s.label])) as Record<Stage, string>

const auth = useAuthStore()
const cards = useCardsStore()
const comments = useCommentsStore()
const route = useRoute()
const router = useRouter()
const toast = useToast()

const mineOnly = computed(() => route.query.mine === '1')
const selectedCardId = computed(() => (typeof route.params.id === 'string' ? route.params.id : null))
const drawerVisible = computed(() => Boolean(selectedCardId.value))
const newComment = ref('')
const moveTargets = ref<Record<string, Stage | null>>({})

const columns = computed(() =>
  STAGES.map((stage) => ({
    ...stage,
    items: cards.items.filter((c) => c.stage === stage.value),
  })),
)

async function loadBoard() {
  const assignee = mineOnly.value ? auth.user?.actor_id : undefined
  await cards.fetchCards({ assignee, limit: 100 })
}

function toggleMine() {
  const query: Record<string, string> = {}
  if (!mineOnly.value) query.mine = '1'
  router.replace({ path: route.path.startsWith('/cards/') ? route.path : '/', query })
}

function openCard(cardId: string) {
  const query = mineOnly.value ? { mine: '1' } : {}
  router.push({ name: 'card', params: { id: cardId }, query })
}

function closeDrawer() {
  const query = mineOnly.value ? { mine: '1' } : {}
  router.push({ name: 'board', query })
}

async function onMove(card: CardRead) {
  const target = moveTargets.value[card.id]
  if (!target || target === card.stage) return
  const result = await cards.transitionCard(card.id, target)
  if (result.ok) {
    toast.add({ severity: 'success', summary: 'انتقال انجام شد', detail: STAGE_LABEL[target], life: 2500 })
    moveTargets.value[card.id] = null
  } else if (result.status === 409) {
    const detail =
      typeof result.error === 'object' && result.error && 'message' in result.error
        ? String((result.error as { message?: string }).message ?? 'انتقال مجاز نیست.')
        : 'انتقال مجاز نیست.'
    toast.add({ severity: 'warn', summary: 'رد شد (409)', detail, life: 4000 })
  } else {
    toast.add({ severity: 'error', summary: 'خطا', detail: 'انتقال کارت ناموفق بود.', life: 4000 })
  }
}

function onDragStart(event: DragEvent, cardId: string) {
  event.dataTransfer?.setData('text/card-id', cardId)
}

async function onDrop(event: DragEvent, stage: Stage) {
  const cardId = event.dataTransfer?.getData('text/card-id')
  if (!cardId) return
  const card = cards.items.find((c) => c.id === cardId)
  if (!card || card.stage === stage) return
  moveTargets.value[cardId] = stage
  await onMove(card)
}

async function submitComment() {
  const cardId = selectedCardId.value
  const body = newComment.value.trim()
  if (!cardId || !body) return
  const result = await comments.addComment(cardId, body)
  if (result.ok) {
    newComment.value = ''
  } else {
    toast.add({ severity: 'error', summary: 'خطا', detail: 'ثبت دیدگاه ناموفق بود.', life: 3500 })
  }
}

function logout() {
  auth.logout()
  router.replace({ name: 'login' })
}

watch(mineOnly, () => { void loadBoard() })
watch(selectedCardId, async (id) => {
  comments.clear()
  newComment.value = ''
  if (id) {
    await cards.fetchCard(id)
    await comments.fetchComments(id)
  } else {
    cards.current = null
    cards.currentError = null
  }
}, { immediate: true })

onMounted(() => { void loadBoard() })
</script>

<template>
  <div class="min-h-screen p-4 md:p-6" style="background: var(--color-bg); color: var(--color-text);">
    <header class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between mb-6">
      <div>
        <h1 class="text-2xl font-semibold m-0">تابلوی Gantry</h1>
        <p class="m-0 mt-1 text-sm" style="color: var(--color-text-muted);">
          {{ auth.user?.display_name }} ({{ auth.user?.role }})
        </p>
      </div>
      <div class="flex gap-2 items-center flex-wrap">
        <Button
          :label="mineOnly ? 'همه کارت‌ها' : 'کارت‌های من'"
          :severity="mineOnly ? 'primary' : 'secondary'"
          :outlined="!mineOnly"
          @click="toggleMine"
        />
        <Button label="خروج" severity="secondary" outlined @click="logout" />
      </div>
    </header>

    <Message v-if="cards.error" severity="error" :closable="false" class="mb-4">
      {{ cards.error }}
      <template #icon><span /></template>
    </Message>

    <div v-if="cards.loading" class="grid gap-4" style="grid-template-columns: repeat(6, minmax(220px, 1fr)); overflow-x: auto;">
      <div v-for="s in STAGES" :key="s.value" class="p-3 rounded-lg" style="background: var(--color-surface-muted); min-inline-size: 220px;">
        <Skeleton width="8rem" height="1.5rem" class="mb-3" />
        <Skeleton height="5rem" class="mb-2" />
        <Skeleton height="5rem" />
      </div>
    </div>

    <div v-else-if="!cards.error && cards.items.length === 0" class="p-8 text-center rounded-lg" style="background: var(--color-surface); border: 1px solid var(--color-border);">
      <p class="text-lg font-medium m-0">کارتی یافت نشد.</p>
      <p class="m-0 mt-2" style="color: var(--color-text-muted);">فیلتر را تغییر دهید یا کارت جدیدی بسازید.</p>
    </div>

    <div v-else class="grid gap-4 pb-4" style="grid-template-columns: repeat(6, minmax(220px, 1fr)); overflow-x: auto;">
      <section
        v-for="col in columns"
        :key="col.value"
        class="p-3 rounded-lg flex flex-col gap-3"
        style="background: var(--color-surface-muted); min-inline-size: 220px;"
        @dragover.prevent
        @drop="onDrop($event, col.value)"
      >
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold m-0">{{ col.label }}</h2>
          <Tag :value="String(col.items.length)" severity="secondary" />
        </div>

        <div v-if="col.items.length === 0" class="text-sm p-3 rounded" style="color: var(--color-text-muted); background: var(--color-surface); border: 1px dashed var(--color-border);">
          خالی
        </div>

        <Card
          v-for="card in col.items"
          :key="card.id"
          class="cursor-pointer"
          draggable="true"
          @dragstart="onDragStart($event, card.id)"
          @click="openCard(card.id)"
        >
          <template #title>
            <div class="text-sm font-semibold leading-5" style="color: var(--color-text);">{{ card.title }}</div>
          </template>
          <template #content>
            <p class="m-0 text-sm" style="color: var(--color-text-muted);">{{ card.goal }}</p>
            <div class="mt-3 flex flex-col gap-2" @click.stop>
              <Select
                v-model="moveTargets[card.id]"
                :options="STAGES.filter((s) => s.value !== card.stage)"
                option-label="label"
                option-value="value"
                placeholder="انتقال به..."
                class="w-full"
              />
              <Button
                label="انتقال"
                size="small"
                :loading="cards.saving"
                :disabled="cards.saving || !moveTargets[card.id]"
                @click="onMove(card)"
              />
            </div>
          </template>
        </Card>
      </section>
    </div>

    <Dialog
      :visible="drawerVisible"
      modal
      :header="cards.current?.title ?? 'جزئیات کارت'"
      :style="{ width: 'min(720px, 95vw)' }"
      @update:visible="(v: boolean) => { if (!v) closeDrawer() }"
    >
      <div v-if="cards.currentLoading" class="flex flex-col gap-3">
        <Skeleton width="60%" height="1.5rem" />
        <Skeleton height="4rem" />
        <Skeleton height="8rem" />
      </div>
      <Message v-else-if="cards.currentError" severity="error" :closable="false">{{ cards.currentError }}</Message>
      <div v-else-if="cards.current" class="flex flex-col gap-4">
        <div>
          <div class="text-sm" style="color: var(--color-text-muted);">مرحله</div>
          <Tag :value="STAGE_LABEL[cards.current.stage]" />
        </div>
        <div>
          <div class="text-sm mb-1" style="color: var(--color-text-muted);">هدف</div>
          <p class="m-0 whitespace-pre-wrap">{{ cards.current.goal }}</p>
        </div>
        <div>
          <div class="text-sm mb-1" style="color: var(--color-text-muted);">معیارهای پذیرش</div>
          <ul class="m-0 ps-5">
            <li v-for="(c, i) in cards.current.acceptance_criteria" :key="i">{{ c }}</li>
          </ul>
        </div>
        <div v-if="cards.current.out_of_scope?.length">
          <div class="text-sm mb-1" style="color: var(--color-text-muted);">خارج از محدوده</div>
          <ul class="m-0 ps-5">
            <li v-for="(c, i) in cards.current.out_of_scope" :key="i">{{ c }}</li>
          </ul>
        </div>

        <section class="border-t pt-4" style="border-color: var(--color-border);">
          <h3 class="text-base font-semibold m-0 mb-3">دیدگاه‌ها</h3>
          <div v-if="comments.loading" class="flex flex-col gap-2">
            <Skeleton height="3rem" />
            <Skeleton height="3rem" />
          </div>
          <Message v-else-if="comments.error" severity="error" :closable="false">{{ comments.error }}</Message>
          <div v-else-if="comments.items.length === 0" class="text-sm" style="color: var(--color-text-muted);">هنوز دیدگاهی ثبت نشده است.</div>
          <div v-else class="flex flex-col gap-2">
            <div v-for="comment in comments.items" :key="comment.id" class="p-3 rounded" style="background: var(--color-surface-muted);">
              <div class="text-xs mb-1" style="color: var(--color-text-muted);">{{ comment.author.display_name }}</div>
              <div class="whitespace-pre-wrap">{{ comment.body }}</div>
            </div>
          </div>

          <form class="mt-4 flex flex-col gap-2" @submit.prevent="submitComment">
            <Textarea v-model="newComment" rows="3" auto-resize class="w-full" placeholder="دیدگاه جدید..." />
            <div>
              <Button
                type="submit"
                label="ارسال دیدگاه"
                :loading="comments.saving"
                :disabled="comments.saving || !newComment.trim()"
              />
            </div>
          </form>
        </section>
      </div>
      <div v-else class="text-sm" style="color: var(--color-text-muted);">کارتی انتخاب نشده است.</div>
    </Dialog>
  </div>
</template>
