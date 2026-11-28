import { defineStore } from 'pinia'
import { ref } from 'vue'
import { listCommentsApiV1CardsCardIdCommentsGet, addCommentApiV1CardsCardIdCommentsPost } from '@/client/sdk.gen'
import type { CommentRead } from '@/client/types.gen'

export const useCommentsStore = defineStore('comments', () => {
  const items = ref<CommentRead[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const saving = ref(false)

  async function fetchComments(cardId: string) {
    loading.value = true
    error.value = null
    try {
      const { data, error: err } = await listCommentsApiV1CardsCardIdCommentsGet({
        path: { card_id: cardId },
      })
      if (err || !data) {
        error.value = 'بارگذاری دیدگاه‌ها ناموفق بود.'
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

  async function addComment(cardId: string, body: string) {
    saving.value = true
    try {
      const { data, error: err, response } = await addCommentApiV1CardsCardIdCommentsPost({
        path: { card_id: cardId },
        body: { body },
      })
      if (err || !data) return { ok: false as const, status: response?.status ?? 0, error: err }
      items.value = [...items.value, data]
      return { ok: true as const, data }
    } catch {
      return { ok: false as const, status: 0, error: null }
    } finally {
      saving.value = false
    }
  }

  function clear() {
    items.value = []
    error.value = null
  }

  return { items, loading, error, saving, fetchComments, addComment, clear }
})
