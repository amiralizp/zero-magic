import { defineStore } from 'pinia'
import { ref } from 'vue'
import { listPrdsApiV1PrdsGet, createPrdApiV1PrdsPost, breakdownPrdApiV1PrdsPrdIdBreakdownPost } from '@/client/sdk.gen'
import type { PrdRead, BreakdownRead } from '@/client/types.gen'

export const usePrdsStore = defineStore('prds', () => {
  const items = ref<PrdRead[]>([])
  const total = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const creating = ref(false)
  const breaking = ref<Record<string, boolean>>({})
  const breakdownResult = ref<BreakdownRead | null>(null)

  async function fetchPrds() {
    loading.value = true
    error.value = null
    try {
      const { data, error: err } = await listPrdsApiV1PrdsGet()
      if (err || !data) {
        error.value = 'بارگذاری PRDها ناموفق بود.'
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

  async function createPrd(payload: { title: string; body: string }) {
    creating.value = true
    try {
      const { data, error: err, response } = await createPrdApiV1PrdsPost({ body: payload })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = [data, ...items.value]
      total.value += 1
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      creating.value = false
    }
  }

  async function breakdown(prdId: string, payload: { prompt_version?: 'v1' | 'v2' | null; model?: string | null } = {}) {
    breaking.value = { ...breaking.value, [prdId]: true }
    try {
      const { data, error: err, response } = await breakdownPrdApiV1PrdsPrdIdBreakdownPost({
        path: { prd_id: prdId },
        body: payload,
      })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      breakdownResult.value = data
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      breaking.value = { ...breaking.value, [prdId]: false }
    }
  }

  return { items, total, loading, error, creating, breaking, breakdownResult, fetchPrds, createPrd, breakdown }
})
