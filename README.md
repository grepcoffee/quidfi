# Quidfi

A self-hosted personal finance platform built for households. Import bank statements, auto-categorize transactions with local AI, track budgets, detect subscriptions, and set savings goals — all running on your own infrastructure with no third-party data sharing.

---

## Table of Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Quick Start (Docker Compose)](#quick-start-docker-compose)
  - [Kubernetes Deployment](#kubernetes-deployment)
- [Usage Guide](#usage-guide)
  - [Creating Your Account](#creating-your-account)
  - [Adding Accounts](#adding-accounts)
  - [Importing Transactions](#importing-transactions)
  - [Categorizing Transactions](#categorizing-transactions)
  - [Managing Budgets](#managing-budgets)
  - [Subscription Detection](#subscription-detection)
  - [Savings Goals](#savings-goals)
  - [Transaction Rules](#transaction-rules)
  - [Reconciliation](#reconciliation)
- [Configuration](#configuration)
- [Architecture](#architecture)
- [Contributing](#contributing)
  - [Development Setup](#development-setup)
  - [Project Structure](#project-structure)
  - [Running Tests](#running-tests)
  - [Code Style](#code-style)
  - [Submitting Changes](#submitting-changes)
- [API Reference](#api-reference)
- [Deployment](#deployment)
- [License](#license)

---

## Features

- **CSV & PDF import** — Upload statements from any bank. Heuristic PDF parser with Ollama AI fallback for unrecognised formats.
- **Auto-categorization** — Three-tier pipeline: Redis payee cache → deterministic rules + history matching → local Ollama AI. Payee→category results are cached so Ollama is only called once per new payee.
- **Transaction rules** — Regex-based rules that automatically rename payees and assign categories at import time.
- **Transfer detection** — Automatically links matching debits and credits across accounts (e.g. credit card payments).
- **Budget tracking** — Set monthly spending limits per category; see actuals vs budget at a glance.
- **Subscription detection** — Analyses transaction history to identify recurring bills. Generates a 60-day cash-flow forecast. Dismiss false positives permanently.
- **Recurring income** — Separate tab for recurring deposits (salary, rent payments in, etc.).
- **Savings goals** — Target amounts with projected completion dates and visual progress bars.
- **Reconciliation** — Confirm cleared balances match your bank statements.
- **Import history & rollback** — Every import is tracked as a batch. Roll back any batch in one click to remove all its transactions.
- **Multi-household** — Each account is fully isolated by household; built for couples and families.
- **Fully self-hosted** — Runs on Docker Compose for local dev or Kubernetes for production. No data ever leaves your infrastructure.

---

## Screenshots

> Add screenshots to `docs/screenshots/` and update the paths below.

### Dashboard
![Dashboard](docs/screenshots/dashboard.png)
*Spending alerts vs 90-day average, net worth, account balances, Quidfi Coach AI summary, and recent transactions.*

### Transactions
![Transactions](docs/screenshots/transactions.png)
*Full transaction ledger with search, account filter, category badges, and one-click categorization.*

### Subscriptions
![Subscriptions](docs/screenshots/subscriptions.png)
*Automatically detected recurring bills with frequency, monthly equivalent, next due date, and estimated monthly cost.*

### Budget
![Budget](docs/screenshots/budget.png)
*Monthly budget per category with actuals vs limits.*

### Import
![Import](docs/screenshots/import.png)
*CSV and PDF bank statement import with column mapping, duplicate detection, and batch history.*

### Accounts
![Accounts](docs/screenshots/accounts.png)
*Account list with live balances, account types, and reconciliation.*

### Savings Goals
![Goals](docs/screenshots/goals.png)
*Savings goals with progress tracking and projected completion dates.*

### Categories
![Categories](docs/screenshots/categories.png)
*Category management with group hierarchy.*

### Settings / Rules
![Settings](docs/screenshots/settings.png)
*Regex-based transaction rules for automatic payee renaming and categorization.*

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TanStack Query 5, React Hook Form, Zod, Tailwind CSS 4, Lucide React |
| Build | Vite 8, TypeScript 6 |
| Backend | FastAPI 0.115, Python 3.12, Pydantic 2 |
| ORM | SQLAlchemy 2 (async) + Alembic |
| Database | PostgreSQL 16 |
| Cache / Sessions | Redis 7 |
| AI | Ollama (local LLM — default: `qwen2.5:7b`) |
| Auth | Argon2id password hashing, Redis-backed httpOnly cookie sessions |
| PDF parsing | pdfplumber + Ollama fallback |
| Container | Docker, Kubernetes |
| CI | GitHub Actions |

---

## Getting Started

### Prerequisites

- **Docker** and **Docker Compose** (for local dev)
- **kubectl** + a local cluster (Docker Desktop, Kind, or Minikube) for Kubernetes deployment
- **Node.js 22+** and **npm** (for frontend development)
- **Python 3.12+** and **uv** (for backend development)

### Quick Start (Docker Compose)

The fastest way to run Quidfi locally for development:

```bash
# 1. Clone the repo
git clone https://github.com/your-org/quidfi.git
cd quidfi

# 2. Copy and edit the environment file
cp .env.example .env
# Edit .env — at minimum set a SECRET_KEY

# 3. Start PostgreSQL and Redis
docker compose -f docker/docker-compose.yml up -d

# 4. Install backend dependencies
cd backend
pip install uv
uv sync --extra dev

# 5. Run database migrations
PYTHONPATH=src uv run alembic upgrade head

# 6. Start the backend
PYTHONPATH=src uv run uvicorn quidfi.main:app --reload --host 0.0.0.0 --port 8000

# 7. In a new terminal, start the frontend
cd ../frontend
npm ci
npm run dev
```

Open **http://localhost:5173** — the API docs are at **http://localhost:8000/api/docs**.

### Kubernetes Deployment

The `manage.sh` script handles building images, creating the namespace, applying manifests, and running migrations via init container.

```bash
# Docker Desktop K8s (simplest)
./scripts/manage.sh deploy --target docker-k8s

# Kind cluster
./scripts/manage.sh deploy --target kind

# Minikube
./scripts/manage.sh deploy --target minikube
```

After deploy, the app is available at **http://localhost:30080**.

**Updating after code changes:**

```bash
./scripts/manage.sh update --target docker-k8s
```

**Tearing down:**

```bash
# Remove deployments but keep data
./scripts/manage.sh destroy --target docker-k8s

# Remove everything including volumes
./scripts/manage.sh destroy --target docker-k8s --all
```

**With Cloudflare Tunnel** (for external access):

```bash
# First create the tunnel
cloudflared tunnel create quidfi
cloudflared tunnel route dns quidfi your-domain.com

# Deploy with tunnel
./scripts/manage.sh deploy --target docker-k8s --cloudflare --creds ~/.cloudflared/<TUNNEL_ID>.json
```

---

## Usage Guide

### Creating Your Account

Navigate to **http://localhost:30080** (or your configured URL). Click **Register** and create an account with your email and a strong password. Registration creates a new **household** — an isolated workspace for all your financial data.

> Each email address maps to exactly one household. If you want to share access with a partner, household-sharing is on the roadmap.

---

### Adding Accounts

Go to **Accounts → New Account**. Quidfi supports the following account types:

| Type | Description |
|---|---|
| `checking` | Standard bank current/checking account |
| `savings` | High-yield savings or money market |
| `credit_card` | Credit card (liability — positive charges = expenses) |
| `investment` | Brokerage or retirement account |
| `loan` | Personal loan or auto loan |
| `mortgage` | Home loan |
| `cash` | Physical cash |

Set the current balance when creating the account — this is used as the starting balance for reconciliation.

---

### Importing Transactions

Go to **Import** and upload a **CSV** or **PDF** bank statement.

**CSV Import:**

1. Upload the file — Quidfi auto-detects common column layouts (Date, Amount, Description/Payee, Memo).
2. If detection fails, use the column mapping dropdowns to manually assign columns.
3. Review the preview table — duplicate rows (already in the database for that account) are flagged automatically.
4. Click **Commit** to import. The import runs instantly and auto-categorization starts in the background.

**PDF Import:**

1. Upload the PDF — the heuristic parser extracts transactions from tables and structured text.
2. If the heuristic finds nothing, the PDF text is sent to Ollama for AI-assisted extraction.
3. Review and commit the same as CSV.

**Import History & Rollback:**

Switch to the **History** tab on the Import page. Every successful import is listed with its filename, date, and row count. Click **Roll back** on any batch to permanently delete all transactions from that import. This is useful if you imported the wrong file or the wrong date range.

---

### Categorizing Transactions

Categorization is automatic after every import and runs in three stages:

1. **Redis cache** — If Quidfi has seen this payee before (from any previous import), it assigns the category instantly without any AI call.
2. **Deterministic rules** — Regex-based transaction rules (see [Transaction Rules](#transaction-rules)) and historical payee matches are applied.
3. **Ollama AI** — Any remaining uncategorized transactions are sent to the local LLM. Results are cached in Redis for 30 days so the same payee is never sent to Ollama again.

**Manual categorization:**

Click any transaction row and select a category from the dropdown. Manual assignments are respected — they will never be overwritten by the auto-categorizer.

**Bulk re-categorization:**

Go to **Transactions** and click **Categorize All**. This re-runs the full pipeline on every uncategorized transaction.

**Reclassify a payee:**

Right-click a transaction → **Reclassify payee** to reassign all transactions from that payee to a new category in one action.

---

### Managing Budgets

Go to **Budget**. The budget view shows the current calendar month by default.

- Click any category row to set a monthly budget amount.
- The **Actual** column shows spending to date; the **Remaining** column shows budget − actual.
- Categories without a budget still appear so you can see uncategorized spending.

Budgets reset each month. Historical budget data is preserved.

---

### Subscription Detection

Go to **Subscriptions**. Quidfi analyses your transaction history to identify recurring charges.

**Tabs:**

- **Bills & Subscriptions** — Recurring expenses (streaming services, utilities, insurance, etc.). Shows average amount, monthly equivalent, and next expected charge date.
- **Recurring Income** — Recurring deposits (salary, freelance payments, rental income, etc.).
- **Upcoming** — 60-day cash-flow forecast listing every expected charge by date.
- **Hidden** — Payees you've dismissed. Click the restore button to bring them back.

**Dismissing a false positive:**

Click the **×** button on any subscription row to permanently hide it. Dismissed payees never appear in the detected list again unless restored from the Hidden tab.

**Drill-down:**

Click the chevron on any subscription row to expand it and see the individual transactions that triggered the detection.

---

### Savings Goals

Go to **Goals → New Goal**.

Each goal has:
- **Name** — What you're saving for
- **Target amount** — How much you need
- **Current amount** — How much is saved so far
- **Target date** (optional) — When you want to reach it
- **Color** — For visual grouping
- **Linked account** (optional) — Associates the goal with a specific savings account

The summary row at the top shows total saved across all goals, total target, and overall percentage. Projected completion dates are calculated from current progress and the target date.

---

### Transaction Rules

Go to **Settings → Rules**. Rules run automatically at import time (and can be manually applied via **Apply Rules** on the Transactions page).

Each rule can match on:
- **Payee regex** — Regular expression matched against the payee name (case-insensitive)
- **Amount range** — Min and/or max amount
- **Account** — Restrict to a specific account

Each rule can act on:
- **Rename payee** — Clean up messy bank descriptions (e.g. `AMZN\*AB12CD` → `Amazon`)
- **Assign category** — Automatically categorize the matched transaction

Rules are evaluated in **priority order** (lower number = higher priority). The first matching rule wins.

**Example rules:**

| Payee Regex | Action |
|---|---|
| `(?i)netflix` | Category: Entertainment / Streaming |
| `(?i)whole\s*foods` | Category: Groceries |
| `(?i)uber\s*eats\|doordash\|grubhub` | Category: Food & Dining / Delivery |
| `(?i)amzn\|amazon` | Rename → Amazon, Category: Shopping |

---

### Reconciliation

Go to **Accounts** and click **Reconcile** on any account.

Enter the **statement ending balance** from your bank statement. Quidfi shows the current calculated balance from your transactions. Mark transactions as cleared until the cleared balance matches the statement balance, then confirm the reconciliation.

Reconciliation is non-destructive — it just marks transactions as cleared and records the reconciled balance.

---

## Configuration

Copy `.env.example` to `.env` and set the following variables:

```bash
# Required
SECRET_KEY=your-random-secret-key-min-32-chars
POSTGRES_PASSWORD=changeme
DATABASE_URL=postgresql+asyncpg://quidfi:changeme@localhost:5432/quidfi
DATABASE_URL_SYNC=postgresql+psycopg2://quidfi:changeme@localhost:5432/quidfi
REDIS_URL=redis://:changeme@localhost:6379/0

# Environment
ENVIRONMENT=development   # development | production
ALLOWED_ORIGINS=http://localhost:5173

# AI (optional — used for PDF parsing and categorization)
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b

# Email (optional — used for password reset)
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
EMAIL_FROM=noreply@quidfi.local

# Session
SESSION_EXPIRE_SECONDS=2592000   # 30 days
SESSION_COOKIE_NAME=quidfi_session
SECURE_COOKIES=false             # Set true if running over HTTPS
```

**Choosing an Ollama model:**

Any instruction-tuned model that can output JSON works. The default `qwen2.5:7b` balances quality and speed on consumer hardware. Larger models (`qwen2.5:14b`, `llama3.1:8b`) produce better categorizations but are slower.

To pull a model:
```bash
# Inside the cluster
kubectl exec -n quidfi deployment/quidfi-ollama -- ollama pull qwen2.5:7b

# Or locally if Ollama is installed
ollama pull qwen2.5:7b
```

---

## Architecture

```
Browser
  │
  ▼
React SPA (Vite)
  │  TanStack Query for data fetching
  │  React Hook Form + Zod for forms
  │
  ▼
nginx (frontend container)
  │  Proxies /api/* to backend
  │
  ▼
FastAPI (backend container)
  │
  ├── Auth middleware (Redis session lookup)
  ├── API routers (accounts, transactions, import, ...)
  │
  ├── PostgreSQL ──── All persistent data
  │     └── Alembic migrations (auto-applied at startup)
  │
  ├── Redis ────────── Sessions + payee→category cache
  │
  └── Ollama ─────── Local LLM for PDF parsing + categorization
        └── Runs as a separate container with a persistent model volume
```

**Key design decisions:**

- **Household isolation** — Every table includes `household_id`. All repository queries are scoped by household. There is no shared data between households.
- **Money as Decimal** — All monetary values are stored as `NUMERIC(19,4)` in PostgreSQL and handled as Python `Decimal`. JSON serializes money as strings. Floating-point is never used for money.
- **Background categorization** — Categorization runs as a FastAPI `BackgroundTask` after each import commit. The response returns immediately; the AI processes in the background and updates the database.
- **Cache-first categorization** — The Redis payee cache is warmed from existing categorized transactions on every categorization run (`nx=True` protects manual assignments). This means Ollama is only ever called for genuinely new payees.

---

## Contributing

### Development Setup

**Backend:**

```bash
cd backend

# Install uv if you don't have it
pip install uv

# Install all dependencies including dev tools
uv sync --extra dev

# Set PYTHONPATH (required for all backend commands)
export PYTHONPATH=src

# Run migrations against a local DB
alembic upgrade head

# Start the dev server
uv run uvicorn quidfi.main:app --reload --port 8000
```

**Frontend:**

```bash
cd frontend
npm ci
npm run dev   # http://localhost:5173
```

**Docker Compose for dependencies only:**

```bash
# Start just PostgreSQL and Redis (no app containers)
docker compose -f docker/docker-compose.yml up -d
```

### Project Structure

```
quidfi/
├── backend/
│   ├── src/quidfi/
│   │   ├── api/          # FastAPI routers — one file per resource
│   │   ├── core/         # Config, security, sessions, logging
│   │   ├── db/           # SQLAlchemy models + session factory
│   │   ├── domain/       # Pure business logic (no DB, no HTTP)
│   │   │   ├── csv_parser.py
│   │   │   ├── pdf_parser.py
│   │   │   ├── ollama_parser.py
│   │   │   ├── deterministic_categorizer.py
│   │   │   ├── transaction_categorizer.py
│   │   │   ├── rule_engine.py
│   │   │   └── import_hash.py
│   │   ├── repositories/ # Data access layer (one file per model)
│   │   ├── services/     # Cross-cutting services (categorization pipeline)
│   │   └── workers/      # Celery background jobs
│   ├── tests/
│   └── alembic/
│       └── versions/     # Migration history
│
├── frontend/
│   └── src/
│       ├── features/     # One directory per page/feature
│       │   ├── auth/
│       │   ├── dashboard/
│       │   ├── accounts/
│       │   ├── transactions/
│       │   ├── import/
│       │   ├── categories/
│       │   ├── budgets/
│       │   ├── subscriptions/
│       │   ├── goals/
│       │   └── settings/
│       ├── components/   # Shared layout components
│       └── lib/          # API client, shared hooks, types
│
├── docker/               # Dockerfiles + compose files
├── k8s/                  # Kubernetes manifests
└── scripts/              # manage.sh deployment script
```

**Where to add things:**

| What | Where |
|---|---|
| New API endpoint | `backend/src/quidfi/api/<resource>.py` |
| New DB model | `backend/src/quidfi/db/models.py` + new Alembic migration |
| New business logic | `backend/src/quidfi/domain/` (keep it free of DB/HTTP dependencies) |
| New DB query | `backend/src/quidfi/repositories/<resource>.py` |
| New frontend page | `frontend/src/features/<feature>/` + add route to `App.tsx` |
| New shared hook | `frontend/src/lib/` |

### Running Tests

**Backend:**

```bash
cd backend
export PYTHONPATH=src

# All tests
uv run pytest

# With coverage report
uv run pytest --cov=src/quidfi --cov-report=term-missing

# Single file
uv run pytest tests/domain/test_deterministic_categorizer.py -v
```

Tests require a running PostgreSQL and Redis. The easiest way is:

```bash
docker compose -f docker/docker-compose.yml up -d
```

The test database is configured via `DATABASE_URL` in the environment. Tests create and drop their own schemas so they don't interfere with development data.

**Frontend:**

```bash
cd frontend
npm test          # Run once
npm run test:ui   # Vitest UI (interactive)
```

### Code Style

**Backend:**

```bash
cd backend

# Lint
uv run ruff check src/ tests/

# Auto-fix lint issues
uv run ruff check --fix src/ tests/

# Format
uv run ruff format src/ tests/

# Type check
uv run mypy src/
```

The project uses `ruff` for both linting and formatting (replaces flake8, isort, black). `mypy` runs in strict mode. All CI checks must pass before a PR can merge.

**Key style rules:**

- No `float` for money — use `Decimal` everywhere
- All DB queries must pass `household_id` to prevent cross-household data leakage
- API responses use Pydantic models — never return raw ORM objects
- Domain logic lives in `domain/` and must have no FastAPI or SQLAlchemy imports
- `PYTHONPATH=src` is required; never use relative imports across packages

**Frontend:**

```bash
cd frontend
npm run lint       # ESLint (zero warnings policy)
npm run typecheck  # tsc --noEmit
```

TypeScript strict mode is enabled. All API response shapes are typed in `src/lib/types.ts`.

### Submitting Changes

1. **Fork the repository** and create a feature branch from `main`:

   ```bash
   git checkout -b feature/my-feature
   ```

2. **Write tests** for any new domain logic. Tests for API endpoints are welcome but not required — the domain layer is the priority.

3. **Run the full check suite** before pushing:

   ```bash
   # Backend
   cd backend
   uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/ && uv run mypy src/ && uv run pytest

   # Frontend
   cd frontend
   npm run lint && npm run typecheck && npm test && npm run build
   ```

4. **Write a database migration** if you changed any models:

   ```bash
   cd backend
   PYTHONPATH=src uv run alembic revision --autogenerate -m "describe_your_change"
   # Review the generated file in alembic/versions/ before committing
   ```

5. **Open a pull request** against `main`. The PR description should explain *why* the change is needed, not just what it does.

**What makes a good PR:**

- One logical change per PR
- Migrations included alongside model changes
- New API endpoints have corresponding Pydantic response models (not raw dicts)
- Money-handling code uses `Decimal`, never `float`
- No new `# type: ignore` comments without an explanation

**What's in scope for contributions:**

- Bug fixes and edge case handling
- New transaction import formats
- Improved PDF parsing heuristics
- Additional Ollama categorization prompt improvements
- New budget/analytics views
- Performance improvements to the categorization pipeline
- Test coverage improvements

---

## API Reference

Interactive API docs (Swagger UI) are available at **http://localhost:8000/api/docs** in development. ReDoc is at **http://localhost:8000/api/redoc**.

All endpoints are prefixed with `/api/v1`. Authentication is via session cookie — log in first via `POST /api/v1/auth/login`.

**Quick reference:**

| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/register` | Create account + household |
| `POST` | `/auth/login` | Log in |
| `GET` | `/auth/me` | Current user |
| `GET` | `/accounts` | List accounts |
| `POST` | `/accounts` | Create account |
| `POST` | `/accounts/{id}/reconcile` | Reconcile account |
| `GET` | `/transactions` | List transactions |
| `POST` | `/transactions` | Create transaction |
| `PATCH` | `/transactions/{id}` | Update transaction |
| `POST` | `/transactions/{id}/splits` | Split transaction |
| `POST` | `/transactions/{id}/link-transfer` | Link transfer pair |
| `POST` | `/transactions/categorize-uncategorized` | Run categorization on all |
| `POST` | `/transactions/detect-transfers` | Auto-detect transfers |
| `POST` | `/transactions/apply-rules` | Apply rules to all |
| `POST` | `/import/preview` | Preview CSV or PDF |
| `POST` | `/import/commit` | Commit import batch |
| `GET` | `/import/batches` | List import history |
| `DELETE` | `/import/batches/{id}` | Roll back batch |
| `GET` | `/subscriptions` | Detected recurring bills |
| `GET` | `/subscriptions/forecast` | 60-day cash-flow forecast |
| `POST` | `/subscriptions/dismiss` | Dismiss a subscription |
| `GET` | `/goals` | List savings goals |
| `POST` | `/goals` | Create goal |
| `PATCH` | `/goals/{id}` | Update goal |
| `GET` | `/budgets` | Current month budgets |
| `PUT` | `/budgets/{category_id}` | Set budget for category |
| `GET` | `/rules` | List transaction rules |
| `POST` | `/rules` | Create rule |
| `GET` | `/dashboard/insights` | Dashboard summary |
| `GET` | `/analytics/alerts` | Spending alerts |

---

## Deployment

See [Getting Started → Kubernetes Deployment](#kubernetes-deployment) for the full deploy flow using `manage.sh`.

**Manual Kubernetes deployment** (without manage.sh):

```bash
# Build images
docker build -f docker/Dockerfile.backend -t quidfi-backend:latest .
docker build -f docker/Dockerfile.frontend -t quidfi-frontend:latest .

# Apply manifests
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/quidfi/

# Wait for rollout
kubectl rollout status deployment/quidfi-backend -n quidfi --timeout=120s
kubectl rollout status deployment/quidfi-frontend -n quidfi --timeout=60s
```

Migrations run automatically via an init container on every pod start. The init container runs `alembic upgrade head` before the application starts.

**Checking deployment health:**

```bash
kubectl get pods -n quidfi
kubectl logs -n quidfi deployment/quidfi-backend -f
kubectl logs -n quidfi deployment/quidfi-frontend -f
```

**Resetting all data** (keeps Ollama models):

```bash
kubectl exec -n quidfi quidfi-postgres-0 -- psql -U quidfi -d quidfi \
  -c "TRUNCATE transactions, import_batches, accounts, categories, budgets, savings_goals, dismissed_subscriptions, rules CASCADE;"
```

---

## License

MIT — see [LICENSE](LICENSE).
