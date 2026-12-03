import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  listCardsApiV1CardsGet,
  getCardApiV1CardsCardIdGet,
  transitionCardApiV1CardsCardIdTransitionPost,
  createCardApiV1CardsPost,
  updateCardApiV1CardsCardIdPatch,
  setAssigneeApiV1CardsCardIdAssigneePut,
  deleteCardApiV1CardsCardIdDelete,
  claimCardApiV1CardsCardIdClaimPost,
} from '@/client/sdk.gen'
import type { CardRead, CardCreate, CardUpdate, Stage } from '@/client/types.gen'

export const useCardsStore = defineStore('cards', () => {
  const items = ref<CardRead[]>([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const current = ref<CardRead | null>(null)
  const currentLoading = ref(false)
  const currentError = ref<string | null>(null)
  const saving = ref(false)

  async function fetchCards(params: { assignee?: string; q?: string; limit?: number; offset?: number } = {}) {
    loading.value = true
    error.value = null
    try {
      const { data, error: err } = await listCardsApiV1CardsGet({
        query: {
          assignee: params.assignee,
          q: params.q,
          limit: params.limit ?? 100,
          offset: params.offset ?? 0,
        },
      })
      if (err || !data) {
        error.value = 'بارگذاری کارت‌ها ناموفق بود.'
        items.value = []
        total.value = 0
        return
      }
      items.value = data.items
      total.value = data.total
    } catch {
      error.value = 'خطا در ارتباط با سرور.'
      items.value = []
      total.value = 0
    } finally {
      loading.value = false
    }
  }

  async function fetchCard(cardId: string) {
    currentLoading.value = true
    currentError.value = null
    try {
      const { data, error: err } = await getCardApiV1CardsCardIdGet({ path: { card_id: cardId } })
      if (err || !data) {
        currentError.value = 'بارگذاری کارت ناموفق بود.'
        current.value = null
        return
      }
      current.value = data
      const idx = items.value.findIndex((c) => c.id === data.id)
      if (idx >= 0) items.value[idx] = data
    } catch {
      currentError.value = 'خطا در ارتباط با سرور.'
      current.value = null
    } finally {
      currentLoading.value = false
    }
  }

  async function transitionCard(cardId: string, targetStage: Stage) {
    saving.value = true
    try {
      const { data, error: err, response } = await transitionCardApiV1CardsCardIdTransitionPost({
        path: { card_id: cardId },
        body: { to_stage: targetStage },
      })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = items.value.map((c) => (c.id === data.id ? data : c))
      if (current.value?.id === data.id) current.value = data
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  async function createCard(payload: CardCreate) {
    saving.value = true
    try {
      const { data, error: err, response } = await createCardApiV1CardsPost({ body: payload })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = [data, ...items.value]
      total.value += 1
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  async function updateCard(cardId: string, payload: CardUpdate) {
    saving.value = true
    try {
      const { data, error: err, response } = await updateCardApiV1CardsCardIdPatch({
        path: { card_id: cardId },
        body: payload,
      })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = items.value.map((c) => (c.id === data.id ? data : c))
      if (current.value?.id === data.id) current.value = data
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  async function setAssignee(cardId: string, assigneeId: string | null) {
    saving.value = true
    try {
      const { data, error: err, response } = await setAssigneeApiV1CardsCardIdAssigneePut({
        path: { card_id: cardId },
        body: { assignee_id: assigneeId },
      })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = items.value.map((c) => (c.id === data.id ? data : c))
      if (current.value?.id === data.id) current.value = data
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  async function deleteCard(cardId: string) {
    saving.value = true
    try {
      const { error: err, response } = await deleteCardApiV1CardsCardIdDelete({ path: { card_id: cardId } })
      if (err) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = items.value.filter((c) => c.id !== cardId)
      total.value = Math.max(0, total.value - 1)
      if (current.value?.id === cardId) current.value = null
      return { ok: true as const }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  async function claimCard(cardId: string) {
    saving.value = true
    try {
      const { data, error: err, response } = await claimCardApiV1CardsCardIdClaimPost({ path: { card_id: cardId } })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = items.value.map((c) => (c.id === data.id ? data : c))
      if (current.value?.id === data.id) current.value = data
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  return {
    items, total, loading, error,
    current, currentLoading, currentError, saving,
    fetchCards, fetchCard, transitionCard, createCard, updateCard, setAssignee, deleteCard, claimCard,
  }
})
