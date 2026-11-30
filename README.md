# RebootDesk

The info desk tool for Reboot Camp 2026 (3 to 6 December, National Stadium, Surulere). It is for
info desk team members, not attendees.

- **Team page** (`/`): links with QR codes, announcements, a form for questions nobody could answer,
  Lost and Found, and Ezra, a chat helper that answers from the camp FAQ and shows its sources.
- **Admin page** (`/admin`): leads and the online desk answer logged questions, edit what Ezra knows,
  and manage links and announcements.

Built from the CCI Ajah Info Desk. Frontend: Next.js on Vercel. Backend: FastAPI on Render.
Database: Supabase Postgres.

## Project structure

```
frontend/                    # Next.js application
  pages/index.jsx            # Team page
  pages/admin.jsx            # Admin page
  components/                # Gate (sign-in), Ezra, QrModal
  lib/                       # API client, constants, utilities
  styles/                    # CSS modules
backend/                     # FastAPI application
  main.py                    # App entry point
  config.py                  # Settings
  auth.py                    # Sign-in tokens and the wrong-passcode limit
  routers/team.py            # Team routes
  routers/admin.py           # Admin routes
  services/db.py             # The only file that talks to the database
  services/ezra.py           # Ezra
  scripts/seed.py            # Loads the starting knowledge and links
  scripts/model_test.py      # Compares AI models on real questions
  tests/
docs/superpowers/            # The design and the build plan
```

The FAQ documents, the seed data and the mock-ups are not in this repository, because they contain
phone numbers and team-only links.

## Run it on your laptop

No database is needed: with `DATABASE_URL=memory` everything is kept in memory.

```bash
cd backend
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env          # set ADMIN_PASSWORD and JWT_SECRET
venv/bin/uvicorn main:app --reload     # http://localhost:8000

cd frontend
npm install
cp .env.example .env.local
npm run dev                   # http://localhost:3000
```

## Settings

Backend (`backend/.env`, or the environment on Render):

| Name | What it is |
|---|---|
| `DATABASE_URL` | Supabase pooled connection string, or `memory` |
| `ADMIN_PASSWORD` | Password for the Admin page |
| `TEAM_PASSCODE` | Shared passcode for the team page. Leave empty and the team page is open to anyone with the address |
| `JWT_SECRET` | Any 64-character random string |
| `FRONTEND_URL` | The site's address (several allowed, separated by commas) |
| `OPENROUTER_API_KEY` | Key for Ezra's models |
| `OPENROUTER_MODEL`, `OPENROUTER_BACKUP_MODEL` | Ezra's main and backup models (defaults were picked with `scripts/model_test.py`) |
| `GROQ_API_KEY`, `GROQ_MODEL` | Optional: a Groq model tried before the OpenRouter ones |

With no AI key set, Ezra still answers questions that closely match an FAQ entry.

Frontend (`frontend/.env.local`, or the environment on Vercel): `NEXT_PUBLIC_API_URL`,
`NEXT_PUBLIC_LOST_FORM_URL`, `NEXT_PUBLIC_LOST_SHEET_URL`.

## Loading the starting data

`knowledge.json` and `links.json` live in a folder kept outside the repository.

```bash
cd backend
DATABASE_URL=<connection string> venv/bin/python -m scripts.seed ../docs/seed
```

A table that already has rows is left alone, so running it twice is safe.

## Tests

```bash
cd backend
venv/bin/pytest -q
TEST_DATABASE_URL=<a spare Postgres> venv/bin/pytest tests/test_db_live.py -q   # the same data checks on a real database
```

## How Ezra answers

1. The question, the last three exchanges, the whole knowledge base, the visible announcements and
   the link list go to the main model. If it fails, the backup model is tried.
2. The model must name the entries it used. Those are shown under the answer as sources.
3. An answer that names no source is replaced by "I'm not sure", with a button to log the question.
   The one exception is well-known public information about CCI in general, which is labelled as such.
4. If no model answers, Ezra matches the question against the FAQ questions.

The knowledge base is held in the backend's memory and reloaded whenever a lead saves a change.
