# Frontend Design Tokens (S26)

This document defines the visual tokens and layout rules for the Vue 3 frontend in `frontend/`. PrimeVue is themed from these tokens; components must not invent ad-hoc visual values.

## Direction and locale

- Default document direction: `dir="rtl"` on `<html>` (Persian-first UI).
- Set `lang="fa"` on `<html>`; use `lang="en"` on specific elements that are English-only when needed.
- Use logical CSS properties only in components: `margin-inline-start/end`, `padding-inline-start/end`, `inset-inline-start/end`, `border-inline-start/end`, `text-align: start/end`. Never use `left`/`right` or `ms-`/`me-` physical assumptions in custom CSS; prefer Tailwind logical utilities (`ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start`, `text-end`).

## Typography

- Primary font: `Vazirmatn`, with system sans-serif fallback.
- Font stack: `"Vazirmatn", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", "Apple Color Emoji", "Segoe UI Emoji", sans-serif`
- Base size: `16px`; line height: `1.5` for body, `1.25` for headings.
- Weight scale: 400 (body), 500 (labels), 600 (headings/buttons), 700 (emphasis, sparingly).

## Color tokens

Accent is a calm teal/green that works on light backgrounds and does not rely on red/green only for meaning.

| Token | Value | Use |
|---|---|---|
| `--color-bg` | `#F7F8F6` | App background |
| `--color-surface` | `#FFFFFF` | Cards/panels |
| `--color-surface-muted` | `#EEF2EE` | Muted surfaces, skeleton base |
| `--color-border` | `#D7DDD8` | Borders/dividers |
| `--color-text` | `#1C2420` | Primary text |
| `--color-text-muted` | `#5B6761` | Secondary text |
| `--color-accent` | `#1F7A5A` | Primary actions, focus, active states |
| `--color-accent-contrast` | `#FFFFFF` | Text on accent |
| `--color-accent-soft` | `#E6F2ED` | Soft accent backgrounds |
| `--color-danger` | `#B42318` | Errors/destructive |
| `--color-warning` | `#B54708` | Warnings |
| `--color-success` | `#1F7A5A` | Success (paired with icon/text) |

Rules:
- Components must not use raw hex colors; use CSS variables/tokens or PrimeVue theme tokens mapped from these values.
- Status meaning must not be color-only; pair with text/icon.

## Radius

| Token | Value | Use |
|---|---|---|
| `--radius-sm` | `6px` | Inputs, tags |
| `--radius-md` | `10px` | Buttons, cards |
| `--radius-lg` | `14px` | Panels, dialogs |

## Spacing

4px base grid.

| Token | Value |
|---|---|
| `--space-1` | `4px` |
| `--space-2` | `8px` |
| `--space-3` | `12px` |
| `--space-4` | `16px` |
| `--space-5` | `24px` |
| `--space-6` | `32px` |
| `--space-8` | `48px` |

## Component rules

- PrimeVue 4 components only: `Select`, `DatePicker`, `Dialog`, `Toast`, `Skeleton`, `Message`, `Button`, `Card`, `Tag`. Do not use old v3 `Dropdown`/`Calendar`.
- Every view/list implements four states: loading (`Skeleton`), empty, error (`Message`), data.
- Disable submit buttons while saving (`:loading` and/or `:disabled`).
- Never use `v-html` on user-provided text.
- Server 409 rejections are shown via PrimeVue `Toast`.
- JWT is kept in memory only (Pinia store), never `localStorage`.
