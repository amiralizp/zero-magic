# Frontend Design Tokens (S26, updated S29)

This document defines the visual tokens and layout rules for the Vue 3 frontend in `frontend/`. PrimeVue is themed from these tokens; components must not invent ad-hoc visual values.

## Direction and locale

- Default document direction: `dir="rtl"` on `<html>` (Persian-first UI).
- Set `lang="fa"` on `<html>`; use `lang="en"` on specific elements that are English-only when needed.
- Use logical CSS properties only in components: `margin-inline-start/end`, `padding-inline-start/end`, `inset-inline-start/end`, `border-inline-start/end`, `text-align: start/end`. Never use `left`/`right` or physical directional utilities in custom CSS; prefer Tailwind logical utilities (`ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start`, `text-end`).

## Typography

- Primary font: `Vazirmatn` (variable), with system sans-serif fallback.
- Font stack: `"Vazirmatn Variable", "Vazirmatn", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif`
- Base size: `16px`; line height: `1.5` for body, `1.25` for headings.
- Weight scale: 400 (body), 500 (labels), 600 (headings/buttons), 700 (emphasis, sparingly).

## Themes

The app supports three persisted themes via `data-theme` on `<html>` (`light`, `dark`, `reading`) and `.dark` class for PrimeVue dark mode sync:
- **Light (????):** clean crisp light surfaces.
- **Dark (?????):** deep charcoal/slate surfaces with comfortable high-contrast text.
- **Reading (???? ??????):** warm sepia/paper-toned surfaces with soft warm-charcoal ink for low eye strain.

## Semantic color tokens

Primary accent is a deep indigo/violet used calmly; stage accents are subtle and always paired with text labels. Token values change per theme in `frontend/src/style.css`.

| Token | Value | Use |
|---|---|---|
| `--surface-canvas` | `#F4F6FA` | App canvas/background |
| `--surface-card` | `#FFFFFF` | Elevated cards/panels |
| `--surface-muted` | `#EEF2F7` | Muted surfaces, skeleton/empty areas |
| `--surface-overlay` | `rgba(255,255,255,0.72)` | Glass/blur overlays |
| `--color-bg` | `var(--surface-canvas)` | Backward-compatible alias |
| `--color-surface` | `var(--surface-card)` | Backward-compatible alias |
| `--color-surface-muted` | `var(--surface-muted)` | Backward-compatible alias |
| `--color-border` | `#DCE3EC` | Borders/dividers |
| `--color-text` | `#182230` | Primary text |
| `--color-text-muted` | `#5E6B7A` | Secondary text |
| `--color-accent` | `#4F46E5` | Primary actions, focus, active states |
| `--color-accent-contrast` | `#FFFFFF` | Text on accent |
| `--color-accent-soft` | `#EEF2FF` | Soft accent backgrounds |
| `--color-danger` | `#C2413B` | Errors/destructive |
| `--color-warning` | `#B45309` | Warnings/blocked transitions |
| `--color-success` | `#16794C` | Success (paired with icon/text) |

## Stage accent tokens

Each Kanban stage has a subtle accent and soft background. Use for column strips/badges only; never as the only meaning carrier.

| Stage | Accent | Soft |
|---|---|---|
| `spec` (Backlog/??????) | `--stage-spec: #64748B` | `--stage-spec-soft: #F1F5F9` |
| `ready` (Ready/?????) | `--stage-ready: #0284C7` | `--stage-ready-soft: #E0F2FE` |
| `building` (In Progress/?? ??? ????) | `--stage-building: #D97706` | `--stage-building-soft: #FEF3C7` |
| `checks` (Review/?????) | `--stage-checks: #7C3AED` | `--stage-checks-soft: #EDE9FE` |
| `validation` (Validation/??????????) | `--stage-validation: #7C3AED` | `--stage-validation-soft: #EDE9FE` |
| `done` (Done/?????????) | `--stage-done: #059669` | `--stage-done-soft: #D1FAE5` |

## Elevation

| Token | Use |
|---|---|
| `--shadow-card` | Resting cards/panels |
| `--shadow-card-hover` | Hovered interactive cards |

## Radius

| Token | Value | Use |
|---|---|---|
| `--radius-sm` | `8px` | Inputs, tags |
| `--radius-md` | `12px` | Buttons, cards |
| `--radius-lg` | `16px` | Panels, dialogs |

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

- PrimeVue 4 components only: `Select`, `DatePicker`, `Dialog`, `Drawer`, `Toast`, `Skeleton`, `Message`, `Button`, `Card`, `Tag`, `Textarea`, `InputText`, `Avatar`. Do not use old v3 `Dropdown`/`Calendar`/`Sidebar`.
- Every view/list implements four states: loading (`Skeleton`), empty, error (`Message`), data.
- Disable submit buttons while saving (`:loading` and/or `:disabled`).
- Never use `v-html` on user-provided or LLM-provided text. Render assistant markdown safely (no raw HTML injection).
- Server 409 rejections are shown via PrimeVue `Toast` and, where relevant, an inline Persian explanation of why the action is blocked and what to do next.
- JWT is kept in memory only (Pinia store), never `localStorage`.
- No hand-written `fetch()` outside the API client; use the generated OpenAPI client or the configured `client` instance.
