# Live Demo Runbook (6 Acts, 0-to-100)

Use this for a live professor/client demo. Keep it calm and simple. If something breaks, switch to fallback (end of file) without apologizing too much.

## Pre-flight Checklist (before presenting)

### A. Safety / hygiene (must)
- Do **not** open or screen-share `.env`, `gantry-credentials.txt`, `رمز دیتابیس.txt`, browser password manager, or terminal history containing secrets.
- Close unrelated tabs/windows. Use a clean browser window.
- If using DBeaver, pre-open only the local demo connection and `docs/demo_queries.sql`.

### B. Start app (local)
- Preferred (Windows): run `start-gantry.bat` (uses `scripts/start-gantry.ps1`).
- What script does: checks `.venv`/npm, installs frontend deps if missing, loads `.env` (no output), runs `alembic upgrade head` when `DATABASE_URL` is set, starts backend/frontend.
- URLs:
  - Frontend: `http://127.0.0.1:5173`
  - Backend health: `http://127.0.0.1:8000/api/v1/health`
  - Docs (non-production): `http://127.0.0.1:8000/docs`

### C. Quick confidence check (2 minutes)
- `cd zero-magic` then `.\.venv\Scripts\python.exe -m pytest -q` (if time allows) OR mention last verified result.
- Open health endpoint and confirm `status: ok`.
- Confirm you can log in with a demo human account (development/local only).

### D. Presenter setup
- Open tabs in order: Frontend board, `/chat` (or chat drawer), DBeaver, GitHub Actions page/repo.
- Keep `README.md` and `docs/architecture.md` ready for quick proof.

## Act-by-Act Live Script

## Act 1 — Problem & Value `[ایستگاه 1 از 6]`
**What to say (چه بگوییم):**
- "گنتری یک سیستم مدیریت اجرای کار با کمک Agent است، ولی کنترل نهایی با انسان می‌ماند."
- "هدف این بوده که کارها فقط 'انجام شد' ثبت نشوند، بلکه از مسیر مشخص و قابل ممیزی عبور کنند."

**Why we built it this way (چرا این‌طور ساختیم):**
- بدون workflow و RBAC، Agent می‌تواند سریع حرکت کند ولی کیفیت/مسئولیت‌پذیری از دست می‌رود.

**Presenter cue (نشانه اجرا):**
- Show `README.md` (workflow line: Spec -> Ready -> Building -> Checks -> Validation -> Done).

Pause + ask: "ادامه بدم به دمو‌ی زنده؟"

## Act 2 — Live Product Walkthrough `[ایستگاه 2 از 6]`
**What to say:**
- "این UI با Vue 3 و PrimeVue ساخته شده، RTL و فارسی است و سه تم دارد."
- "نقش‌ها متفاوت‌اند: انسان می‌تواند تعریف/تایید کند، Agent در محدوده مجاز اجرا می‌کند."

**Why we built it this way:**
- رابط کاربری باید برای استفاده واقعی فارسی/RTL راحت باشد؛ در عین حال قوانین نقش‌ها در UI فقط نمایش داده نمی‌شود، در بک‌اند enforce می‌شود.

**Presenter cue:**
- Login as a human demo user.
- Show board columns and a card details drawer.
- Show Rules/PRD panel and theme switch.
- Show one transition and one comment (safe demo data).

Pause + ask: "می‌خواید بخش AI Chat و تأیید انسان را هم همین‌جا نشان بدم؟"

## Act 3 — AI PRD Breakdown + Chat Confirmation `[ایستگاه 3 از 6]`
**What to say:**
- "از PRD می‌توانیم کارت‌های پیشنهادی بسازیم؛ این کار سرعت می‌دهد ولی خروجی هنوز وارد چرخه کنترل‌شده می‌شود."
- "در چت، وقتی Agent پیشنهاد عمل نوشتنی می‌دهد، سیستم آن را مستقیم اجرا نمی‌کند؛ یک پیشنهاد امضاشده می‌سازد و فقط بعد از تایید انسان اجرا می‌شود."

**Why we built it this way:**
- این طراحی جلوی prompt injection / اجرای ناخواسته را می‌گیرد و Intent انسان را صریح ثبت می‌کند.

**Presenter cue:**
- Open PRD panel: create/select PRD and run breakdown (or show previously generated cards).
- Open `/chat`: send a request that creates a proposal (e.g., card action) and show confirmation step.
- If needed, show code proof: `app/services/chat_proposals.py`, `app/api/chat.py`.

Pause + ask: "ادامه بدم به معماری فنی و دلیل انتخاب‌ها؟"

## Act 4 — Architecture & Engineering Decisions `[ایستگاه 4 از 6]`
**What to say:**
- "معماری لایه‌ای است: API، Schema، Service، Repository، Model/Migration. هر لایه مسئولیت مشخص دارد."
- "برای اجراهای Agent یک runner جدا داریم که در git worktree ایزوله کار می‌کند و فقط در صورت موفقیت کارت را جلو می‌برد."

**Why we built it this way:**
- جداسازی لایه‌ها نگهداری و تست را ساده می‌کند؛ runner ایزوله باعث نمی‌شود workspace اصلی خراب شود.

**Presenter cue:**
- Show `app/api/`, `app/services/`, `app/repositories/`, `app/worker/runner.py`.
- Mention repository pattern: memory for tests, PostgreSQL for real persistence.

Pause + ask: "بریم سراغ دیتابیس و کوئری‌های زنده در DBeaver؟"

## Act 5 — Database & Audit Proof (DBeaver) `[ایستگاه 5 از 6]`
**What to say:**
- "دیتابیس PostgreSQL است و تغییرات schema با Alembic مدیریت می‌شود."
- "برای ارائه، کوئری‌های آماده داریم که وضعیت برد، بار کاری، پیشرفت PRD، کامنت‌ها، audit trail و سلامت schema را نشان می‌دهند."

**Why we built it this way:**
- DB constraints/indexes فقط به اپ تکیه نمی‌کنند؛ داده و گزارش‌پذیری قابل دفاع می‌شود.

**Presenter cue:**
- Open DBeaver: show ERD (tables/relations).
- Run `docs/demo_queries.sql` queries 1-8 one by one (or selected highlights: 1,2,3,5,6,8).
- Mention no secrets shown; use local connection only.

Pause + ask: "در بخش آخر امنیت، تست‌ها و CI را جمع‌بندی کنم؟"

## Act 6 — Security, QA/CI, and Close `[ایستگاه 6 از 6]`
**What to say:**
- "کنترل‌های امنیتی کلیدی داریم: JWT + hash، RBAC، rate limit، sanitization، audit، CSP، و dependency audit."
- "کیفیت با تست‌های pytest و CI گیت‌هاب بررسی می‌شود (backend/frontend checks)."

**Why we built it this way:**
- این پروژه demo نیست فقط؛ برای توسعه واقعی باید قابل ردیابی، امن و قابل نگهداری باشد.

**Presenter cue:**
- Show `.github/workflows/ci.yml`.
- Show GitHub Actions latest green run (or local `pytest -q` result already verified).
- Close with: "کنترل انسان + معماری لایه‌ای + شواهد دیتابیس/امنیت/CI = سیستم قابل دفاع."

Final question: "می‌خواید نسخه ۵ دقیقه‌ای جمع‌بندی کنم یا بریم سراغ سوال‌های سخت استاد/کلاینت؟"

## Safe Fallback Plan (if live demo fails)

| Problem | What to do/say | Proof to show instead |
|---|---|---|
| Frontend won't start | "محیط لوکال اجرا نشد، ولی من جریان را با شواهد کد/تست نشان می‌دهم." | `README.md`, `frontend/src/views/BoardView.vue`, screenshots/structure, tests. |
| DB/DBeaver unavailable | "اتصال زنده DB در دسترس نیست؛ کوئری‌ها و schema آماده و قابل اجرا هستند." | `docs/demo_queries.sql`, `migrations/versions/`, `app/models/tables.py`. |
| Chat provider/API key unavailable | "اتصال مدل بیرونی قطع است؛ مکانیزم امن proposal/confirm داخل سیستم مستقل از متن مدل است." | `app/services/chat_proposals.py`, `app/api/chat.py`, tests. |
| GitHub Actions page not loading | "CI لوکال/تعریف workflow را نشان می‌دهم." | `.github/workflows/ci.yml`, local `pytest -q` and frontend build/audit outputs. |
| A command fails unexpectedly | Do not debug live. State impact calmly and switch to evidence. | Relevant test file + code path + architecture doc. |

## Notes for Presenter
- Keep demo data generic and clean.
- Never paste secrets or open secret files.
- Prefer showing outcomes over long terminal output.
