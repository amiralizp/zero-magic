import { defineStore } from 'pinia'
import { ref } from 'vue'
import { actorsApiV1ActorsGet } from '@/client/sdk.gen'
import type { Actor } from '@/client/types.gen'

export const useActorsStore = defineStore('actors', () => {
  const items = ref<Actor[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function fetchActors() {
    if (items.value.length > 0) return
    loading.value = true
    error.value = null
    try {
      const { data, error: err } = await actorsApiV1ActorsGet()
      if (err || !data) {
        error.value = 'بارگذاری کاربران ناموفق بود.'
        items.value = []
        return
      }
      items.value = data.items
    } catch {
      error.value = 'خطا در ارتباط با سرور.'
      items.value = []
    } finally {
      loading.value = false
    }
  }

  return { items, loading, error, fetchActors }
})
