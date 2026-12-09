<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Divider from 'primevue/divider'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import SelectButton from 'primevue/selectbutton'
import ChatDrawer from '@/components/ChatDrawer.vue'
import GantryLogo from '@/components/GantryLogo.vue'
import PrdsPanel from '@/components/PrdsPanel.vue'
import RulesPanel from '@/components/RulesPanel.vue'
import { useAuthStore } from '@/stores/auth'
import { useTheme } from '@/composables/useTheme'
import { useCardsStore } from '@/stores/cards'
import { useCommentsStore } from '@/stores/comments'
import { useActorsStore } from '@/stores/actors'
import { explainTransitionBlock } from '@/utils/transitionFeedback'
import { client } from '@/api/client'
import type { CardRead, Stage } from '@/client/types.gen'

const STAGES: { value: Stage; label: string; accent: string; soft: string }[] = [
  { value: 'spec', label: 'مشخصات', accent: 'var(--stage-spec)', soft: 'var(--stage-spec-soft)' },
  { value: 'ready', label: 'آماده', accent: 'var(--stage-ready)', soft: 'var(--stage-ready-soft)' },
  { value: 'building', label: 'در حال ساخت', accent: 'var(--stage-building)', soft: 'var(--stage-building-soft)' },
  { value: 'checks', label: 'بررسی', accent: 'var(--stage-checks)', soft: 'var(--stage-checks-soft)' },
  { value: 'validation', label: 'اعتبارسنجی', accent: 'var(--stage-validation)', soft: 'var(--stage-validation-soft)' },
  { value: 'done', label: 'انجام‌شده', accent: 'var(--stage-done)', soft: 'var(--stage-done-soft)' },
]

const STAGE_LABEL = Object.fromEntries(STAGES.map((s) => [s.value, s.label])) as Record<Stage, string>
const ALLOWED_TRANSITIONS: Record<Stage, Stage[]> = {
  spec: ['ready'],
  ready: ['spec', 'building'],
  building: ['checks'],
  checks: ['validation', 'building'],
  validation: ['done', 'building'],
  done: [],
}

const auth = useAuthStore()
const cards = useCardsStore()
const comments = useCommentsStore()
const actorsStore = useActorsStore()
const route = useRoute()
const router = useRouter()
const toast = useToast()
const { theme, setTheme } = useTheme()

const themeOptions = [
  { label: 'روشن', value: 'light', icon: 'pi pi-sun' },
  { label: 'تاریک', value: 'dark', icon: 'pi pi-moon' },
  { label: 'حالت مطالعه', value: 'reading', icon: 'pi pi-book' },
]

const activeTab = ref<'board' | 'prds' | 'rules'>(route.name === 'prds' ? 'prds' : route.name === 'rules' ? 'rules' : 'board')
const healthOk = ref<boolean | null>(null)

watch(() => route.name, (name) => {
  if (name === 'prds') activeTab.value = 'prds'
  else if (name === 'rules') activeTab.value = 'rules'
  else if (name === 'board' || name === 'card') activeTab.value = 'board'
})
const search = ref('')
const mineOnly = computed(() => route.query.mine === '1')
const selectedCardId = computed(() => (typeof route.params.id === 'string' ? route.params.id : null))
const drawerVisible = computed(() => Boolean(selectedCardId.value))
const newComment = ref('')
const dragOverStage = ref<Stage | null>(null)
const draggedCardId = ref<string | null>(null)
const moveTargets = ref<Record<string, Stage | null>>({})
const chatOpen = ref(false)
const showPasswordDialog = ref(false)
const passwordForm = ref({ current: '', next: '', confirm: '' })
const passwordSaving = ref(false)
const passwordError = ref<string | null>(null)

const showCreate = ref(false)
const createForm = ref({ title: '', goal: '', acceptanceCriteria: '', outOfScope: '' })
const createError = ref<string | null>(null)

const editTitle = ref(false)
const titleDraft = ref('')
const titleError = ref<string | null>(null)
const editSpec = ref(false)
const specDraft = ref({ title: '', goal: '', acceptanceCriteria: '', outOfScope: '' })
const specError = ref<string | null>(null)

const isAgent = computed(() => auth.user?.role === 'agent')

const filteredCards = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return cards.items
  return cards.items.filter((c) => c.title.toLowerCase().includes(q) || c.id.toLowerCase().includes(q))
})

const columns = computed(() =>
  STAGES.map((stage) => ({
    ...stage,
    items: filteredCards.value.filter((c) => c.stage === stage.value),
  })),
)

const actorsOptions = computed(() =>
  actorsStore.items.map((a) => ({ label: `${a.display_name} (${a.role})`, value: a.id, role: a.role })),
)

function stageOptionsFor(stage: Stage) {
  return ALLOWED_TRANSITIONS[stage].map((s) => ({ label: STAGE_LABEL[s], value: s }))
}

function transitionFeedbackFor(card: CardRead, target: Stage | null | undefined, errorCode?: string | null, errorMessage?: string | null) {
  return explainTransitionBlock({
    actor: auth.user ? { id: auth.user.actor_id, role: auth.user.role } : null,
    card: { stage: card.stage, assigneeId: card.assignee?.id ?? null },
    target: target ?? null,
    errorCode,
    errorMessage,
  })
}

function blockedByRule(card: CardRead, target: Stage) {
  const actor = auth.user
  if (!actor) return false
  if (actor.role === 'agent' && target === 'done') return true
  if (actor.role === 'agent' && card.assignee?.id && card.assignee.id !== actor.actor_id) return true
  // built_by is not exposed in CardRead; self-validation is enforced on 409 by backend.
  return false
}

function moveHint(card: CardRead, target: Stage | null | undefined) {
  if (!target) return null
  if (!blockedByRule(card, target)) return null
  return transitionFeedbackFor(card, target)
}

async function loadBoard() {
  const assignee = mineOnly.value ? auth.user?.actor_id : undefined
  await cards.fetchCards({ assignee, limit: 100 })
}

async function checkHealth() {
  try {
    const { response } = await client.get({ url: '/api/v1/health' })
    healthOk.value = response?.ok ?? false
  } catch {
    healthOk.value = false
  }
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
  editTitle.value = false
  titleError.value = null
  const query = mineOnly.value ? { mine: '1' } : {}
  router.push({ name: 'board', query })
}

function cardById(id: string) {
  return cards.items.find((c) => c.id === id)
}

async function onMove(card: CardRead, targetStage?: Stage | null) {
  const target = targetStage ?? moveTargets.value[card.id]
  if (!target || target === card.stage) return
  const fb = moveHint(card, target)
  if (fb) {
    toast.add({ severity: 'warn', summary: fb.title, detail: fb.detail, life: 5500 })
    return
  }
  const result = await cards.transitionCard(card.id, target)
  if (result.ok) {
    toast.add({ severity: 'success', summary: 'انتقال انجام شد', detail: `کارت به «${STAGE_LABEL[target]}» منتقل شد.`, life: 2500 })
    moveTargets.value[card.id] = null
  } else if (result.status === 409 || result.status === 403) {
    const err: any = result.error
    const fb2 = transitionFeedbackFor(card, target, err?.error?.code || err?.code, err?.error?.message || err?.message)
    toast.add({
      severity: 'warn',
      summary: fb2?.title || 'انتقال ممکن نیست',
      detail: fb2?.detail || err?.error?.message || 'انتقال کارت ناموفق بود.',
      life: 5500,
    })
  } else {
    toast.add({ severity: 'error', summary: 'خطا', detail: 'انتقال کارت ناموفق بود.', life: 4000 })
  }
}

function onDragStart(event: DragEvent, cardId: string) {
  draggedCardId.value = cardId
  event.dataTransfer?.setData('text/card-id', cardId)
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}
function onDragOver(event: DragEvent, stage: Stage) {
  event.preventDefault()
  const card = draggedCardId.value ? cardById(draggedCardId.value) : null
  if (card && ALLOWED_TRANSITIONS[card.stage].includes(stage) && !blockedByRule(card, stage)) {
    dragOverStage.value = stage
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  } else {
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'none'
  }
}
function onDragLeave(stage: Stage) {
  if (dragOverStage.value === stage) dragOverStage.value = null
}
function onDragEnd() {
  draggedCardId.value = null
  dragOverStage.value = null
}
async function onDrop(event: DragEvent, stage: Stage) {
  event.preventDefault()
  const cardId = event.dataTransfer?.getData('text/card-id') || draggedCardId.value
  dragOverStage.value = null
  draggedCardId.value = null
  if (!cardId) return
  const card = cardById(cardId)
  if (!card || card.stage === stage) return
  if (!ALLOWED_TRANSITIONS[card.stage].includes(stage)) {
    toast.add({ severity: 'warn', summary: 'انتقال مجاز نیست', detail: 'این انتقال طبق قوانین جریان کار مجاز نیست. فقط مراحل مجاز را انتخاب کنید.', life: 4000 })
    return
  }
  const fb = moveHint(card, stage)
  if (fb) {
    toast.add({ severity: 'warn', summary: fb.title, detail: fb.detail, life: 5500 })
    return
  }
  moveTargets.value[cardId] = stage
  await onMove(card, stage)
}

async function submitComment() {
  const cardId = selectedCardId.value
  const body = newComment.value.trim()
  if (!cardId || !body) return
  const result = await comments.addComment(cardId, body)
  if (result.ok) newComment.value = ''
  else toast.add({ severity: 'error', summary: 'خطا', detail: 'ثبت دیدگاه ناموفق بود.', life: 3500 })
}

function logout() {
  auth.logout()
  router.replace({ name: 'login' })
}

function openPasswordDialog() {
  passwordForm.value = { current: '', next: '', confirm: '' }
  passwordError.value = null
  showPasswordDialog.value = true
}

async function submitPasswordChange() {
  passwordError.value = null
  if (!passwordForm.value.current || !passwordForm.value.next || !passwordForm.value.confirm) {
    passwordError.value = 'همه فیلدها الزامی است.'
    return
  }
  if (passwordForm.value.next.length < 8) {
    passwordError.value = 'رمز عبور جدید باید حداقل ۸ کاراکتر باشد.'
    return
  }
  if (passwordForm.value.next !== passwordForm.value.confirm) {
    passwordError.value = 'تکرار رمز عبور جدید هم‌خوانی ندارد.'
    return
  }
  passwordSaving.value = true
  try {
    const { error, response } = await client.post({
      url: '/api/v1/auth/change-password',
      body: { current_password: passwordForm.value.current, new_password: passwordForm.value.next },
    })
    if (error) {
      const code = (error as any)?.error?.code
      const msg = (error as any)?.error?.message
      if (response?.status === 400 || code === 'invalid_current_password') {
        passwordError.value = 'رمز عبور فعلی نادرست است.'
      } else {
        passwordError.value = String(msg || 'تغییر رمز عبور ناموفق بود.')
      }
      return
    }
    showPasswordDialog.value = false
    toast.add({ severity: 'success', summary: 'رمز عبور تغییر کرد', life: 3000 })
  } catch {
    passwordError.value = 'خطا در ارتباط با سرور.'
  } finally {
    passwordSaving.value = false
  }
}

function openCreate() {
  createError.value = null
  createForm.value = { title: '', goal: '', acceptanceCriteria: '', outOfScope: '' }
  showCreate.value = true
}

async function submitCreate() {
  createError.value = null
  const criteria = createForm.value.acceptanceCriteria.split('\n').map((s) => s.trim()).filter(Boolean)
  const outOfScope = createForm.value.outOfScope.split('\n').map((s) => s.trim()).filter(Boolean)
  if (!createForm.value.title.trim() || !createForm.value.goal.trim() || criteria.length === 0) {
    createError.value = 'عنوان، هدف و حداقل یک معیار پذیرش الزامی است.'
    return
  }
  const result = await cards.createCard({
    title: createForm.value.title.trim(),
    goal: createForm.value.goal.trim(),
    acceptance_criteria: criteria,
    out_of_scope: outOfScope,
  })
  if (result.ok) {
    showCreate.value = false
    toast.add({ severity: 'success', summary: 'کارت ایجاد شد', life: 2500 })
  } else {
    const msg = (result.error as any)?.error?.message || (result.error as any)?.message || 'ایجاد کارت ناموفق بود.'
    createError.value = String(msg)
  }
}

function startEditTitle() {
  if (!cards.current) return
  titleDraft.value = cards.current.title
  titleError.value = null
  editTitle.value = true
}
function cancelEditTitle() {
  editTitle.value = false
  titleError.value = null
}
async function saveTitle() {
  if (!cards.current) return
  const title = titleDraft.value.trim()
  if (!title) { titleError.value = 'عنوان نمی‌تواند خالی باشد.'; return }
  const result = await cards.updateCard(cards.current.id, { title, expected_version: cards.current.version })
  if (result.ok) {
    editTitle.value = false
    titleError.value = null
    toast.add({ severity: 'success', summary: 'عنوان ذخیره شد', life: 2000 })
  } else if (result.status === 409) {
    titleError.value = 'نسخه کارت تغییر کرده است. کارت دوباره بارگذاری شد.'
    await cards.fetchCard(cards.current.id)
  } else {
    const msg = (result.error as any)?.error?.message || 'ذخیره عنوان ناموفق بود.'
    titleError.value = String(msg)
  }
}

async function onAssigneeChange(actorId: string | null) {
  if (!cards.current) return
  const result = await cards.setAssignee(cards.current.id, actorId)
  if (result.ok) {
    toast.add({ severity: 'success', summary: 'مسئول به‌روزرسانی شد', life: 2000 })
  } else if (result.status === 409) {
    const msg = (result.error as any)?.error?.message || 'تغییر مسئول مجاز نیست.'
    toast.add({ severity: 'warn', summary: 'رد شد (409)', detail: String(msg), life: 4000 })
  } else {
    toast.add({ severity: 'error', summary: 'خطا', detail: 'به‌روزرسانی مسئول ناموفق بود.', life: 3500 })
  }
}

function startEditSpec() {
  if (!cards.current) return
  specDraft.value = {
    title: cards.current.title,
    goal: cards.current.goal,
    acceptanceCriteria: (cards.current.acceptance_criteria || []).join('\n'),
    outOfScope: (cards.current.out_of_scope || []).join('\n'),
  }
  specError.value = null
  editSpec.value = true
}
function cancelEditSpec() { editSpec.value = false; specError.value = null }
async function saveSpec() {
  if (!cards.current) return
  const criteria = specDraft.value.acceptanceCriteria.split('\n').map((s) => s.trim()).filter(Boolean)
  const outOfScope = specDraft.value.outOfScope.split('\n').map((s) => s.trim()).filter(Boolean)
  if (!specDraft.value.title.trim() || !specDraft.value.goal.trim() || criteria.length === 0) {
    specError.value = 'عنوان، هدف و حداقل یک معیار پذیرش الزامی است.'
    return
  }
  const res = await cards.updateCard(cards.current.id, {
    title: specDraft.value.title.trim(),
    goal: specDraft.value.goal.trim(),
    acceptance_criteria: criteria,
    out_of_scope: outOfScope,
    expected_version: cards.current.version,
  })
  if (res.ok) {
    editSpec.value = false
    specError.value = null
    toast.add({ severity: 'success', summary: 'مشخصات ذخیره شد', life: 2000 })
  } else if (res.status === 409) {
    specError.value = 'نسخه کارت تغییر کرده است. کارت دوباره بارگذاری شد.'
    await cards.fetchCard(cards.current.id)
  } else {
    const msg = (res.error as any)?.error?.message || 'ذخیره مشخصات ناموفق بود.'
    specError.value = String(msg)
  }
}

async function onDeleteCard() {
  if (!cards.current) return
  if (!window.confirm('آیا از حذف این کارت مطمئن هستید؟')) return
  const id = cards.current.id
  const res = await cards.deleteCard(id)
  if (res.ok) {
    toast.add({ severity: 'success', summary: 'کارت حذف شد', life: 2500 })
    closeDrawer()
  } else {
    const msg = (res.error as any)?.error?.message || 'حذف کارت ناموفق بود.'
    toast.add({ severity: 'error', summary: 'خطا', detail: String(msg), life: 4000 })
  }
}

async function onClaimCard() {
  if (!cards.current) return
  const res = await cards.claimCard(cards.current.id)
  if (res.ok) {
    toast.add({ severity: 'success', summary: 'کارت به شما اختصاص یافت', life: 2500 })
  } else {
    const msg = (res.error as any)?.error?.message || 'ادعای کارت ناموفق بود.'
    toast.add({ severity: 'warn', summary: 'انجام نشد', detail: String(msg), life: 4000 })
  }
}

function formatTime(iso?: string) {
  if (!iso) return ''
  try { return new Date(iso).toLocaleString('fa-IR', { dateStyle: 'short', timeStyle: 'short' }) } catch { return iso }
}

watch(mineOnly, () => { void loadBoard() })
watch(selectedCardId, async (id) => {
  comments.clear()
  newComment.value = ''
  editTitle.value = false
  titleError.value = null
  editSpec.value = false
  specError.value = null
  if (id) {
    await cards.fetchCard(id)
    await comments.fetchComments(id)
  } else {
    cards.current = null
    cards.currentError = null
  }
}, { immediate: true })

onMounted(() => {
  void loadBoard()
  void actorsStore.fetchActors()
  void checkHealth()
})
</script>

<template>
  <div class="min-h-screen" style="background: var(--surface-canvas); color: var(--color-text);">
    <header class="sticky top-0 z-30 border-b" style="background: var(--surface-overlay); border-color: var(--color-border); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);">
      <div class="max-w-[1680px] mx-auto px-4 md:px-6 py-4 flex flex-col gap-4">
        <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div class="flex items-center gap-3">
            <GantryLogo :size="42" />
            <div>
              <h1 class="text-xl md:text-2xl font-semibold m-0 leading-tight tracking-tight">فضای کاری Gantry</h1>
              <p class="m-0 text-sm" style="color: var(--color-text-muted);">برد اجرایی، شفاف و آرام برای تیم و نماینده‌ها</p>
            </div>
          </div>
          <div class="flex flex-wrap items-center gap-2 md:gap-3">
            <Tag :value="healthOk === null ? 'بررسی API...' : healthOk ? 'API آماده' : 'API در دسترس نیست'" :severity="healthOk === null ? 'secondary' : healthOk ? 'success' : 'danger'" />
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
            <Button label="دستیار هوشمند" icon="pi pi-sparkles" severity="secondary" outlined @click="chatOpen = true" />
            <div class="flex items-center gap-2 px-3 py-2 rounded-xl border" style="background: var(--surface-card); border-color: var(--color-border); box-shadow: var(--shadow-card);">
              <span class="text-sm font-medium">{{ auth.user?.display_name }}</span>
              <Tag :value="auth.user?.is_admin ? 'مدیر سیستم' : auth.user?.role === 'agent' ? 'عامل هوشمند' : 'کاربر انسانی'" :severity="auth.user?.is_admin ? 'warn' : auth.user?.role === 'agent' ? 'info' : 'success'" />
            </div>
            <Button label="تغییر رمز عبور" icon="pi pi-key" severity="secondary" text @click="openPasswordDialog" />
            <Button label="خروج" severity="secondary" text @click="logout" />
          </div>
        </div>

        <div class="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <div class="flex flex-wrap gap-2">
            <Button label="برد" :severity="activeTab === 'board' ? 'primary' : 'secondary'" :outlined="activeTab !== 'board'" @click="activeTab = 'board'" />
            <Button label="PRDها" :severity="activeTab === 'prds' ? 'primary' : 'secondary'" :outlined="activeTab !== 'prds'" @click="activeTab = 'prds'" />
            <Button label="قواعد و سیستم" :severity="activeTab === 'rules' ? 'primary' : 'secondary'" :outlined="activeTab !== 'rules'" @click="activeTab = 'rules'" />
          </div>
          <div v-if="activeTab === 'board'" class="flex flex-col sm:flex-row gap-2 sm:items-center flex-1 xl:justify-end">
            <div class="relative w-full sm:max-w-sm">
              <i class="pi pi-search absolute top-1/2 -translate-y-1/2 text-sm" style="inset-inline-start: 0.875rem; color: var(--color-text-muted);" aria-hidden="true"></i>
              <InputText v-model="search" class="w-full" style="padding-inline-start: 2.5rem; padding-inline-end: 2.5rem;" placeholder="جست‌وجوی کارت (عنوان یا شناسه)..." />
              <button v-if="search" type="button" class="absolute top-1/2 -translate-y-1/2 px-2 py-1 text-sm" style="inset-inline-end: 0.5rem; color: var(--color-text-muted); background: transparent; border: 0; cursor: pointer;" aria-label="پاک کردن جست‌وجو" @click="search = ''">×</button>
            </div>
            <Button :label="mineOnly ? 'همه کارت‌ها' : 'کارت‌های من'" :severity="mineOnly ? 'primary' : 'secondary'" :outlined="!mineOnly" icon="pi pi-filter" @click="toggleMine" />
            <span v-tooltip.top="isAgent ? 'ایجاد کارت فقط برای کاربران انسانی فعال است' : null">
              <Button label="کارت جدید" icon="pi pi-plus" :disabled="isAgent" @click="openCreate" />
            </span>
          </div>
        </div>
      </div>
    </header>

    <main class="max-w-[1680px] mx-auto px-4 md:px-6 py-6">
      <PrdsPanel v-if="activeTab === 'prds'" @cards-changed="loadBoard" />
      <RulesPanel v-else-if="activeTab === 'rules'" />
      <template v-else>
      <Message v-if="cards.error" severity="error" :closable="false" class="mb-4">{{ cards.error }}</Message>

      <div v-if="cards.loading" class="grid gap-4 overflow-x-auto pb-2" style="grid-template-columns: repeat(6, minmax(280px, 1fr));">
        <div v-for="s in STAGES" :key="s.value" class="p-4 rounded-2xl border" style="background: var(--surface-muted); border-color: var(--color-border); min-inline-size: 280px; box-shadow: var(--shadow-card);">
          <div class="h-1 rounded-full mb-4" :style="{ background: s.accent }"></div>
          <div class="flex items-center justify-between mb-4"><Skeleton width="7rem" height="1.25rem" /><Skeleton width="2rem" height="1.5rem" border-radius="999px" /></div>
          <Skeleton height="7.5rem" class="mb-3" border-radius="14px" />
          <Skeleton height="7.5rem" border-radius="14px" />
        </div>
      </div>

      <div v-else-if="!cards.error && filteredCards.length === 0" class="p-12 text-center rounded-2xl border" style="background: var(--surface-card); border-color: var(--color-border); box-shadow: var(--shadow-card);">
        <div class="w-14 h-14 rounded-2xl mx-auto mb-4 flex items-center justify-center" style="background: var(--color-accent-soft); color: var(--color-accent);"><i class="pi pi-inbox text-xl"></i></div>
        <div class="text-lg font-medium">کارتی برای نمایش وجود ندارد.</div>
        <p class="mt-2 mb-0 text-sm" style="color: var(--color-text-muted);">{{ search ? 'جست‌وجو را پاک کنید یا عبارت دیگری امتحان کنید.' : 'فیلتر را تغییر دهید یا یک کارت جدید بسازید.' }}</p>
      </div>

      <div v-else class="grid gap-4 overflow-x-auto pb-2" style="grid-template-columns: repeat(6, minmax(280px, 1fr));">
        <section
          v-for="col in columns"
          :key="col.value"
          class="p-4 rounded-2xl border flex flex-col gap-3 transition-all duration-200"
          :style="{
            background: dragOverStage === col.value ? col.soft : 'var(--surface-muted)',
            borderColor: dragOverStage === col.value ? col.accent : 'var(--color-border)',
            minInlineSize: '280px',
            minHeight: '360px',
            boxShadow: 'var(--shadow-card)',
          }"
          @dragover="onDragOver($event, col.value)"
          @dragleave="onDragLeave(col.value)"
          @drop="onDrop($event, col.value)"
        >
          <div class="h-1 rounded-full -mt-1 mb-1" :style="{ background: col.accent, opacity: 0.9 }"></div>
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span class="inline-block w-2.5 h-2.5 rounded-full" :style="{ background: col.accent }" aria-hidden="true"></span>
              <h2 class="text-sm font-semibold m-0">{{ col.label }}</h2>
            </div>
            <span class="text-xs px-2 py-1 rounded-full font-medium" :style="{ background: col.soft, color: col.accent }">{{ col.items.length }}</span>
          </div>

          <div v-if="col.items.length === 0" class="text-sm p-5 rounded-xl border border-dashed text-center flex-1 flex items-center justify-center" style="color: var(--color-text-muted); background: var(--surface-muted); border-color: var(--color-border);">
            کارتی در این مرحله نیست
          </div>

          <article
            v-for="card in col.items"
            :key="card.id"
            class="group rounded-xl border cursor-pointer transition-all duration-200"
            style="background: var(--surface-card); border-color: var(--color-border); box-shadow: var(--shadow-card);"
            draggable="true"
            @dragstart="onDragStart($event, card.id)"
            @dragend="onDragEnd"
            @click="openCard(card.id)"
          >
            <div class="p-4 flex flex-col gap-3">
              <div class="flex items-start justify-between gap-2">
                <span class="text-xs font-medium px-2 py-1 rounded-md" style="background: var(--surface-muted); color: var(--color-text-muted);">#{{ card.id }}</span>
                <span class="pi pi-arrows-alt text-xs opacity-0 group-hover:opacity-100 transition-opacity" style="color: var(--color-text-muted);" aria-hidden="true"></span>
              </div>
              <h3 class="m-0 text-sm font-semibold leading-6 overflow-hidden" style="display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;">{{ card.title }}</h3>
              <div class="flex items-center justify-between gap-2">
                <Tag v-if="card.assignee" :value="card.assignee.display_name" severity="info" rounded />
                <span v-else class="text-xs" style="color: var(--color-text-muted);">بدون مسئول</span>
              </div>
              <div class="pt-1" @click.stop>
                <Select
                  v-model="moveTargets[card.id]"
                  :options="stageOptionsFor(card.stage)"
                  option-label="label"
                  option-value="value"
                  placeholder="انتقال به مرحله مجاز..."
                  class="w-full"
                  size="small"
                />
                <div v-if="moveHint(card, moveTargets[card.id])" class="mt-2 text-xs leading-6 p-2 rounded-lg" style="background: var(--stage-building-soft); color: var(--color-warning);">
                  {{ moveHint(card, moveTargets[card.id])?.detail }}
                </div>
                <div class="mt-2 flex justify-end">
                  <Button label="انتقال" size="small" text :loading="cards.saving" :disabled="cards.saving || !moveTargets[card.id]" @click="onMove(card)" />
                </div>
              </div>
            </div>
          </article>
        </section>
      </div>
      </template>
    </main>

    <Dialog :visible="drawerVisible" modal :dismissable-mask="true" :draggable="false" :style="{ width: 'min(820px, 96vw)' }" :breakpoints="{ '960px': '96vw' }" @update:visible="(v: boolean) => { if (!v) closeDrawer() }">
      <template #header>
        <div class="flex items-center gap-2 min-w-0">
          <span v-if="cards.current" class="text-xs font-medium px-2 py-1 rounded-md" style="background: var(--surface-muted); color: var(--color-text-muted);">#{{ cards.current.id }}</span>
          <span class="text-base font-semibold truncate">{{ cards.current?.title ?? 'جزئیات کارت' }}</span>
        </div>
      </template>

      <div v-if="cards.currentLoading" class="flex flex-col gap-3 py-2">
        <Skeleton width="40%" height="1.5rem" />
        <Skeleton height="5rem" />
        <Skeleton height="8rem" />
        <Skeleton height="6rem" />
      </div>
      <Message v-else-if="cards.currentError" severity="error" :closable="false">{{ cards.currentError }}</Message>
      <div v-else-if="cards.current" class="flex flex-col gap-6 py-1">
        <section class="flex flex-col gap-4">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="flex flex-wrap gap-2 text-xs" style="color: var(--color-text-muted);">
              <span>نسخه: {{ cards.current.version }}</span>
              <span>منبع: {{ cards.current.source === 'prd' ? 'PRD' : 'دستی' }}</span>
              <span v-if="cards.current.prd_id">PRD: #{{ cards.current.prd_id }}</span>
              <span v-if="cards.current.created_by">ایجادکننده: {{ cards.current.created_by.display_name }}</span>
            </div>
            <div class="flex flex-wrap gap-2">
              <Button v-if="cards.current.stage === 'spec'" label="ویرایش مشخصات" icon="pi pi-pencil" size="small" severity="secondary" outlined :disabled="cards.saving" @click="startEditSpec" />
              <Button label="ادعا/اختصاص به من" icon="pi pi-user-plus" size="small" severity="secondary" outlined :disabled="cards.saving" @click="onClaimCard" />
              <Button label="حذف" icon="pi pi-trash" size="small" severity="danger" outlined :disabled="cards.saving" @click="onDeleteCard" />
            </div>
          </div>

          <div class="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
            <div class="flex-1 min-w-0">
              <div class="text-sm mb-2" style="color: var(--color-text-muted);">عنوان</div>
              <div v-if="!editTitle" class="flex items-start gap-2">
                <h2 class="text-xl font-semibold m-0 leading-7 break-words">{{ cards.current.title }}</h2>
                <Button v-if="cards.current.stage === 'spec' && !editSpec" icon="pi pi-pencil" text rounded size="small" aria-label="ویرایش عنوان" @click="startEditTitle" />
              </div>
              <div v-else class="flex flex-col gap-2">
                <InputText v-model="titleDraft" class="w-full" :disabled="cards.saving" />
                <div class="flex gap-2">
                  <Button label="ذخیره" size="small" :loading="cards.saving" :disabled="cards.saving || !titleDraft.trim()" @click="saveTitle" />
                  <Button label="انصراف" size="small" severity="secondary" text :disabled="cards.saving" @click="cancelEditTitle" />
                </div>
                <small v-if="titleError" style="color: var(--color-danger);">{{ titleError }}</small>
              </div>
            </div>
            <div class="flex flex-col gap-3 min-w-[240px]">
              <div>
                <div class="text-sm mb-2" style="color: var(--color-text-muted);">مرحله</div>
                <Tag :value="STAGE_LABEL[cards.current.stage]" />
              </div>
              <div>
                <div class="text-sm mb-2" style="color: var(--color-text-muted);">مسئول</div>
                <Select :model-value="cards.current.assignee?.id ?? null" :options="actorsOptions" option-label="label" option-value="value" show-clear placeholder="انتخاب مسئول..." class="w-full" :disabled="cards.saving" @update:model-value="onAssigneeChange" />
              </div>
            </div>
          </div>

          <div v-if="editSpec" class="rounded-xl border p-4 flex flex-col gap-3" style="background: var(--surface-muted); border-color: var(--color-border);">
            <Message v-if="specError" severity="error" :closable="false">{{ specError }}</Message>
            <label class="flex flex-col gap-2"><span class="text-sm font-medium">عنوان</span><InputText v-model="specDraft.title" :disabled="cards.saving" /></label>
            <label class="flex flex-col gap-2"><span class="text-sm font-medium">هدف</span><Textarea v-model="specDraft.goal" rows="3" auto-resize :disabled="cards.saving" /></label>
            <label class="flex flex-col gap-2"><span class="text-sm font-medium">معیارهای پذیرش (هر خط یک مورد)</span><Textarea v-model="specDraft.acceptanceCriteria" rows="4" auto-resize :disabled="cards.saving" /></label>
            <label class="flex flex-col gap-2"><span class="text-sm font-medium">خارج از محدوده (هر خط یک مورد)</span><Textarea v-model="specDraft.outOfScope" rows="3" auto-resize :disabled="cards.saving" /></label>
            <div class="flex justify-end gap-2">
              <Button label="انصراف" severity="secondary" text :disabled="cards.saving" @click="cancelEditSpec" />
              <Button label="ذخیره مشخصات" icon="pi pi-check" :loading="cards.saving" :disabled="cards.saving" @click="saveSpec" />
            </div>
          </div>

          <div>
            <div class="text-sm mb-2" style="color: var(--color-text-muted);">انتقال مرحله (فقط مراحل مجاز)</div>
            <div class="flex flex-wrap gap-2">
              <div v-for="opt in stageOptionsFor(cards.current.stage)" :key="opt.value" class="flex flex-col gap-1">
                <Button :label="opt.label" size="small" outlined :loading="cards.saving" :disabled="cards.saving || blockedByRule(cards.current!, opt.value)" @click="onMove(cards.current!, opt.value)" />
              </div>
              <span v-if="stageOptionsFor(cards.current.stage).length === 0" class="text-sm" style="color: var(--color-text-muted);">این کارت در مرحله پایانی است.</span>
            </div>
            <div class="mt-3 flex flex-col gap-2">
              <template v-for="opt in stageOptionsFor(cards.current!.stage)" :key="'fb-' + opt.value">
                <div v-if="moveHint(cards.current!, opt.value)" class="text-xs leading-6 p-3 rounded-xl border" style="background: var(--stage-building-soft); border-color: var(--color-border); color: var(--color-text);">
                  <div class="font-medium mb-1" style="color: var(--color-warning);">{{ moveHint(cards.current!, opt.value)?.title }}</div>
                  <div>{{ moveHint(cards.current!, opt.value)?.detail }}</div>
                </div>
              </template>
            </div>
          </div>
        </section>

        <Divider class="my-0" />

        <section class="grid gap-5">
          <div>
            <div class="text-sm mb-2" style="color: var(--color-text-muted);">هدف</div>
            <p class="m-0 whitespace-pre-wrap leading-7">{{ cards.current.goal }}</p>
          </div>
          <div>
            <div class="text-sm mb-2" style="color: var(--color-text-muted);">معیارهای پذیرش</div>
            <ul class="m-0 ps-5 flex flex-col gap-2">
              <li v-for="(c, i) in cards.current.acceptance_criteria" :key="i" class="leading-7">{{ c }}</li>
            </ul>
          </div>
          <div v-if="cards.current.out_of_scope?.length">
            <div class="text-sm mb-2" style="color: var(--color-text-muted);">خارج از محدوده</div>
            <ul class="m-0 ps-5 flex flex-col gap-2">
              <li v-for="(c, i) in cards.current.out_of_scope" :key="i" class="leading-7">{{ c }}</li>
            </ul>
          </div>
          <div v-if="(cards.current as any).depends_on?.length">
            <div class="text-sm mb-2" style="color: var(--color-text-muted);">وابستگی‌ها</div>
            <div class="flex flex-wrap gap-2">
              <Tag v-for="dep in (cards.current as any).depends_on" :key="dep" :value="`#${dep}`" severity="secondary" />
            </div>
          </div>
        </section>

        <Divider class="my-0" />

        <section>
          <div class="flex items-center justify-between mb-3">
            <h3 class="text-base font-semibold m-0">فعالیت و دیدگاه‌ها</h3>
            <Tag :value="String(comments.items.length)" severity="secondary" rounded />
          </div>

          <div v-if="comments.loading" class="flex flex-col gap-2">
            <Skeleton height="4rem" border-radius="12px" />
            <Skeleton height="4rem" border-radius="12px" />
          </div>
          <Message v-else-if="comments.error" severity="error" :closable="false">{{ comments.error }}</Message>
          <div v-else-if="comments.items.length === 0" class="text-sm p-4 rounded-xl border border-dashed" style="color: var(--color-text-muted); border-color: var(--color-border); background: var(--surface-muted);">
            هنوز دیدگاهی ثبت نشده است.
          </div>
          <div v-else class="flex flex-col gap-3">
            <div v-for="comment in comments.items" :key="comment.id" class="p-3 rounded-xl border" style="background: var(--surface-muted); border-color: var(--color-border);">
              <div class="flex items-center justify-between gap-2 mb-2">
                <div class="text-sm font-medium">{{ comment.author.display_name }}</div>
                <div class="text-xs" style="color: var(--color-text-muted);">{{ formatTime(comment.created_at) }}</div>
              </div>
              <div class="whitespace-pre-wrap leading-7">{{ comment.body }}</div>
            </div>
          </div>

          <form class="mt-4 flex flex-col gap-3" @submit.prevent="submitComment">
            <Textarea v-model="newComment" rows="3" auto-resize class="w-full" placeholder="دیدگاه خود را بنویسید..." :disabled="comments.saving" />
            <div class="flex justify-end">
              <Button type="submit" label="ارسال دیدگاه" icon="pi pi-send" :loading="comments.saving" :disabled="comments.saving || !newComment.trim()" />
            </div>
          </form>
        </section>
      </div>
      <div v-else class="text-sm" style="color: var(--color-text-muted);">کارتی انتخاب نشده است.</div>
    </Dialog>

    <Dialog v-model:visible="showCreate" modal header="کارت جدید" :style="{ width: 'min(680px, 96vw)' }">
      <form class="flex flex-col gap-4" @submit.prevent="submitCreate">
        <Message v-if="createError" severity="error" :closable="false">{{ createError }}</Message>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">عنوان</span>
          <InputText v-model="createForm.title" :disabled="cards.saving" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">هدف</span>
          <Textarea v-model="createForm.goal" rows="3" auto-resize :disabled="cards.saving" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">معیارهای پذیرش (هر خط یک مورد)</span>
          <Textarea v-model="createForm.acceptanceCriteria" rows="4" auto-resize :disabled="cards.saving" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">خارج از محدوده (اختیاری، هر خط یک مورد)</span>
          <Textarea v-model="createForm.outOfScope" rows="3" auto-resize :disabled="cards.saving" />
        </label>
        <div class="flex justify-end gap-2 pt-2">
          <Button type="button" label="انصراف" severity="secondary" text :disabled="cards.saving" @click="showCreate = false" />
          <Button type="submit" label="ایجاد کارت" icon="pi pi-check" :loading="cards.saving" :disabled="cards.saving" />
        </div>
      </form>
    </Dialog>

    <ChatDrawer v-model:visible="chatOpen" @cards-changed="loadBoard" />

    <Dialog v-model:visible="showPasswordDialog" modal header="تغییر رمز عبور" :style="{ width: 'min(520px, 96vw)' }">
      <form class="flex flex-col gap-4" @submit.prevent="submitPasswordChange">
        <Message v-if="passwordError" severity="error" :closable="false">{{ passwordError }}</Message>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">رمز عبور فعلی</span>
          <InputText v-model="passwordForm.current" type="password" autocomplete="current-password" :disabled="passwordSaving" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">رمز عبور جدید</span>
          <InputText v-model="passwordForm.next" type="password" autocomplete="new-password" :disabled="passwordSaving" required />
        </label>
        <label class="flex flex-col gap-2">
          <span class="text-sm font-medium">تکرار رمز عبور جدید</span>
          <InputText v-model="passwordForm.confirm" type="password" autocomplete="new-password" :disabled="passwordSaving" required />
        </label>
        <div class="flex justify-end gap-2">
          <Button type="button" label="انصراف" severity="secondary" text :disabled="passwordSaving" @click="showPasswordDialog = false" />
          <Button type="submit" label="ذخیره رمز عبور" icon="pi pi-check" :loading="passwordSaving" :disabled="passwordSaving" />
        </div>
      </form>
    </Dialog>
  </div>
</template>

<style scoped>
article:hover {
  box-shadow: var(--shadow-card-hover);
  border-color: var(--color-accent);
  transform: translateY(-1px);
}
</style>
