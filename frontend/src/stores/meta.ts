import { defineStore } from 'pinia'
import { ref } from 'vue'
import { metaApiV1MetaGet } from '@/client/sdk.gen'

export type MetaResponse = Record<string, unknown>

export const useMetaStore = defineStore('meta', () => {
  const data = ref<MetaResponse | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function fetchMeta() {
    loading.value = true
    error.value = null
    try {
      const { data: res, error: err } = await metaApiV1MetaGet()
      if (err || !res) {
        error.value = 'بارگذاری اطلاعات سیستم ناموفق بود.'
        data.value = null
        return
      }
      data.value = res as MetaResponse
    } catch {
      error.value = 'خطا در ارتباط با سرور.'
      data.value = null
    } finally {
      loading.value = false
    }
  }

  return { data, loading, error, fetchMeta }
})
