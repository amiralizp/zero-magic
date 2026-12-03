<script setup lang="ts">
withDefaults(defineProps<{ size?: number; label?: string }>(), {
  size: 40,
  label: 'Gantry',
})
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 64 64"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    role="img"
    :aria-label="label"
  >
    <defs>
      <linearGradient id="gantry-mark" x1="10" y1="8" x2="54" y2="56" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="var(--color-accent)" />
        <stop offset="1" stop-color="var(--stage-checks)" />
      </linearGradient>
    </defs>
    <rect x="6" y="6" width="52" height="52" rx="16" fill="url(#gantry-mark)" />
    <path d="M20 20H44" stroke="var(--color-accent-contrast)" stroke-width="4" stroke-linecap="round" />
    <path d="M20 44H36" stroke="var(--color-accent-contrast)" stroke-width="4" stroke-linecap="round" />
    <path d="M24 20V44" stroke="var(--color-accent-contrast)" stroke-width="4" stroke-linecap="round" />
    <path d="M40 20V36" stroke="var(--color-accent-contrast)" stroke-width="4" stroke-linecap="round" />
    <circle cx="44" cy="44" r="4.5" fill="var(--stage-building)" />
  </svg>
</template>
