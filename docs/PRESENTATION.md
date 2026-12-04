# Decision Knowledge MVP — Presentation & Verification Guide

This guide provides exact local start-up instructions, seeded demo credentials, and a click-by-click walkthrough covering every SRS v2.0 module implemented on branch `srs-v2`.

---

## 1. Start-Up Steps

From the repository root (`decision-knowledge-mvp`):

1. **Start PostgreSQL 16:**
   ```powershell
   docker compose up -d
   ```
   Wait until container `decision_knowledge_db` reports `healthy`.

2. **Apply Database Migrations:**
   ```powershell
   cd backend
   .venv\Scripts\alembic.exe upgrade head
   ```
   Expected head: `f6a7b8c9d0e1 (head)`.

3. **Seed Presentation Data (Idempotent):**
   ```powershell
   .venv\Scripts\python.exe scripts/seed_presentation.py
   ```
   Running it twice prints identical counts:
   `Presentation seed complete: {'notes': 7, 'decisions': 2, 'relationships': 5}`.

4. **Start Backend API (Terminal 1):**
   ```powershell
   cd backend
   .venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```

5. **Start Frontend UI (Terminal 2):**
   ```powershell
   npm --prefix frontend run dev
   ```
   Open the printed local URL (typically `http://localhost:5173`).

---

## 2. Local Demo Logins

| Role | Email | Password | Workspaces Accessible |
|---|---|---|---|
| **Owner / Editor** | `editor@demo.test` | `DemoPass123!` | `Product Team`, `Executive Private`, personal workspace |
| **Viewer (Read-Only)** | `viewer@demo.test` | `DemoPass123!` | `Product Team` (Viewer only; **not** in `Executive Private`) |

*(Local demo credentials only; never use in production.)*

---

## 3. Click-by-Click Walkthrough & Expected Results

### Step 1 — Authentication, Workspaces & Dashboard (M1, M13)
1. Log in as **`editor@demo.test`** (`DemoPass123!`).
2. Select **`Product Team`** from the sidebar workspace switcher.
   - **Expected:** Dashboard (`/`) loads with cards for **Recent Notes (10)**, **Decision Records (2)**, **Open Tasks**, **Pending Reviews**, **Open Contradictions (2)**, and **Open Gaps**, plus the 10 latest authorized activity feed events.

### Step 2 — Notebooks, Nested Pages, Templates, TipTap Editor & History (M2, M3, M10)
1. In the sidebar **Notebooks & Pages** tree, expand **`Product Handbook`** -> **`Architecture Overview`** -> **`API Contracts`** and open **`Weekly Product Sync`** (created from the `meeting` template).
   - **Expected:** Tree selection navigates to `/knowledge/:id`; the TipTap editor loads the structured blocks, autosaves drafts after 1.5s, supports `/h1 /bullet /numbered /todo /quote /code`, tag chips, and file attachments.
2. Open **`Pricing strategy`** -> **Version 3** (`Hybrid usage-based pricing`), check **Version History** / **View as of…**, and click **Evolution**.
   - **Expected:** History shows actor/time/summary with **Compare with current** and confirmed **Restore this version**; **View as of…** retrieves past snapshots or states `"No version recorded before this time"`; Evolution shows `version_created`, `superseded`, and `evidence_added`.

### Step 3 — Decision Records, Provenance & Completeness (M4, M9)
1. Click **Decision Records** -> open **`Adopt Usage-Based Billing`**.
   - **Expected:** Shows outcome, rationale, linked **`Pricing strategy` (v3)** evidence, and **Decision Completeness** checklist (`Rationale`, `Evidence`, `Owner`, `Review Date`).
2. Open **`Defer GraphQL Migration`**.
   - **Expected:** Completeness checklist highlights **Missing evidence** cleanly.
3. Click the **Evolution** tab on a decision.
   - **Expected:** Displays chronological creation, evidence attachment, status changes, and highlighted outcome/rationale diffs (`FR-094`) when updated.

### Step 4 — Typed Links, Backlinks, SVG Graph & Impact Analysis (M5)
1. On **`Pricing strategy`** or **`Adopt Usage-Based Billing`**, scroll to **Typed Links & Backlinks**.
   - **Expected:** Lists outgoing/incoming typed links (`supports`, `depends-on`, `relates-to`, `contradicts`).
2. Click **Impact**.
   - **Expected:** Modal lists directly affected records and explicit relationship paths (e.g., `Pricing strategy --[supports]--> Adopt Usage-Based Billing`).
3. Click **Knowledge Graph** in the sidebar (`/graph`).
   - **Expected:** Renders plain SVG graph of notes, decisions, and typed/wiki/evidence/task edges; filter by type or tag (`pricing`) and click any node to navigate to its detail page.

### Step 5 — Keyword & As-Of Search (M6)
1. Type `Pricing` into the sidebar **Search workspace...** box and press Enter.
   - **Expected:** `/search?q=Pricing` lists matching notes and decisions with `<mark>` highlighted snippets, type icons, and version badges (`v3` for `Pricing strategy`).
2. Filter by **Decisions** chip or enter an **As-of cutoff** timestamp before v3.
   - **Expected:** Only records within the chosen filter/time cutoff appear; versions created after the cutoff are excluded.

### Step 6 — Grounded AI Assistant & Summarization (M7)
1. Click **AI Assistant** (`/ai`), select scope (e.g., **Tag**: `pricing`), and ask: `What pricing strategy was chosen?`
   - **Expected:** Returns an evidence-grounded answer using the mock provider with **Validated sources** badge and clickable citation links. Click **Thumbs up** or **Report unsupported claim** to log feedback.
2. Ask an unanswerable question (`What is our Mars colonization budget?`).
   - **Expected:** Displays **Insufficient Evidence Found** without fabricating claims.
3. On **`Pricing strategy`**, click **Summarize (AI)**.
   - **Expected:** Modal displays an **AI-generated summary** badge and validated source links.

### Step 7 — Contradiction Detection (M8)
1. Click **Contradictions** in the sidebar (`/contradictions`).
   - **Expected:** Lists 2 suggested candidates labelled **"Suggestion — not a fact"**:
     - Numeric mismatch: **`Pricing budget`** (`budget: 5000 USD`) vs **`Pricing review`** (`budget: 8000 USD`).
     - Direct polarity mismatch: **`Cache design`** (`Use Redis for caching...`) vs **`Cache decision`** (`Do not use Redis for caching...`).
2. Click **Confirm** or **Dismiss** with a rationale.
   - **Expected:** Source notes remain unmodified; dismissed pairs stay suppressed unless a source changes.

### Step 8 — Knowledge Gaps (M9)
1. Click **Knowledge Gaps** in the sidebar (`/gaps`).
   - **Expected:** Grouped gaps show:
     - Incomplete decision: **`Defer GraphQL Migration`** (missing evidence)
     - Broken link: **`[[Vendor Evaluation]]`** (from `Vendor Selection Notes`)
     - Open question: **`Which vendor supports instant multi-currency settlement?`**
2. Click **Accept (Create Task)** with a rationale on a gap.
   - **Expected:** Creates a linked M11 task (`source_type=gap`).

### Step 9 — Tasks, Kanban, Suggestions & Projects (M11)
1. Open **`Launch Readiness Checklist`** in **Knowledge Base**.
   - **Expected:** **Detected Action-Item Suggestions** panel lists `- [ ]` and `TODO:` items; accepting one creates a linked task without altering the note.
2. Click **Tasks** (`/tasks`) and toggle **Board** / **List** view.
   - **Expected:** Displays Kanban columns (`todo`, `in_progress`, `blocked`, `done`).

### Step 10 — Authorization Boundaries & Audit Log (M1, M14)
1. Log out and log in as **`viewer@demo.test`** (`DemoPass123!`).
   - **Expected:**
     - Workspace switcher shows **`Product Team` (Viewer)** and does **not** list **`Executive Private`** (`Confidential M&A Roadmap` is completely inaccessible).
     - Edit, create link, scan, and review action buttons are hidden/denied (`403` on API writes).
     - Dashboard counts, search, graph, and AI only reflect **`Product Team`** data.
2. Log back in as **`editor@demo.test`** (Owner) to inspect `GET /api/workspaces/{id}/audit` if demonstrating M14 append-only audit logs.
