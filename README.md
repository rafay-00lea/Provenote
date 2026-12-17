# Provenote

> **Know why you know.**  
> Provenance + notes: every answer and decision traces to its source.

Provenote is a workspace-scoped Personal Knowledge Management (PKM) and Decision Knowledge platform. It pairs rich-text note-taking and immutable version history with explicit decision provenance, knowledge graphs, contradiction & gap detection, and grounded AI assistance.

## Core Promises

1. **Workspace & Role Isolation** — Strict workspace boundaries and RBAC enforcement with non-disclosing placeholders for restricted graph nodes.
2. **Immutable Temporal History** — Versioned notes and decisions with diffing, version restore, and point-in-time (*as-of*) retrieval and search.
3. **Traceable Decision Provenance** — Every decision links to supporting evidence, actors, timestamps, evolution timelines, and supersession chains.
4. **Proactive Knowledge Health** — Automated contradiction detection, knowledge gap identification, staleness tracking, and task/project conversion.
5. **Grounded AI Assistant** — Answers strictly scoped to accessible workspace records with validated citations and append-only audit logging.

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLModel / SQLAlchemy, Alembic, PostgreSQL 16 (SQLite supported for local/CI tests)
- **Frontend:** React 19, Vite 8, Tailwind CSS 4, TipTap 3, React Router 7, Vitest, Oxlint
- **Infrastructure:** Docker Compose (PostgreSQL 16), GitHub Actions CI

## Quick Start (Local Development)

1. **Start PostgreSQL 16:**
   ```powershell
   docker compose up -d
   ```

2. **Configure environment:**
   Copy `backend/.env.example` to `backend/.env` and adjust secrets/settings if needed. Never commit `.env`.

3. **Apply database migrations & seed demo data:**
   ```powershell
   cd backend
   .venv\Scripts\alembic.exe upgrade head
   .venv\Scripts\python.exe scripts/seed_presentation.py
   ```

4. **Start the backend API:**
   ```powershell
   cd backend
   .venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```

5. **Start the frontend UI:**
   ```powershell
   npm --prefix frontend run dev
   ```

## Running Tests & Verification

- **Baseline Integrity Guard:**
  ```powershell
  backend\.venv\Scripts\python.exe acceptance_guard/verify_integrity.py
  ```
- **Backend Tests (SQLite):**
  ```powershell
  $env:DATABASE_URL="sqlite:///test.db"
  backend\.venv\Scripts\python.exe -m pytest backend/tests -q
  ```
- **Frontend Tests, Lint & Build:**
  ```powershell
  npm --prefix frontend test -- --run
  npm --prefix frontend run lint
  npm --prefix frontend run build
  ```

## Documentation

- [Presentation & Walkthrough Guide](docs/PRESENTATION.md)
- [Verification Report](docs/VERIFICATION.md)
- [SRS v2.0 Gap Analysis](docs/GAP_ANALYSIS.md)
- [Requirements Traceability](docs/TRACEABILITY.md)
- [Change Log](docs/CHANGE_LOG.md)

## License & Ownership

Private repository. All rights reserved by the Provenote team.
