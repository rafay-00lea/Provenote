# Verification Report — `decision-knowledge-mvp` (`srs-v2`)

**Verification Date:** 2026-12-03  
**Alembic Head:** `f6a7b8c9d0e1`  

---

## 1. Test Suites & Exact Commands

| Suite | Exact Command | Scope Covered | Latest Result |
|---|---|---|---|
| **Baseline Integrity Guard** | `backend\.venv\Scripts\python.exe acceptance_guard/verify_integrity.py` | Verifies SHA-256 hashes of all 16 immutable baseline acceptance & fixture files | **PASS** (16/16 `[OK]`) |
| **Backend Pytest Suite** | `backend\.venv\Scripts\python.exe -m pytest backend/tests -q` | Auth, RBAC, Temporal Knowledge, Decisions/Provenance, Audit Log (M14), Tasks/Projects (M11), Contradictions (M8), Knowledge Gaps (M9), Evolution Timeline (M10), Links & Graph (M5), Grounded AI Hardening (M7), Search (M6), Dashboard (M13), Notebooks/Page Tree/TipTap Content/Drafts/Tags/Templates/Attachments/Restore (M2) | **PASS** (`172 passed, 2 warnings in 37.10s`) |
| **Frontend Vitest Suite** | `npm --prefix frontend test -- --run` | Core UI flows + M11 tasks/Kanban, M8 contradiction card, M9 gaps list, M10 timeline, M5 links/impact, M7 AI scope/feedback, M6 search, M13 dashboard cards, M2 page tree/TipTap editor/templates/attachments/history | **PASS** (`13 files, 36 passed in 4.96s`) |
| **Frontend Lint & Build** | `npm --prefix frontend run lint ; npm --prefix frontend run build` | Static lint rules across 66 frontend source/test files + Vite build | **PASS** (`0 errors, 34 warnings`; `vite built in 597ms`) |
| **PostgreSQL 16 Live E2E** | `backend\.venv\Scripts\python.exe backend/test_live_e2e_integration.py` | 12-point live API + PostgreSQL persistence test (auth, personal/team workspace, versions, decisions, evidence, cutoff retrieval, AI, staleness, controlled errors) | **PASS** (12/12 points `PASS`) |
| **PostgreSQL 16 Migrations** | `cd backend ; .venv\Scripts\alembic.exe heads ; .venv\Scripts\alembic.exe upgrade head ; .venv\Scripts\alembic.exe downgrade f6a7b8c9d0e1 ; .venv\Scripts\alembic.exe upgrade head` | Verified chained migrations `a1b2c3d4e5f6`..`f6a7b8c9d0e1` plus M2 (`a7b8c9d0e1f2`, `b8c9d0e1f2a3`, `c9d0e1f2a3b4`) on `PostgresqlImpl` | **PASS** (`c9d0e1f2a3b4 (head)`) |
| **Presentation Seed Script** | `backend\.venv\Scripts\python.exe backend/scripts/seed_presentation.py` | Executed twice against PostgreSQL `decision_db` | **PASS** (`{'notes': 10, 'decisions': 2, 'relationships': 5}` both runs) |

---

## 2. Requirements-to-Test Traceability (`FR -> Test`)

See [TRACEABILITY.md](file:///c:/Users/Splashyy/decision-knowledge-mvp/docs/TRACEABILITY.md) for full implementation file links; summary of verified SRS requirements:

| Requirement ID(s) | Module | Verified Automated Tests |
|---|---|---|
| `FR-001`, `FR-006`, `FR-009`, `FR-010` | M1 Auth & Workspaces | `test_auth.py`, `test_auth_rbac_acceptance.py`, `test_workspaces.py`, `test_audit_log.py` |
| `FR-013`, `FR-031`..`FR-033`, `FR-036`, `FR-037` | M2/M3 Temporal Knowledge | `test_knowledge.py`, `test_knowledge_management.py`, `test_version_history_acceptance.py` |
| `FR-039`, `FR-040`, `FR-042`, `FR-050` | M4 Decisions & Provenance | `test_decisions.py`, `test_decision_provenance.py`, `test_evolution.py` |
| `FR-051`..`FR-053`, `FR-056`, `FR-057` | M5 Knowledge Graph & Links | `test_links.py`, `test_graph.py`, `frontend/src/test/links.test.jsx` |
| `FR-058`, `FR-059` | M6 Search & As-Of | `test_search.py`, `frontend/src/test/search.test.jsx` |
| `FR-065`..`FR-069`, `FR-072`, `FR-074`..`FR-076` | M7 Grounded AI Assistant | `test_ai_acceptance.py`, `test_ai_citations.py`, `frontend/src/test/ai_hardening.test.jsx` |
| `FR-078`..`FR-084` | M8 Contradiction Detection | `test_contradiction_rules.py`, `test_contradictions_api.py`, `frontend/src/test/contradictions.test.jsx` |
| `FR-085`..`FR-088` | M9 Knowledge Gaps | `test_gap_rules.py`, `test_gaps_api.py`, `frontend/src/test/gaps.test.jsx` |
| `FR-091`, `FR-092`, `FR-094` | M10 Evolution Timeline | `test_evolution.py`, `frontend/src/test/evolution.test.jsx` |
| `FR-096`..`FR-105` | M11 Tasks & Projects | `test_tasks.py`, `test_task_suggestions.py`, `test_projects.py`, `frontend/src/test/tasks.test.jsx` |
| `FR-107`, `FR-108`, `FR-110` | M12 Staleness & Reviews | `test_stale_conflict_acceptance.py` |
| `FR-113`, `FR-114` | M13 Dashboard & Activity | `test_dashboard.py`, `frontend/src/test/dashboard.test.jsx` |
| `FR-117`, `NFR-006`, `NFR-020` | M14 Append-Only Audit Log | `test_audit_log.py` |

---

## 3. Acceptance Tests (`AT-01`..`AT-25`) Status

| AT ID | Related FRs | Status | Evidence / Reason |
|---|---|---|---|
| **AT-01** | FR-009, FR-010 | **Pass** | Cross-workspace search/read denied & audited (`test_auth_rbac_acceptance.py::test_fixed_4_workspace_a_users_cannot_read_workspace_b_records`, `test_audit_log.py::test_denial_403_and_404_persists_after_http_exception`, `test_search.py`) |
| **AT-02** | FR-001, FR-004 | **Partial** | Sign-in verified (`test_auth_rbac_acceptance.py::test_fixed_1_valid_login_succeeds`); server-side token revocation on logout (`FR-004`) not implemented |
| **AT-03** | FR-007, FR-008 | **Partial** | Non-owner/viewer membership changes denied (`test_workspaces.py::test_viewer_permission_restriction`); dedicated `Admin` role (`FR-008`) not implemented |
| **AT-04** | FR-013, FR-014, FR-017, FR-018 | **Partial** | Note v1, tags, and Urdu Unicode persistence/search verified (`test_search.py::test_search_urdu_unicode_and_sql_injection_harmless`); rich-text WYSIWYG (`FR-014`) and notebooks (`FR-017`) not implemented |
| **AT-05** | FR-031..FR-033 | **Pass** | Immutable v1 preserved + v1/v2 diff (`test_version_history_acceptance.py::test_3_verify_v1_content_remains_unchanged`, `test_knowledge_management.py`) |
| **AT-06** | FR-036, FR-059 | **Pass** | Cutoff retrieval & search return v1 with time basis and exclude v2 (`test_version_history_acceptance.py::test_4_and_5_request_history_before_v2_timestamp_returns_v1_only`, `test_search.py::test_search_as_of_cutoff_never_returns_later_versions`) |
| **AT-07** | FR-030 | **Not implemented** | Optimistic concurrency (`base_version_number`) not implemented |
| **AT-08** | FR-039, FR-040, FR-050 | **Pass** | Decision, evidence, actor, timestamp, and provenance link resolution (`test_decision_provenance.py`) |
| **AT-09** | FR-042, FR-037, FR-091 | **Pass** | Decision superseded with successor link; both timelines link & predecessor preserved (`test_evolution.py::test_decision_evolution_ordering_supersession_and_highlights`) |
| **AT-10** | FR-051..FR-053 | **Pass** | Links/backlinks work; restricted node shown as non-disclosing placeholder (`test_links.py`, `test_graph.py::test_graph_and_impact_non_disclosing_placeholders_at10`) |
| **AT-11** | FR-058, FR-064 | **Partial** | Keyword search reflects edits & workspace access immediately (`test_search.py`); semantic embedding index (`FR-064`) not implemented |
| **AT-12** | FR-060, FR-072 | **Partial** | Denied role receives 403 and 0 outbound AI payloads (`test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider`, `test_ai_citations.py`); semantic vector index (`FR-060`) not implemented |
| **AT-13** | FR-065, FR-066 | **Pass** | Grounded AI answer returns validated accessible source links (`test_ai_acceptance.py::test_2_citations_link_to_real_accessible_records`, `test_ai_citations.py`) |
| **AT-14** | FR-067 | **Pass** | No-evidence query returns insufficient-evidence response (`test_ai_acceptance.py::test_3_unsupported_question_produces_insufficient_evidence_response`) |
| **AT-15** | FR-074 | **Pass** | Mocked provider failure returns controlled 503 while core note/decision features continue working (`test_ai_citations.py::test_fr072_policy_off_sends_nothing_and_fr074_outage_keeps_core_features`) |
| **AT-16** | FR-066 | **Pass** | Foreign/unretrieved citation ID injected by mock provider is removed or fails safely (`test_ai_citations.py::test_at16_malicious_foreign_citation_removed_or_fails_safely`) |
| **AT-17** | FR-078, FR-079, FR-082 | **Pass** | Contradiction scan surfaces both sources as suggestion; dismiss memory & confirm links work without altering sources (`test_contradictions_api.py::test_at17_scan_confirm_dismiss_memory_and_sources_unchanged`) |
| **AT-18** | FR-085, FR-086, FR-088 | **Pass** | Missing-evidence decision & unresolved `[[link]]` listed; accepting creates linked task (`test_gaps_api.py::test_at18_incomplete_decision_broken_link_scan_idempotence_and_accept_task_note`) |
| **AT-19** | FR-092, FR-093 | **Partial** | 3-version note + derived note timeline ordered cleanly (`test_evolution.py::test_note_evolution_ordering_and_all_event_types`); idea states (`FR-093`) skipped per scope |
| **AT-20** | FR-097, FR-098, FR-105 | **Pass** | Checklist/TODO suggestions require confirmation and create linked tasks with history (`test_task_suggestions.py::test_at20_scan_accept_reject_and_rejection_memory`, `test_tasks.py`) |
| **AT-21** | FR-099..FR-101, FR-104 | **Pass** | Idea note -> project breakdown -> task status `done` updates progress (`test_projects.py::test_at21_convert_idea_note_to_project_accept_breakdown_and_progress`) |
| **AT-22** | FR-108, FR-110 | **Pass** | Overdue review date produces explainable flag; review action saved without altering factual record (`test_stale_conflict_acceptance.py`) |
| **AT-23** | FR-120, FR-121, FR-073 | **Partial** | Config-level AI policy-off (`settings.AI_PROVIDER=disabled`) blocks calls (`test_ai_citations.py`); per-workspace admin toggle UI, consent notice, and quota limits not implemented |
| **AT-24** | FR-117, FR-118 | **Partial** | Append-only audit log blocks updates/deletes (`test_audit_log.py::test_append_only_blocks_orm_and_bulk_mutations`); workspace JSON/Markdown export (`FR-118`) not implemented |
| **AT-25** | FR-113, FR-114 | **Pass** | Dashboard counts & activity feed limited to authorized workspace items (`test_dashboard.py`, `frontend/src/test/dashboard.test.jsx`) |

---

## 4. PostgreSQL 16 Verification Results

- **Database Engine:** PostgreSQL 16 (`docker-compose.yml` service `decision_knowledge_db`, database `decision_db`).
- **Migrations Verified:**
  - `alembic heads` -> `f6a7b8c9d0e1 (head)` (single linear head).
  - Clean upgrade/downgrade/upgrade verified on `PostgresqlImpl` for `a1b2c3d4e5f6` (M14) through `f6a7b8c9d0e1` (M7) and M2 migrations `a7b8c9d0e1f2`, `b8c9d0e1f2a3`, `c9d0e1f2a3b4` (downgrade to `f6a7b8c9d0e1` and upgrade back to `c9d0e1f2a3b4 (head)`).
- **Live E2E Integration (`backend/test_live_e2e_integration.py`):** All 12 integration checks and PostgreSQL table persistence checks exited `0` (`PASS`).
- **Presentation Seed (`backend/scripts/seed_presentation.py`):** Executed twice sequentially against PostgreSQL `decision_db` with identical output (`{'notes': 10, 'decisions': 2, 'relationships': 5}`), confirming idempotence.

---

## 5. Known Limitations

1. **Pytest Database Backend:** `backend/tests/conftest.py` runs unit/integration pytest suites against in-memory SQLite (`sqlite:///:memory:`), while PostgreSQL 16 is verified via Alembic migrations, `test_live_e2e_integration.py`, and `seed_presentation.py`.
2. **Rule-Based Detection & Mock AI Default:** Contradiction detection (M8), knowledge gap identification (M9), and action-item scanning (M11) are deterministic/rule-based with optional AI enrichment; `AI_PROVIDER` defaults to `"mock"` for deterministic offline execution.
3. **Attachments & Collaboration Scope:** Page attachments use local-disk storage (`STORAGE_DIR`, 5 MB limit) rather than external object storage; real-time multi-user collaborative editing is not implemented (optimistic concurrency `409` conflict protection is used instead).
4. **Planned / Out-of-Scope Capabilities:** Semantic search & embeddings (`FR-060..064`), `Admin` RBAC role (`FR-007`, `FR-008`), per-record `is_private` flags (`FR-011`), workspace-wide tag rename/merge, idea states & AI evolution narrative (`FR-093`, `FR-095`), AI link/concept suggestions (`FR-054`, `FR-055`), and workspace export/retention/quota governance (`FR-118..123`) remain planned.
