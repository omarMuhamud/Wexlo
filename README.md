# Wexlo — Finance App

**Wexlo — your money, in motion.**

**Vision:** a finance app that doesn't just show where your money went — it works your money toward your goals, like a personal accountant that never sleeps. Phase 2 tunes the same brain into a business finance engine, taxes included.

**Status:** M0 — Foundations (Dec 2026). Fast track: MVP by Feb 28, 2027.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python + FastAPI, SQLAlchemy, PostgreSQL (SQLite for local dev) |
| Frontend | React + TypeScript + Vite + Tailwind CSS |
| AI (product) | Open-source model (Llama/Mistral/Qwen) via Ollama / Hugging Face, RAG over user data |
| AI (building) | **Claude Code** (Pro $20/mo) — heavy building; Spark — scaffolding + review; GitHub Copilot Student (free) — autocomplete |
| Bank data | Plaid (sandbox now, production at M4) |
| Design | "Midnight Ledger" — dark-first, immersive, see `../files/design-direction.md` |

## Project layout

```
finance-app/
├── backend/                 # FastAPI API
│   ├── app/
│   │   ├── main.py          # app entry, CORS, routers
│   │   ├── database.py      # engine + session
│   │   ├── models.py        # data model (User, Account, Transaction, Goal, Budget, Investment)
│   │   ├── schemas.py       # Pydantic request/response shapes
│   │   └── routers/         # API endpoints, one file per resource
│   ├── requirements.txt
│   └── .env.example         # copy to .env, fill in keys (never commit .env)
├── business/                # Wexlo Business: its own React app, same API (port 5174)
└── frontend/                # personal app: React + Vite + Tailwind (port 5173)
    ├── src/
    │   ├── App.tsx          # dashboard shell (mock data for now)
    │   └── index.css        # design tokens (Midnight Ledger palette)
    ├── index.html
    ├── package.json
    └── vite.config.ts
```

## Run it locally

Backend:
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt   # app + test tools
cp .env.example .env
# in .env set SECRET_KEY to 32+ random characters: python3 -c "import secrets; print(secrets.token_hex(32))"
python -m scripts.seed_demo --reset                  # optional sample data; sign in as demo@wexlo.local / wexlo-demo-pass
                                                     # or: --wipe for an empty DB, then "Create an account" in the app
uvicorn app.main:app --reload --reload-dir app
# API at http://localhost:8000 — docs at http://localhost:8000/docs
pytest                                               # run the tests
```

Frontend:
```bash
cd frontend
npm install
npm run dev
# App at http://localhost:5173 — press Cmd/Ctrl+K to jump anywhere
```

Wexlo Business (separate app, same API and database, so start the backend first):
```bash
cd business
npm install
npm run dev
# App at http://localhost:5174 — create a business, upload an M-Pesa statement, read the gap audit
```
Business plan and milestones: [docs/business-milestones.md](docs/business-milestones.md).

Money is in KES by default. Plaid sandbox accounts stay in USD; totals never mix currencies
(a KES | USD switch appears when you have both).

On your phone (same Wi-Fi): run `npm run dev:phone`, open the **Network** URL it prints, then Share → Add to Home Screen.

Screens: Dashboard (sample data until Plaid sync), Transactions (search, category filter, `/` and `j`/`k` keys), Budgets (pace marker, inline limit edit), Monthly report, Goals.

## Accounts and security basics

- Sign up / sign in with email + password (10+ characters). Passwords are hashed with bcrypt.
- The session is a signed token in an httpOnly, SameSite=Lax cookie (7 days); `Authorization: Bearer` also works for scripts.
- Every API endpoint except `/api/health` and `/api/auth/*` requires sign-in and only returns the signed-in user's data.
- 5 wrong passwords for an email lock it for 5 minutes. Plaid access tokens are encrypted at rest.
- Before real users (M4): HTTPS with `COOKIE_SECURE=true`, Postgres + Alembic migrations, persistent rate limiting.

## Plaid sandbox (bank data)

1. Put your **sandbox** keys in `backend/.env` (never commit it): `PLAID_CLIENT_ID`, `PLAID_SECRET`, `PLAID_ENV=sandbox`.
   Also set `SECRET_KEY` to a long random string — it encrypts stored Plaid access tokens.
2. Sign in (or create an account) in the app.
3. Dashboard → **Connect bank** → pick First Platypus → log in with `user_good` / `pass_good` (phone code in sandbox: `123456`).
4. Quick check without the UI (links First Platypus Bank and imports its transactions):
   ```bash
   TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H 'content-type: application/json' \
     -d '{"email":"you@example.com","password":"your-password"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
   curl -X POST localhost:8000/api/plaid/sandbox-link -H "Authorization: Bearer $TOKEN"
   ```
5. **Sync now** pulls new transactions (Plaid's sandbox can take a minute to have them ready after linking).

Only `PLAID_ENV=sandbox` is accepted; production needs a human sign-off at M4.

## AI accountant (M3)

The **Ask** tab answers questions like "Can I afford a $900 phone?" from your own data.
How it stays honest:

- The code computes every number (`backend/app/assistant/tools.py`, integer cents). The model only picks which calculation to run and rewords the result.
- A grounding check (`assistant/guard.py`) rejects the model's wording if it contains any number the code didn't compute; you then see the computed answer instead.
- Every answer has "Show the math", a disclaimer, and is saved in `chat_messages` (chat history plus audit log: tool, math, model, and whether the check passed). The assistant is read-only: it never moves money or changes data.

It works with no model at all (built-in answers). To turn on the open-source model on your Mac:

```bash
brew install ollama          # or download the Ollama app
ollama serve                 # leave running in its own tab (the app does this for you)
ollama pull qwen2.5:7b       # ~4.7 GB
```

Pick the model with the benchmark (uses fake data in memory, never your database):

```bash
cd backend && source .venv/bin/activate
ollama pull llama3.1:8b && ollama pull mistral:7b
python -m scripts.ai_benchmark qwen2.5:7b llama3.1:8b mistral:7b
```

Then set the winner in `backend/.env` (`WEXLO_AI_MODEL=qwen2.5:7b`) and restart the backend. `WEXLO_AI=off` forces the built-in answers.

## Building with Claude Code

```bash
npm install -g @anthropic-ai/claude-code   # once
cd finance-app
claude                                       # sign in with Claude Pro
```

Work in small, scoped prompts — one feature at a time, then review the diff before moving on:
- "Build the transactions list endpoint with pagination and filters, following the goals router pattern."
- "Add the goal engine: given a goal's target amount and date, compute the monthly contribution, and re-compute it when a transaction is added."
- "Build the dashboard hero component from the design direction: net worth, count-up animation, glass cards."

Rules for AI-written code (non-negotiable in a finance app):
1. Never commit secrets — `.env` is gitignored; keys go in `.env` only.
2. Never move real money or call Plaid production without a human approving.
3. Every AI change gets reviewed in the diff before it ships.
4. Tests for anything that touches money math.

## Milestones (fast track)

- M0 Foundations — Dec 10–31, 2026 (this scaffold)
- M1 Budgeting + tracking — Jan 1–20, 2027
  - Small add-on (Dec 14): installable home-screen web app (manifest, icons, mobile tab bar). Same codebase, no new dependencies. Native app stays "React Native later".
- M2 Goal engine — Jan 20–Feb 7, 2027
- M3 AI accountant v1 — Feb 7–21, 2027
- M4 MVP launch, 10 test users — Feb 21–28, 2027

Full plan: `../files/finance-app-project-plan.md`
