<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useToast } from 'primevue/usetoast'
import Button from 'primevue/button'
import Drawer from 'primevue/drawer'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import { useChatStore, type ChatMessage } from '@/stores/chat'

const props = defineProps<{ visible: boolean }>()
const emit = defineEmits<{ 'update:visible': [value: boolean]; 'cards-changed': [] }>()

const chat = useChatStore()
const toast = useToast()
const draft = ref('')
const listEl = ref<HTMLElement | null>(null)

const modelOptions = computed(() => chat.models.map((m) => ({ label: m, value: m })))
const canSend = computed(() => !!chat.selectedModel && chat.models.includes(chat.selectedModel) && !chat.loadingModels && !chat.sending)

async function scrollBottom() {
  await nextTick()
  if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
}

watch(() => props.visible, async (v) => {
  if (v) {
    if (chat.models.length === 0) await chat.loadModels()
    await scrollBottom()
  }
})
watch(() => chat.messages.length, scrollBottom)
watch(() => chat.messages.map((m) => m.content).join('\n').length, scrollBottom)

async function send() {
  const text = draft.value.trim()
  if (!text || chat.sending) return
  draft.value = ''
  await chat.send(text)
  await scrollBottom()
}

async function onConfirm(msg: ChatMessage) {
  const result = await chat.confirmProposal(msg.id)
  if (result.ok) {
    toast.add({ severity: 'success', summary: 'عملیات انجام شد', detail: 'درخواست دستیار با موفقیت اجرا شد.', life: 3000 })
    if (result.changedCards) emit('cards-changed')
  } else {
    toast.add({ severity: 'error', summary: 'خطا', detail: msg.proposal?.error || 'تایید عملیات ناموفق بود.', life: 4000 })
  }
}

function onCancel(msg: ChatMessage) {
  chat.cancelProposal(msg.id)
}

function proposalStatusLabel(status?: string) {
  if (status === 'confirmed') return 'تایید شده'
  if (status === 'cancelled') return 'لغو شده'
  if (status === 'error') return 'ناموفق'
  if (status === 'confirming') return 'در حال اجرا'
  return 'نیازمند تایید'
}

function proposalStatusSeverity(status?: string) {
  if (status === 'confirmed') return 'success'
  if (status === 'cancelled') return 'secondary'
  if (status === 'error') return 'danger'
  if (status === 'confirming') return 'info'
  return 'warn'
}
</script>

<template>
  <Drawer :visible="visible" position="left" :modal="true" :dismissable="true" class="chat-drawer" :style="{ width: 'min(460px, 96vw)' }" @update:visible="(v:boolean) => emit('update:visible', v)">
    <template #header>
      <div class="flex items-center gap-2">
        <span class="pi pi-sparkles" style="color: var(--color-accent);" aria-hidden="true"></span>
        <span class="font-semibold">دستیار هوشمند</span>
      </div>
    </template>

    <div class="flex flex-col h-full min-h-0 gap-4">
      <div class="flex flex-col gap-2">
        <label class="text-sm" style="color: var(--color-text-muted);">مدل</label>
        <div class="flex gap-2">
          <Select v-model="chat.selectedModel" :options="modelOptions" option-label="label" option-value="value" placeholder="انتخاب مدل..." class="w-full" :loading="chat.loadingModels" />
          <Button icon="pi pi-refresh" severity="secondary" text aria-label="بارگذاری مدل‌ها" :loading="chat.loadingModels" @click="chat.loadModels" />
        </div>
        <Message v-if="chat.error" severity="error" :closable="false">{{ chat.error }}</Message>
        <Message v-else-if="!chat.loadingModels && chat.models.length === 0" severity="warn" :closable="false">هیچ مدلی در دسترس نیست. پس از بارگذاری فهرست مدل‌ها می‌توانید پیام ارسال کنید.</Message>
      </div>

      <div ref="listEl" class="flex-1 min-h-0 overflow-auto pe-1 flex flex-col gap-3" style="scroll-behavior: smooth;">
        <div v-if="chat.messages.length === 0" class="p-4 rounded-xl border text-sm leading-7" style="background: var(--surface-muted); border-color: var(--color-border); color: var(--color-text-muted);">
          از دستیار بپرسید: «وضعیت برد را خلاصه کن»، «یک کارت برای ... بساز»، یا «کارت ۱۲ در چه مرحله‌ای است؟» عملیات تغییردهنده فقط پس از تایید شما اجرا می‌شود.
        </div>

        <div v-for="msg in chat.messages" :key="msg.id" class="flex" :class="msg.role === 'user' ? 'justify-start' : 'justify-end'">
          <div v-if="msg.role !== 'proposal'" class="max-w-[92%] rounded-2xl px-4 py-3 border" :style="msg.role === 'user' ? 'background: var(--color-accent-soft); border-color: var(--color-border);' : 'background: var(--surface-card); border-color: var(--color-border);'">
            <div class="text-xs mb-1" style="color: var(--color-text-muted);">{{ msg.role === 'user' ? 'شما' : 'دستیار' }}</div>
            <div class="text-sm leading-7 whitespace-pre-wrap break-words">{{ msg.content }}<span v-if="chat.sending && msg.role === 'assistant' && msg === chat.messages[chat.messages.length - 1]" class="inline-block ms-1" style="color: var(--color-text-muted);">▍</span></div>
          </div>

          <div v-else class="max-w-[92%] rounded-2xl px-4 py-3 border w-full" style="background: var(--surface-card); border-color: var(--color-border);">
            <div class="flex items-center justify-between gap-2 mb-2">
              <div class="text-sm font-medium">پیشنهاد عملیات</div>
              <Tag :value="proposalStatusLabel(msg.proposal?.status)" :severity="proposalStatusSeverity(msg.proposal?.status)" />
            </div>
            <div class="text-sm mb-2">{{ msg.proposal?.summary || msg.proposal?.tool }}</div>
            <div class="text-xs mb-3" style="color: var(--color-text-muted);">ابزار: <span dir="ltr" class="font-mono">{{ msg.proposal?.tool }}</span></div>
            <pre class="text-xs p-3 rounded-lg overflow-auto m-0 mb-3" style="background: var(--surface-muted); color: var(--color-text); direction: ltr; text-align: left; white-space: pre-wrap;">{{ JSON.stringify(msg.proposal?.arguments || {}, null, 2) }}</pre>
            <Message v-if="msg.proposal?.error" severity="error" :closable="false" class="mb-3">{{ msg.proposal.error }}</Message>
            <div v-if="msg.proposal?.status === 'pending' || msg.proposal?.status === 'confirming'" class="flex gap-2 justify-end">
              <Button label="لغو" severity="secondary" text size="small" :disabled="msg.proposal?.status === 'confirming'" @click="onCancel(msg)" />
              <Button label="تایید و اجرا" size="small" icon="pi pi-check" :loading="msg.proposal?.status === 'confirming'" :disabled="msg.proposal?.status === 'confirming'" @click="onConfirm(msg)" />
            </div>
          </div>
        </div>
      </div>

      <form class="flex flex-col gap-2 pt-2 border-t" style="border-color: var(--color-border);" @submit.prevent="send">
        <Textarea v-model="draft" rows="3" auto-resize class="w-full" placeholder="پیام خود را بنویسید..." :disabled="chat.sending || !chat.selectedModel || chat.models.length === 0" @keydown.enter.exact.prevent="send" />
        <div class="flex items-center justify-between gap-2">
          <Button label="پاک کردن گفتگو" severity="secondary" text size="small" :disabled="chat.sending || chat.messages.length === 0" @click="chat.clear()" />
          <Button type="submit" label="ارسال" icon="pi pi-send" :loading="chat.sending" :disabled="!canSend || !draft.trim()" />
        </div>
      </form>
    </div>
  </Drawer>
</template>
