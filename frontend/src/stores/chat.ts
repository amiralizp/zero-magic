import { defineStore } from 'pinia'
import { ref } from 'vue'
import { client } from '@/api/client'

export type ChatRole = 'user' | 'assistant'

export interface ChatProposal {
  id: string
  tool: string
  arguments: Record<string, unknown>
  summary: string
  token: string
  expires_at?: number
  status: 'pending' | 'confirming' | 'confirmed' | 'cancelled' | 'error'
  error?: string
  result?: unknown
}

export interface ChatMessage {
  id: string
  role: ChatRole | 'proposal'
  content: string
  proposal?: ChatProposal
}

function uid() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36)
}

function isCardMutationTool(tool: string) {
  return ['create_card', 'update_card', 'transition_card', 'set_assignee', 'add_comment', 'breakdown_prd'].includes(tool)
}

export const useChatStore = defineStore('chat', () => {
  const messages = ref<ChatMessage[]>([])
  const models = ref<string[]>([])
  const selectedModel = ref('')
  const loadingModels = ref(false)
  const sending = ref(false)
  const error = ref<string | null>(null)

  async function loadModels() {
    loadingModels.value = true
    error.value = null
    try {
      const { data, error: err } = await client.get({ url: '/api/v1/chat/models' })
      if (err || !data) {
        error.value = 'بارگذاری مدل‌ها ناموفق بود.'
        return
      }
      const payload = data as { models?: string[]; default?: string }
      const list = Array.isArray(payload.models) ? payload.models.filter((m): m is string => typeof m === 'string' && m.length > 0) : []
      models.value = list
      const def = typeof payload.default === 'string' ? payload.default : ''
      selectedModel.value = list.includes(def) ? def : (list[0] || '')
    } catch {
      error.value = 'خطا در ارتباط با سرور.'
    } finally {
      loadingModels.value = false
    }
  }

  function clear() {
    messages.value = []
    error.value = null
  }

  async function confirmProposal(messageId: string) {
    const msg = messages.value.find((m) => m.id === messageId)
    if (!msg?.proposal || msg.proposal.status !== 'pending') return { ok: false as const, changedCards: false }
    msg.proposal.status = 'confirming'
    try {
      const { data, error: err, response } = await client.post({
        url: '/api/v1/chat/confirm',
        body: { token: msg.proposal.token, arguments: msg.proposal.arguments },
        headers: { 'Content-Type': 'application/json' },
      })
      if (err || !response?.ok) {
        msg.proposal.status = 'error'
        const e: any = err
        msg.proposal.error = e?.error?.message || e?.message || 'تایید عملیات ناموفق بود.'
        return { ok: false as const, changedCards: false }
      }
      msg.proposal.status = 'confirmed'
      msg.proposal.result = data
      return { ok: true as const, changedCards: isCardMutationTool(msg.proposal.tool) }
    } catch {
      msg.proposal.status = 'error'
      msg.proposal.error = 'خطا در ارتباط با سرور.'
      return { ok: false as const, changedCards: false }
    }
  }

  function cancelProposal(messageId: string) {
    const msg = messages.value.find((m) => m.id === messageId)
    if (msg?.proposal && msg.proposal.status === 'pending') msg.proposal.status = 'cancelled'
  }

  async function send(content: string) {
    const text = content.trim()
    if (!text || sending.value) return
    if (!selectedModel.value || !models.value.includes(selectedModel.value)) {
      error.value = 'مدل گفت‌وگو در دسترس نیست. لطفا فهرست مدل‌ها را دوباره بارگذاری کنید.'
      return
    }
    error.value = null
    messages.value.push({ id: uid(), role: 'user', content: text })

    const assistant: ChatMessage = { id: uid(), role: 'assistant', content: '' }
    messages.value.push(assistant)
    sending.value = true
    try {
      const history = messages.value
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .map((m) => ({ role: m.role, content: m.content }))
      const { data, error: err, response } = await client.post({
        url: '/api/v1/chat/completions',
        body: {
          messages: history,
          model: selectedModel.value,
          temperature: 0.7,
          max_tokens: 2048,
        },
        headers: { 'Content-Type': 'application/json' },
        parseAs: 'stream',
      })

      if (err || !response?.ok || !data) {
        const e: any = err
        assistant.content = e?.error?.message || 'خطا در دریافت پاسخ دستیار.'
        return
      }

      const reader = (data as ReadableStream<Uint8Array>).getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const raw = line.slice(6).trim()
          if (!raw || raw === '[DONE]') continue
          try {
            const parsed = JSON.parse(raw)
            if (parsed.error) {
              assistant.content += `\n[خطا] ${String(parsed.error)}`
              continue
            }
            if (parsed.gantry_proposal) {
              const p = parsed.gantry_proposal
              messages.value.push({
                id: uid(),
                role: 'proposal',
                content: '',
                proposal: {
                  id: String(p.id || ''),
                  tool: String(p.tool || ''),
                  arguments: (p.arguments || {}) as Record<string, unknown>,
                  summary: String(p.summary || ''),
                  token: String(p.token || ''),
                  expires_at: p.expires_at,
                  status: 'pending',
                },
              })
              continue
            }
            const delta = parsed.choices?.[0]?.delta?.content
            if (typeof delta === 'string' && delta) assistant.content += delta
          } catch {
            // ignore malformed SSE frame
          }
        }
      }
    } catch {
      if (!assistant.content) assistant.content = 'خطا در ارتباط با دستیار.'
    } finally {
      sending.value = false
    }
  }

  return { messages, models, selectedModel, loadingModels, sending, error, loadModels, clear, send, confirmProposal, cancelProposal }
})
