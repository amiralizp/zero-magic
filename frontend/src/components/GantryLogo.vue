<script setup lang="ts">
withDefaults(defineProps<{ size?: number; label?: string }>(), {
  size: 40,
  label: 'Gantry',
})

const uid = `gantry-${Math.random().toString(36).slice(2, 9)}`
const beamGradId = `${uid}-beam`
const sparkGradId = `${uid}-spark`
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
    class="gantry-logo"
  >
    <defs>
      <linearGradient :id="beamGradId" x1="12" y1="14" x2="52" y2="46" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="var(--brand-mark-start, var(--color-accent))" />
        <stop offset="1" stop-color="var(--brand-mark-end, #2DD4BF)" />
      </linearGradient>
      <linearGradient :id="sparkGradId" x1="26" y1="28" x2="38" y2="42" gradientUnits="userSpaceOnUse">
        <stop offset="0" stop-color="var(--brand-mark-end, #2DD4BF)" />
        <stop offset="1" stop-color="var(--brand-mark-start, var(--color-accent))" />
      </linearGradient>
    </defs>

    <!-- Vertical rails: the gantry structure -->
    <path d="M18 14 L18 50" :stroke="'var(--brand-mark-frame, currentColor)'" stroke-width="3.4" stroke-linecap="round" />
    <path d="M46 14 L46 50" :stroke="'var(--brand-mark-frame, currentColor)'" stroke-width="3.4" stroke-linecap="round" />

    <!-- Rail feet -->
    <path d="M13.5 50 L22.5 50" :stroke="'var(--brand-mark-frame, currentColor)'" stroke-width="3.2" stroke-linecap="round" />
    <path d="M41.5 50 L50.5 50" :stroke="'var(--brand-mark-frame, currentColor)'" stroke-width="3.2" stroke-linecap="round" />

    <!-- Overhead beam -->
    <path d="M12 16 L52 16" :stroke="`url(#${beamGradId})`" stroke-width="4.2" stroke-linecap="round" />

    <!-- Guided rail under beam -->
    <path d="M21 28 L43 28" stroke="var(--brand-mark-rail, var(--color-text-muted))" stroke-width="2.4" stroke-linecap="round" opacity="0.9" />

    <!-- Hanger / control line -->
    <path d="M32 16 L32 27" stroke="var(--brand-mark-start, var(--color-accent))" stroke-width="2.4" stroke-linecap="round" />

    <!-- Carrier body (guided node) -->
    <rect x="25.5" y="27.5" width="13" height="12" rx="4" fill="var(--brand-mark-node-fill, var(--color-accent-soft))" stroke="var(--brand-mark-start, var(--color-accent))" stroke-width="2" />

    <!-- Spark / agent core -->
    <circle cx="32" cy="33.5" r="3.1" :fill="`url(#${sparkGradId})`" />
    <circle cx="32" cy="33.5" r="6.2" stroke="var(--brand-mark-end, #2DD4BF)" stroke-opacity="0.28" stroke-width="1.3" />

    <!-- Subtle control baseline -->
    <path d="M22 39.5 L42 39.5" stroke="var(--brand-mark-frame, currentColor)" stroke-width="1.4" stroke-linecap="round" opacity="0.28" />
  </svg>
</template>
