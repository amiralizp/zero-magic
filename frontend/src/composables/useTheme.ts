import { ref, watchEffect } from 'vue'

export type ThemeMode = 'light' | 'dark' | 'reading'

const STORAGE_KEY = 'gantry-theme'
const modes: ThemeMode[] = ['light', 'dark', 'reading']

function normalize(value: string | null): ThemeMode {
  return modes.includes(value as ThemeMode) ? (value as ThemeMode) : 'light'
}

const theme = ref<ThemeMode>(normalize(typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null))

function applyTheme(value: ThemeMode) {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  root.setAttribute('data-theme', value)
  root.classList.toggle('dark', value === 'dark')
}

watchEffect(() => {
  applyTheme(theme.value)
  try { localStorage.setItem(STORAGE_KEY, theme.value) } catch { /* ignore */ }
})

export function useTheme() {
  function setTheme(value: ThemeMode) {
    theme.value = value
  }
  return { theme, setTheme, modes }
}
