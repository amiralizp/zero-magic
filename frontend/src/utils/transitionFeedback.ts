import type { Actor, CardRead, Stage } from '@/client/types.gen'

export interface TransitionFeedback {
  title: string
  detail: string
}

const STAGE_LABEL: Record<Stage, string> = {
  spec: 'مشخصات',
  ready: 'آماده',
  building: 'در حال ساخت',
  checks: 'بررسی',
  validation: 'اعتبارسنجی',
  done: 'انجام‌شده',
}

export function stageLabel(stage: Stage): string {
  return STAGE_LABEL[stage]
}

export function explainTransitionBlock(input: {
  actor?: Pick<Actor, 'id' | 'role'> | null
  card?: Pick<CardRead, 'stage'> & { assigneeId?: string | null; builtBy?: string | null } | null
  target?: Stage | null
  errorCode?: string | null
  errorMessage?: string | null
}): TransitionFeedback | null {
  const { actor, card, target, errorCode, errorMessage } = input

  if (errorCode === 'self_validation_blocked' || (errorMessage || '').includes('cannot be the one that validates')) {
    return {
      title: 'اعتبارسنجی توسط سازنده مجاز نیست',
      detail: 'سازنده این کارت نمی‌تواند خودش آن را تایید کند. با حساب یک تاییدکننده دیگر وارد شوید یا کارت را برای بررسی شخص دیگری بگذارید.',
    }
  }
  if (errorCode === 'agent_not_allowed') {
    if (target === 'done') {
      return {
        title: 'نماینده نمی‌تواند کارت را انجام‌شده کند',
        detail: 'انتقال به «انجام‌شده» فقط توسط کاربر انسانی انجام می‌شود. از یک حساب انسانی برای تایید نهایی استفاده کنید.',
      }
    }
    return {
      title: 'این انتقال برای نماینده مجاز نیست',
      detail: 'این جابه‌جایی مرحله فقط توسط کاربر انسانی قابل انجام است. با حساب انسانی وارد شوید یا انتقال مجاز دیگری را انتخاب کنید.',
    }
  }
  if (errorCode === 'not_assignee') {
    return {
      title: 'کارت به شما اختصاص ندارد',
      detail: 'نماینده فقط می‌تواند روی کارت اختصاص‌یافته به خودش کار کند. ابتدا کارت را به نماینده مناسب اختصاص دهید.',
    }
  }
  if (errorCode === 'illegal_transition') {
    return {
      title: 'انتقال مرحله مجاز نیست',
      detail: 'این جابه‌جایی با قوانین جریان کار هم‌خوانی ندارد. فقط مراحل مجاز بعدی/قبلی را انتخاب کنید.',
    }
  }
  if (errorCode === 'card_closed') {
    return {
      title: 'کارت بسته شده است',
      detail: 'کارت انجام‌شده قابل تغییر مسئول نیست. در صورت نیاز، کارت جدیدی ایجاد کنید.',
    }
  }

  if (actor && card && target) {
    if (actor.role === 'agent' && target === 'done') {
      return {
        title: 'نماینده نمی‌تواند کارت را انجام‌شده کند',
        detail: 'انتقال به «انجام‌شده» فقط توسط کاربر انسانی انجام می‌شود.',
      }
    }
    if (actor.role === 'agent' && card.assigneeId && card.assigneeId !== actor.id) {
      return {
        title: 'کارت به شما اختصاص ندارد',
        detail: 'این کارت به نماینده دیگری اختصاص دارد؛ ابتدا مسئولیت را اصلاح کنید.',
      }
    }
    if (target === 'done' && card.builtBy && card.builtBy === actor.id) {
      return {
        title: 'اعتبارسنجی توسط سازنده مجاز نیست',
        detail: 'شما سازنده این کارت هستید و نمی‌توانید خودتان آن را به «انجام‌شده» ببرید. با حساب تاییدکننده دیگر وارد شوید.',
      }
    }
  }

  if (errorMessage) {
    return { title: 'انتقال انجام نشد', detail: errorMessage }
  }
  return null
}
