# Phase 0 Gap Analysis & Baseline Audit
## Smart Note-Taking & PKM System (SRS v2.0 vs. Decision Knowledge MVP)

**Date:** 2026-11-28  
**Author:** Senior Full-Stack Engineer / Audit Lead  
**Status:** Baseline Audit Complete — Pending Supervisor / Stakeholder Approval  
**Repository Baseline:** `decision-knowledge-mvp`  
**Supervising Baseline:** `docs/SRS_Smart_Note_Taking_PKM_v2.0` & `docs/SDP_Smart_Note_Taking_PKM_v1.0`

---

## 1. Executive Summary

This audit evaluates the existing, functioning Decision Knowledge MVP against the superseding **SRS v2.0** (123 Functional Requirements, 29 Non-Functional Requirements, 18 Use Cases, 25 Acceptance Tests across 14 Modules M1–M14) and the **SDP v1.0** software development plan.

### Core Findings
1. **Existing Foundation Quality:** The current codebase implements a robust, well-architected foundation in FastAPI + SQLModel + Alembic (Python 3.12) and React 19 + Vite + Tailwind CSS 4. All baseline acceptance test files are 100% verified, matching their recorded SHA256 hashes in `acceptance_guard/manifest.json`.
2. **Current Test Status (Real Execution):**
   - **Baseline Hash Integrity Check:** **16 of 16 files PASS** (intact and immutable).
   - **Backend Pytest Suite:** **79 of 79 tests PASS** (0 failures, 0 skipped, run time: 17.92s).
   - **Frontend Vitest Suite:** **13 of 13 tests PASS** (0 failures, 0 skipped, run time: 2.73s).
   - **Frontend Oxlint Check:** **0 errors**, 31 style/fast-refresh warnings across 29 files.
   - **Live PostgreSQL E2E Suite:** Requires running Docker container (`postgres:16` on port 5432). Docker daemon is offline on this workstation.
3. **Requirement Coverage Status:**
   - **Functional Requirements (FR-001..FR-123):**
     - **Done:** 12 requirements (10%)
     - **Partial:** 27 requirements (22%)
     - **Missing:** 84 requirements (68%) (chiefly M2 Rich Notebook, M5 Knowledge Graph, M9 Gaps, M10 Evolution, M11 Tasks/Projects, M14 Governance, and Release 2 AI capabilities).
   - **Non-Functional Requirements (NFR-001..NFR-029):**
     - **Done / Verified:** 8 requirements (28%)
     - **Partial:** 8 requirements (28%)
     - **Pending / Missing:** 13 requirements (44%)
4. **Key Architecture Decisions Addressed:**
   - Retain single-table lineage (`KnowledgeItem` as version row) per project directive.
   - Generalize the decision-only `AuditEvent` model into a polymorphic, system-wide append-only audit trail.
   - Add `ADMIN` role to `WorkspaceRole` enum to support Owner/Admin/Editor/Viewer RBAC hierarchy.
   - Implement optimistic concurrency control (`base_version_number`) for concurrent edit conflict detection.

---

## 2. Real Test Execution Verification

In strict accordance with the standing rules (*"Report PASS only for tests you actually ran in this conversation; show the exact command and its real output"*), here are the actual commands executed in this environment and their real outputs:

### 2.1 Test Integrity Guard Hash Verification
**Command:**
```powershell
python -u acceptance_guard/verify_integrity.py
```
**Output:**
```
=================================================================
           TEST INTEGRITY GUARD — HASH VERIFICATION              
=================================================================
  [OK] backend/tests/conftest.py (SHA256: A1968D465BF79576...)
  [OK] backend/tests/test_ai_acceptance.py (SHA256: 1B3447A81FFAABAC...)
  [OK] backend/tests/test_auth.py (SHA256: E109B80F0F960888...)
  [OK] backend/tests/test_auth_rbac_acceptance.py (SHA256: BE577E73AF71E110...)
  [OK] backend/tests/test_decisions.py (SHA256: 0BC1FFDF5D6D45EE...)
  [OK] backend/tests/test_decision_provenance.py (SHA256: 99D842FBF45801F8...)
  [OK] backend/tests/test_foundation.py (SHA256: 8AC410CD4D8B390A...)
  [OK] backend/tests/test_knowledge.py (SHA256: EEDA7BEA1E8111DE...)
  [OK] backend/tests/test_knowledge_management.py (SHA256: 13259088530E36A6...)
  [OK] backend/tests/test_stale_conflict_acceptance.py (SHA256: C483C1585418D25C...)
  [OK] backend/tests/test_version_history_acceptance.py (SHA256: C75818D16ECC6E9F...)
  [OK] backend/tests/test_workspaces.py (SHA256: 38337209D93D7FF9...)
  [OK] backend/tests/__init__.py (SHA256: 657DF75DAE777574...)
  [OK] backend/test_live_e2e_integration.py (SHA256: 831587225B3B3B35...)
  [OK] frontend/src/test/frontend.test.jsx (SHA256: 2525937A65D436BC...)
  [OK] frontend/src/test/setup.js (SHA256: 27B9E0F69D156C68...)

  >>> All baseline test file hashes verified intact and immutable.

Integrity check passed. To execute test suites, run with --run (or --backend, --frontend, --e2e).
```
*Verification Result:* **PASS** (16/16 files identical to baseline manifest, exit code: 0).

### 2.2 Backend Pytest Suite
**Command:**
```powershell
$env:DATABASE_URL="sqlite:///test.db"; backend\.venv\Scripts\python.exe -m pytest backend/tests -v
```
**Output:**
```
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.2.0, pluggy-1.7.0 -- C:\Users\Splashyy\decision-knowledge-mvp\backend\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\Splashyy\decision-knowledge-mvp
plugins: anyio-4.16.0
collected 79 items

backend/tests/test_ai_acceptance.py::test_1_supported_question_returns_evidence_based_answer PASSED [  1%]
backend/tests/test_ai_acceptance.py::test_2_citations_link_to_real_accessible_records PASSED [  2%]
backend/tests/test_ai_acceptance.py::test_3_unsupported_question_produces_insufficient_evidence_response PASSED [  3%]
backend/tests/test_ai_acceptance.py::test_4_unauthorized_workspace_records_never_enter_retrieval_results PASSED [  5%]
backend/tests/test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider PASSED [  6%]
backend/tests/test_ai_acceptance.py::test_6_ai_provider_failure_produces_a_controlled_error PASSED [  7%]
backend/tests/test_auth.py::test_health_endpoint PASSED                  [  8%]
backend/tests/test_auth.py::test_register_user_success PASSED            [ 10%]
backend/tests/test_auth.py::test_register_user_duplicate_email PASSED    [ 11%]
backend/tests/test_auth.py::test_register_user_validation_errors PASSED  [ 12%]
backend/tests/test_auth.py::test_login_success PASSED                    [ 13%]
backend/tests/test_auth.py::test_login_wrong_password PASSED             [ 15%]
backend/tests/test_auth.py::test_login_nonexistent_user PASSED           [ 16%]
backend/tests/test_auth.py::test_get_me_authenticated PASSED             [ 17%]
backend/tests/test_auth.py::test_get_me_unauthorized PASSED              [ 18%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_1_valid_login_succeeds PASSED [ 20%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_2_invalid_password_is_rejected PASSED [ 21%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_3_unauthenticated_protected_requests_are_rejected PASSED [ 22%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_4_workspace_a_users_cannot_read_workspace_b_records PASSED [ 24%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_5_workspace_a_users_cannot_modify_workspace_b_records PASSED [ 25%]
backend/tests/test_auth_rbac_acceptance.py::test_fixed_6_unauthorized_actions_are_logged PASSED [ 26%]
backend/tests/test_decision_provenance.py::test_dr01_create_decision_with_valid_required_fields PASSED [ 27%]
backend/tests/test_decision_provenance.py::test_dr02_reject_decision_with_missing_required_fields PASSED [ 29%]
backend/tests/test_decision_provenance.py::test_dr03_attach_accessible_evidence PASSED [ 30%]
backend/tests/test_decision_provenance.py::test_dr04_display_linked_evidence PASSED [ 31%]
backend/tests/test_decision_provenance.py::test_dr05_display_creator_and_recorded_timestamp PASSED [ 32%]
backend/tests/test_decision_provenance.py::test_dr06_reject_unauthorized_evidence_references PASSED [ 34%]
backend/tests/test_decision_provenance.py::test_dr07_preserve_original_decision_history_when_changes_occur PASSED [ 35%]
backend/tests/test_decisions.py::test_dm_01_authorized_user_creates_decision_successfully PASSED [ 36%]
backend/tests/test_decisions.py::test_dm_02_missing_required_decision_fields_are_rejected PASSED [ 37%]
backend/tests/test_decisions.py::test_dm_03_authorized_user_retrieves_the_decision PASSED [ 39%]
backend/tests/test_decisions.py::test_dm_04_decision_can_be_linked_to_an_existing_knowledge_version PASSED [ 40%]
backend/tests/test_decisions.py::test_dm_05_evidence_displays_the_correct_knowledge_version PASSED [ 41%]
backend/tests/test_decisions.py::test_dm_06_linking_inaccessible_workspace_evidence_is_rejected PASSED [ 43%]
backend/tests/test_dm_07_decision_changes_generate_audit_records PASSED [ 44%]
backend/tests/test_decisions.py::test_dm_08_viewer_cannot_create_or_modify_decisions PASSED [ 45%]
backend/tests/test_decisions.py::test_dm_09_non_member_cannot_access_another_workspaces_decisions PASSED [ 46%]
backend/tests/test_decisions.py::test_dm_10_decision_history_preserves_previous_recorded_changes PASSED [ 48%]
backend/tests/test_foundation.py::test_database_connection_succeeds PASSED [ 49%]
backend/tests/test_foundation.py::test_required_tables_exist PASSED      [ 50%]
backend/tests/test_foundation.py::test_knowledge_item_can_be_associated_with_its_workspace PASSED [ 51%]
backend/tests/test_foundation.py::test_duplicate_or_invalid_relationships_are_rejected PASSED [ 53%]
backend/tests/test_foundation.py::test_user_cannot_access_another_workspaces_records PASSED [ 54%]
backend/tests/test_knowledge.py::test_1_authorized_user_can_create_knowledge_item PASSED [ 55%]
backend/tests/test_knowledge.py::test_2_authorized_user_can_retrieve_item PASSED [ 56%]
backend/tests/test_knowledge.py::test_3_updating_item_creates_version_2 PASSED [ 58%]
backend/tests/test_knowledge.py::test_4_version_1_content_remains_unchanged_after_update PASSED [ 59%]
backend/tests/test_knowledge.py::test_5_version_history_returns_both_versions_in_correct_order PASSED [ 60%]
backend/tests/test_knowledge.py::test_6_historical_version_retrieval_returns_original_content PASSED [ 62%]
backend/tests/test_knowledge.py::test_7_version_comparison_returns_correct_differences PASSED [ 63%]
backend/tests/test_knowledge.py::test_8_viewer_cannot_create_or_update_knowledge PASSED [ 64%]
backend/tests/test_knowledge.py::test_9_non_member_receives_http_403 PASSED [ 65%]
backend/tests/test_knowledge.py::test_10_user_from_another_workspace_cannot_access_item PASSED [ 67%]
backend/tests/test_knowledge_management.py::test_km01_authorized_user_can_create_knowledge_item_with_tags_and_sources PASSED [ 68%]
backend/tests/test_knowledge_management.py::test_km02_required_title_validation_works PASSED [ 69%]
backend/tests/test_knowledge_management.py::test_km03_editing_creates_new_version PASSED [ 70%]
backend/tests/test_knowledge_management.py::test_km04_previous_version_content_remains_unchanged PASSED [ 72%]
backend/tests/test_knowledge_management.py::test_km05_unauthorized_users_cannot_edit_records PASSED [ 73%]
backend/tests/test_knowledge_management.py::test_km06_search_never_exposes_another_workspaces_records PASSED [ 74%]
backend/tests/test_stale_conflict_acceptance.py::test_1_overdue_review_date_produces_stale_indicator PASSED [ 75%]
backend/tests/test_stale_conflict_acceptance.py::test_2_future_review_date_does_not_produce_overdue_indicator PASSED [ 77%]
backend/tests/test_stale_conflict_acceptance.py::test_3_conflict_candidate_is_labelled_as_suggestion PASSED [ 78%]
backend/tests/test_stale_conflict_acceptance.py::test_4_dismissing_flag_records_action PASSED [ 79%]
backend/tests/test_stale_conflict_acceptance.py::test_5_unauthorized_review_actions_are_rejected PASSED [ 81%]
backend/tests/test_stale_conflict_acceptance.py::test_6_ai_suggestions_never_automatically_modify_source_records PASSED [ 82%]
backend/tests/test_version_history_acceptance.py::test_1_create_version_v1 PASSED [ 83%]
backend/tests/test_version_history_acceptance.py::test_2_update_the_item_and_create_v2 PASSED [ 84%]
backend/tests/test_version_history_acceptance.py::test_3_verify_v1_content_remains_unchanged PASSED [ 86%]
backend/tests/test_version_history_acceptance.py::test_4_and_5_request_history_before_v2_timestamp_returns_v1_only PASSED [ 87%]
backend/tests/test_version_history_acceptance.py::test_6_and_7_request_history_after_v2_timestamp_returns_latest_version PASSED [ 88%]
backend/tests/test_version_history_acceptance.py::test_8_reject_unauthorized_historical_access PASSED [ 89%]
backend/tests/test_version_history_acceptance.py::test_complete_version_history_and_historical_retrieval_flow PASSED [ 91%]
backend/tests/test_workspaces.py::test_list_workspaces_shows_personal_workspace PASSED [ 92%]
backend/tests/test_workspaces.py::test_create_team_workspace PASSED      [ 93%]
backend/tests/test_workspaces.py::test_get_workspace_detail PASSED       [ 94%]
backend/tests/test_workspaces.py::test_workspace_isolation_non_member PASSED [ 96%]
backend/tests/test_workspaces.py::test_add_and_update_member PASSED      [ 97%]
backend/tests/test_workspaces.py::test_viewer_permission_restriction PASSED [ 98%]
backend/tests/test_workspaces.py::test_remove_member_and_cannot_remove_owner PASSED [100%]

============================= 79 passed in 17.92s =============================
```
*Verification Result:* **PASS** (79 passed, 0 failed, 0 skipped, exit code: 0).

### 2.3 Frontend Vitest Suite
**Command:**
```powershell
npm --prefix frontend run test
```
**Output:**
```
> frontend@0.0.0 test
> vitest run

 RUN  v5.1.1 C:/Users/Splashyy/decision-knowledge-mvp/frontend

 ✓ src/test/frontend.test.jsx (13 tests) 538ms

 Test Files  1 passed (1)
      Tests  13 passed (13)
   Start at  16:13:41
   Duration  2.73s (environment 52%, tests 21%, import 12%, setup 10%, transform 4%, worker 1%)
```
*Verification Result:* **PASS** (13 passed, 0 failed, 0 skipped, exit code: 0).

### 2.4 Frontend Linter Check (Oxlint)
**Command:**
```powershell
npm --prefix frontend run lint
```
**Output:**
```
Found 31 warnings and 0 errors.
Finished in 109ms on 29 files with 104 rules using 8 threads.
```
*Verification Result:* **PASS** (0 errors, 31 non-fatal warnings, exit code: 0).

### 2.5 Live PostgreSQL End-to-End Suite Status
**Observation:**
The Docker daemon is currently not running on this workstation (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine`). PostgreSQL port 5432 is therefore inactive. When Docker is started and `docker compose up -d` is executed, `backend/test_live_e2e_integration.py` verifies all 12 live database integration points against PostgreSQL 16.

---

## 3. Comprehensive Requirements Gap Analysis

### 3.1 Functional Requirements Baseline (FR-001 … FR-123)

| ID | Description | Pri | Rel | Status | Existing Proof (Files / Endpoints / Tests) | What is Missing / Required |
|:---|:---|:---:|:---:|:---:|:---|:---|
| **FR-001** | Authenticate registered user (e-mail & password) before workspace access; reject & log failed attempts | M | R1 | **Partial** | `POST /api/auth/login`, `test_auth.py::test_login_success`, `test_login_wrong_password` | Failed logins log to Python logger but do not persist an immutable `AuditEvent` in DB. |
| **FR-002** | Register account and verify e-mail address before first sign-in | M | R1 | **Partial** | `POST /api/auth/register`, `test_auth.py::test_register_user_success` | No `is_verified` flag, no verification token generation, no verification email sending or verify endpoint. |
| **FR-003** | Password reset through single-use, time-limited token sent to email | S | R1 | **Missing** | None | No password reset request/confirm endpoints, no token generation/expiry, no email delivery. |
| **FR-004** | End session and invalidate server-side token | M | R1 | **Missing** | None | JWTs are currently stateless; no token blacklist / session revocation table or `/api/auth/logout` endpoint. |
| **FR-005** | Manage profile and preferences (display name, theme, default workspace, notification choices) | S | R1 | **Missing** | None | `User` model lacks preference columns (`theme`, `default_workspace_id`, `notification_prefs`); no profile PATCH endpoint. |
| **FR-006** | Create personal or team workspace; creator becomes owner | M | R1 | **Done** | `POST /api/workspaces/`, `test_workspaces.py::test_create_team_workspace`, `test_auth.py` | Complete. Personal workspace auto-created on register; team workspaces created on demand. |
| **FR-007** | Workspace admin invite, change role, or remove member; each change audited | M | R1 | **Partial** | `POST/PATCH/DELETE /api/workspaces/{id}/members`, `test_workspaces.py` | Membership management works for OWNER, but "Admin" role is missing and membership mutations are not logged to `AuditEvent`. |
| **FR-008** | Roles Owner, Admin, Editor, Viewer with documented permission matrix | M | R1 | **Partial** | `app/models/workspace.py` `WorkspaceRole` | Only OWNER, EDITOR, VIEWER exist. Missing ADMIN role and formal matrix documentation. |
| **FR-009** | Evaluate role & workspace membership before every read, search, traversal, edit, export, AI retrieval; generic access denied & audit on denial | M | R1 | **Partial** | `require_workspace_access` in `app/core/deps.py`, `test_auth_rbac_acceptance.py` | Access control is enforced across existing routes, but denials do not write an `AuditEvent` to DB; graph traversal and export routes do not exist yet. |
| **FR-010** | Prevent records of one workspace from appearing in normal search, graph, or AI context of another | M | R1 | **Done** | `test_auth_rbac_acceptance.py`, `test_ai_acceptance.py` | Scoping is strictly enforced by `workspace_id` in SQL queries and AI retrieval context. |
| **FR-011** | Record marked private visible only to owner and explicitly authorized delegates | M | R1 | **Missing** | None | `KnowledgeItem` has no `privacy` / `is_private` column or item-level delegate ACL. |
| **FR-012** | Optional TOTP two-factor authentication | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-013** | Create note with title, rich-text body/file reference, author, workspace, created time, status; immutable initial version v1 | M | R1 | **Partial** | `POST /api/workspaces/{id}/knowledge/`, `test_knowledge.py::test_1_authorized_user_can_create_knowledge_item` | Stores title, content, workspace_id, version_number=1, but lacks `author_id`/`created_by`, `notebook_id`, `status` enum, and privacy flags. |
| **FR-014** | Rich-text editor supporting headings, lists, checklists, tables, code blocks, hyperlinks, inline images, and Unicode/Urdu RTL | M | R1 | **Partial** | Textarea in `KnowledgePage.jsx`, Unicode storage supported | Rich-text component (TipTap) missing; no UI for checklists, tables, code blocks, or RTL text rendering. |
| **FR-015** | Markdown shortcuts and Markdown import/export of a note | S | R1 | **Missing** | None | No Markdown parser/shortcuts in UI; no Markdown export/import endpoints. |
| **FR-016** | Autosave drafts at intervals <= 30 seconds and recover draft after interrupted session | S | R1 | **Missing** | None | Frontend currently saves only on explicit form submit. No draft autosave or local storage recovery. |
| **FR-017** | Organize notes in hierarchical notebooks (folders) and move notes between them | M | R1 | **Missing** | None | No `Notebook` model, no hierarchy (`parent_id`), no notebook assignment endpoints. |
| **FR-018** | Tags added, renamed, merged, and removed; filter notes by tag | M | R1 | **Partial** | `KnowledgeItem.tags` string, `tag` filter in `list_knowledge_items` | Tags are stored as comma-separated strings without a dedicated `Tag` table; no rename, merge, or delete capabilities. |
| **FR-019** | Note templates (meeting, research, idea, decision, project brief, journal, custom) | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-020** | Attach files to note with type and size validation; store in object storage | M | R1 | **Missing** | None | No `Attachment` table, no file upload endpoint, no S3/minio object storage integration. |
| **FR-021** | Extract text from PDF, DOCX, TXT attachments for indexing; label as extracted | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-022** | Import Markdown, TXT, DOCX files as notes with import provenance | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-023** | Web page capture by URL as a note (web clipper) | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-024** | OCR text extraction from images | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-025** | Transcribe voice notes | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-026** | Pin, favourite, archive, soft-delete, restore soft-deleted note | S | R1 | **Partial** | `PATCH /{item_id}/archive` (`is_archived` flag) | Lacks `is_pinned`, `is_favourited`, `deleted_at` soft-delete, and restore-from-trash. |
| **FR-027** | Bulk move, tag, and archive | C | R2 | **Missing** | None | Release 2 feature. |
| **FR-028** | Comments and @mentions on notes and decisions | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-029** | Share note or notebook with specific members at read or edit level | S | R1 | **Missing** | None | No granular per-item or per-notebook sharing table. |
| **FR-030** | Detect concurrent edits on same note and warn later saver (conflict prompt) | M | R1 | **Missing** | None | Updating a note does not check base version; last writer wins without conflict prompt. |
| **FR-031** | Create new KnowledgeVersion linked to predecessor & audit event on edit; prior version preserved | M | R1 | **Partial** | `PUT /{item_id}`, `test_knowledge.py::test_3_updating_item_creates_version_2` | Prior version preserved and linked by `superseded_by_id`, but no `AuditEvent` is logged. |
| **FR-032** | Display authorized versions in chronological order with actor, recorded time, change summary | M | R1 | **Partial** | `GET /{item_id}/history`, `test_knowledge.py::test_5_version_history_returns_both_versions_in_correct_order` | Chronological list works, but `KnowledgeItem` does not store `actor_id` or `change_summary`. |
| **FR-033** | Comparison of any two versions with additions and deletions highlighted | S | R1 | **Done** | `GET /{item_id}/compare/{other_item_id}`, `test_knowledge.py::test_7_version_comparison_returns_correct_differences` | Implemented with line-by-line diff. |
| **FR-034** | Restore earlier version as a new version without rewriting history | S | R1 | **Missing** | None | No restore endpoint (`POST /{item_id}/restore/{version_id}`). |
| **FR-035** | Optional effective start and end time and confidence note for assertion, interval validation | S | R2 | **Partial** | `valid_from`, `valid_until` fields exist on `KnowledgeItem` | No confidence note field; interval validation logic not enforced on creation/update. |
| **FR-036** | Retrieve latest authorized version on or before system time with stated time basis; report if none | M | R1 | **Partial** | `GET /{item_id}/as-of`, `test_version_history_acceptance.py` | Point-in-time cutoff works, but response does not explicitly declare the time basis used. |
| **FR-037** | Preserve superseded record and link bidirectionally to successor rather than delete | M | R1 | **Partial** | `superseded_by_id` foreign key on `KnowledgeItem` | Link is currently unidirectional (`superseded_by_id` on old record); no explicit `predecessor_id` on successor. |
| **FR-038** | As-of workspace view (notebooks, lists, search reflect state at chosen time) | S | R2 | **Missing** | None | As-of retrieval currently operates only per item ID, not across workspace queries. |
| **FR-039** | Create DecisionRecord with question/context, outcome, rationale, owner, decision date, status | M | R1 | **Done** | `POST /api/workspaces/{id}/decisions/`, `test_decisions.py::test_dm_01_authorized_user_creates_decision_successfully` | Fully implemented. |
| **FR-040** | Link accessible knowledge versions or external references to decision as evidence with relationship label | M | R1 | **Done** | `POST /decisions/{id}/evidence`, `test_decisions.py::test_dm_04_decision_can_be_linked_to_an_existing_knowledge_version` | Fully implemented with cross-workspace isolation enforcement. |
| **FR-041** | Alternatives and rejected-option reasoning recorded without inference | S | R1 | **Missing** | None | `DecisionRecord` model lacks `alternatives` and `rejected_reasons` fields. |
| **FR-042** | Decision status proposed, active, under review, superseded, revoked with reason, retaining every status event | M | R1 | **Partial** | `PATCH /decisions/{id}/status`, `test_decisions.py::test_dm_07_decision_changes_generate_audit_records` | Status transitions work and log to `AuditEvent`, but there is no dedicated `DecisionStatusEvent` table. |
| **FR-043** | Record decision participants/approvers and approval times | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-044** | Record assumptions, constraints, and review date or revisit trigger for decision | S | R2 | **Partial** | `review_date` supported via `ReviewFlag` | `assumptions` and `constraints` columns missing from `DecisionRecord`. |
| **FR-045** | Decision draft created from selected note text; user confirms before saving | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-046** | Decision log filterable by status, owner, tag, and date | M | R1 | **Partial** | `GET /decisions/?status=...`, `test_decisions.py` | Filtering by status works; filtering by owner, tag, and date range is missing. |
| **FR-047** | Export decision as ADR-style Markdown or PDF document | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-048** | Record source type, source locator, capture method, creator, captured time for note version | M | R1 | **Partial** | `KnowledgeItem.source_references` text field | Free-text field only; lacks structured `ProvenanceRecord` table. |
| **FR-049** | Label content as user-authored, imported, extracted, AI suggestion, or user-confirmed | M | R1 | **Partial** | `ReviewFlag.is_suggestion` exists | `content_class` enum missing on `KnowledgeItem` and `DecisionRecord`. |
| **FR-050** | Display accessible provenance, evidence, version, actor, relationship information for decision/version with navigable sources | M | R1 | **Partial** | `GET /decisions/{id}`, `test_decision_provenance.py::test_dr04_display_linked_evidence` | Decision evidence resolves, but navigable provenance trace for notes/versions is missing. |
| **FR-051** | Explicit typed links (supports, contradicts, supersedes, derived-from, depends-on, relates-to) between notes, versions, decisions, tasks, projects | M | R1 | **Missing** | None | Only `EvidenceReference` exists for decisions. General `KnowledgeRelationship` table missing. |
| **FR-052** | `[[wiki-style]]` links inside notes and automatic backlinks on target | M | R1 | **Missing** | None | No wiki-link parser or backlink resolution service. |
| **FR-053** | Apply authorization to graph/link traversal with non-disclosing placeholder for restricted nodes | M | R1 | **Missing** | None | Traversal service and placeholder generation not implemented. |
| **FR-054** | Suggest links between related records with method, confidence, sources, and status "suggested" | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-055** | Extract concepts/entities/topics from notes as reviewable suggestions | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-056** | Interactive graph view with filters by type, tag, time, status (<= 200 nodes) | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-057** | Display directly linked records affected by change to decision or version with relationship path | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-058** | Search authorized records by keyword with filters (workspace, notebook, author, tag, type, status, source, recorded time) | M | R1 | **Partial** | `GET /knowledge/?search=...&tag=...`, `test_knowledge_management.py::test_km06_search_never_exposes_another_workspaces_records` | Basic keyword search exists on knowledge items, but no unified multi-entity search endpoint with complete filter set. |
| **FR-059** | Search with time filter using declared recorded-time semantics | M | R1 | **Partial** | `as-of` query on single items | Global search does not support `recorded_before` / `recorded_after` cutoff parameters. |
| **FR-060** | Semantic retrieval only over authorized embeddings | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-061** | Hybrid search combining keyword and semantic ranking with snippets | C | R2 | **Missing** | None | Release 2 feature. |
| **FR-062** | "Related notes" panel on note based on links and semantic similarity | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-063** | Saved searches and recent queries per user | C | R2 | **Missing** | None | Release 2 feature. |
| **FR-064** | Update search and embedding index <= 60s of change or permission revocation | M | R2 | **Missing** | None | Release 2 feature. |
| **FR-065** | Construct AI answer only from authorized retrieved records with supporting record links | M | R2 | **Done** | `POST /ai/query`, `test_ai_acceptance.py::test_1_supported_question_returns_evidence_based_answer`, `test_2_citations_link_to_real_accessible_records` | Fully implemented in MVP baseline. |
| **FR-066** | Verify cited record was retrieved and remains readable; remove invalid or fail safely | M | R2 | **Partial** | Implemented in `AIService` retrieval filter | Adversarial citation injection test (AT-16) pending. |
| **FR-067** | Identify insufficient, conflicting, or time-ambiguous evidence; do not present unsupported conclusion | M | R2 | **Done** | `test_ai_acceptance.py::test_3_unsupported_question_produces_insufficient_evidence_response` | Fully implemented in MVP baseline. |
| **FR-068** | Restrict AI scope to note, notebook, tag, workspace, or time cutoff | S | R2 | **Missing** | None | AI queries currently operate across the whole workspace only. |
| **FR-069** | Summarize note, notebook, decision, or time range with citations, labelled AI-generated | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-070** | Suggest tags, titles, and short summaries for note; user accepts or rejects | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-071** | Follow-up questions in conversation thread within scope; allow thread deletion | S | R2 | **Missing** | None | Current AI endpoint is single-turn stateless. |
| **FR-072** | Do not send restricted content to external AI provider unless permitted and authorized | M | R2 | **Done** | `test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider` | Fully implemented in MVP baseline. |
| **FR-073** | Enforce per-workspace query or token limits with quota-exceeded message | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-074** | Keep core note, version, decision, search functions available when AI provider is unavailable | M | R2 | **Done** | `test_ai_acceptance.py::test_6_ai_provider_failure_produces_a_controlled_error` | Core functionality works independently of AI. |
| **FR-075** | Rate AI answer and report incorrect or unsupported claim | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-076** | Store interaction log (model ID, prompt version, source record IDs, timestamp) | S | R2 | **Missing** | None | No `AIInteraction` or `Citation` DB logging tables. |
| **FR-077** | Writing assistance (rephrase, expand, outline) | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-078** | Analyze authorized notes and decisions to produce contradiction candidates | S | R2 | **Partial** | `POST /reviews/conflicts`, `ReviewFlag`, `test_stale_conflict_acceptance.py` | Data model and review endpoints exist, but automatic analysis pipeline is not implemented. |
| **FR-079** | Label every contradiction candidate as suggestion; do not change status automatically | M | R2 | **Done** | `ReviewFlag.is_suggestion`, `test_stale_conflict_acceptance.py::test_6_ai_suggestions_never_automatically_modify_source_records` | Fully implemented in MVP baseline. |
| **FR-080** | Run contradiction analysis in background and on user request | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-081** | Show explanation, candidate type, and confidence category for each candidate | S | R2 | **Partial** | `ReviewFlag.reason` | Lacks `candidate_type` and `confidence` category fields. |
| **FR-082** | Confirm, dismiss, defer, resolve candidate with rationale; confirmed creates "contradicts" link, resolved creates "supersedes" link | M | R2 | **Partial** | `POST /reviews/{id}/action`, `test_stale_conflict_acceptance.py::test_4_dismissing_flag_records_action` | Action review flow exists, but link creation is not wired to a general `KnowledgeRelationship` table. |
| **FR-083** | Do not re-raise dismissed pair unless either record changes | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-084** | Effective time and supersession considered in contradiction analysis | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-085** | Check decision record for completeness (rationale, evidence, owner, review date) | S | R1 | **Missing** | None | Completeness validation rule is not yet implemented. |
| **FR-086** | Identify potential knowledge gaps (undefined concepts, broken links, sparse topics) | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-087** | Capture open questions and track until answered or closed | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-088** | Present gaps in review list grouped by kind; accept (creates note/task), dismiss, defer | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-089** | Suggest topics to research or document next | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-090** | Coverage map of notes by notebook and tag | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-091** | Decision-history view showing status changes, supersession chain, evidence changes in time order | M | R2 | **Partial** | `GET /decisions/{id}/history`, `test_decisions.py::test_dm_10_decision_history_preserves_previous_recorded_changes` | Audit event timeline exists; supersession chain linking is missing. |
| **FR-092** | Idea evolution timeline combining versions, derived-from links, linked notes, state changes | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-093** | Idea state (seed, developing, validated, adopted, abandoned) with reason and history | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-094** | Highlight changes in outcome or rationale between decision versions | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-095** | Cited narrative of idea/decision evolution | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-096** | Create tasks with title, description, due date, priority, status, assignee, linked source records | M | R1 | **Missing** | None | No `Task` model, schemas, router, or tests exist. |
| **FR-097** | Convert note text, decision, gap, or review item to task in one action with source link | M | R2 | **Missing** | None | Release 2 feature. |
| **FR-098** | Detect action items (checklists, TODO phrases) and propose tasks for confirmation | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-099** | Create projects with goal, dates, status grouping tasks, notes, decisions | M | R2 | **Missing** | None | Release 2 feature. |
| **FR-100** | Convert note/idea to project with suggested breakdown | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-101** | List and Kanban views of tasks (To do, In progress, Blocked, Done) with filters | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-102** | Keep task and originating checklist item in note consistent upon completion | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-103** | Due-date reminders delivered per notification preference | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-104** | Project progress (completed/total tasks), linked decisions, open reviews | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-105** | Record task creation, status changes, and completion in history | M | R2 | **Missing** | None | Release 2 feature. |
| **FR-106** | Task dependencies and calendar view / iCal export | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-107** | Set review date or review interval on note or decision | S | R1 | **Done** | `review_date` on `KnowledgeItem` and `ReviewFlag`, `test_stale_conflict_acceptance.py` | Fully implemented. |
| **FR-108** | Mark record potentially stale when review date passed or source changed; explainable flag | M | R2 | **Done** | `GET /reviews/stale`, `test_stale_conflict_acceptance.py::test_1_overdue_review_date_produces_stale_indicator` | Fully implemented. |
| **FR-109** | Configure workspace staleness rules (e.g. max age by note type) | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-110** | Review queue to confirm, dismiss, defer, resolve stale/conflict items with rationale | M | R2 | **Done** | `POST /reviews/{id}/action`, `test_stale_conflict_acceptance.py::test_4_dismissing_flag_records_action` | Fully implemented. |
| **FR-111** | Notification preferences (immediate, digest, disabled; in-app and email) | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-112** | Assign review item to another authorized member | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-113** | Personal dashboard with recent notes, open tasks, pending reviews, contradictions, gaps | S | R2 | **Partial** | `DashboardPage.jsx` | Frontend has a partial dashboard; backend aggregation API is missing. |
| **FR-114** | Activity feed limited to authorized records | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-115** | Workspace insights for administrators | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-116** | AI feedback metrics for administrators | C | R3 | **Missing** | None | Release 3 feature. |
| **FR-117** | Record successful and denied security actions (actor, action, target, time, outcome) in append-only audit log | M | R1 | **Partial** | `AuditEvent` table, `test_decisions.py::test_dm_07_decision_changes_generate_audit_records` | Audit log is currently decision-only (foreign key to `decision_record.id`). Auth, member changes, knowledge updates, and denials are not logged. |
| **FR-118** | Workspace export in documented format (JSON and Markdown) with audit event | S | R1 | **Missing** | None | Export endpoints (`/export/json`, `/export/markdown`) do not exist. |
| **FR-119** | Retention periods and policy-driven deletion with audit metadata preserved | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-120** | Workspace admin enable/disable AI features, semantic indexing, external processing | M | R2 | **Missing** | None | Release 2 feature. |
| **FR-121** | Notice and acknowledgement before workspace first enables external AI processing | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-122** | Display AI usage and estimated cost per workspace against quota | S | R2 | **Missing** | None | Release 2 feature. |
| **FR-123** | System administrator health status and log search console without note content | C | R3 | **Missing** | None | Release 3 feature. |

---

### 3.2 Non-Functional Requirements Baseline (NFR-001 … NFR-029)

| ID | Attribute | Target / Requirement | Pri | Status | Proof / Evidence | Gap / Plan |
|:---|:---|:---|:---:|:---:|:---|:---|
| **NFR-001** | Performance | 10k indexed records, 90% filtered searches <= 2s (20 concurrent users) | M | **Pending** | Keyword search SQL indexed | Load test script with 10k records pending. |
| **NFR-002** | Performance | Opening note up to 20k characters displays in <= 1.5s | S | **Pending** | Direct ID lookup by index | Performance timing test pending. |
| **NFR-003** | AI Latency | 90% AI responses <= 15s for <= 10 retrieved excerpts | S | **Pending** | `MockAIProvider` responds in < 100ms | Latency instrumentation on real provider pending. |
| **NFR-004** | Performance | Graph view renders <= 200 nodes in <= 3s | S | **Missing** | None | Graph view component not yet implemented. |
| **NFR-005** | Availability | 99% monthly availability for core record functions | S | **Pending** | Core runs independent of external AI | Uptime monitoring pending deployment. |
| **NFR-006** | Security | Adaptive salted password hash, TLS, server-side validation | M | **Done** | `app/core/security.py` (bcrypt), Pydantic schemas | Fully satisfied in MVP. |
| **NFR-007** | Security | Tested against OWASP Top 10 (access control, injection, auth) | M | **Partial** | Negative authorization tests in `test_auth_rbac_acceptance.py` | Full formal OWASP report pending. |
| **NFR-008** | Security | Rate-limit authentication and AI endpoints | S | **Missing** | None | Rate-limiting middleware (e.g. `slowapi`) needed. |
| **NFR-009** | Privacy | No restricted content sent to external AI without policy/authorization | M | **Done** | `test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider` | Fully satisfied in MVP. |
| **NFR-010** | Accessibility | Keyboard flows meet WCAG 2.1 AA | S | **Partial** | Semantic HTML in React | Automated axe-core / lighthouse scan pending. |
| **NFR-011** | Usability | New user creates note, links to decision, finds it again; report SUS | S | **Pending** | Supported in UI workflow | User testing sessions pending. |
| **NFR-012** | Maintainability | Documented APIs (OpenAPI) and automated tests | M | **Done** | FastAPI OpenAPI docs, 79 pytest tests, 13 vitest tests | Fully satisfied in MVP. |
| **NFR-013** | Scalability | 50 workspaces, 100k records without data-model changes | S | **Pending** | Relational schema with index on `workspace_id` | Scalability benchmark pending. |
| **NFR-014** | Compatibility | Chrome, Edge, Firefox desktop + tablet width | S | **Partial** | Tailwind CSS responsive layout | Matrix testing pending. |
| **NFR-015** | Localization | Unicode text including Urdu RTL rendering; English UI | S | **Partial** | Unicode stored; Urdu test note verified in DB | Explicit `dir="rtl"` in editor pending. |
| **NFR-016** | Backup & Recovery | Daily backup 14 days, documented restore drill | M | **Pending** | Docker volume persistence | Restore drill procedure pending. |
| **NFR-017** | Data Integrity | No orphan versions, evidence, relationships, tasks | M | **Done** | Foreign keys with ON DELETE CASCADE, `test_foundation.py` | Fully satisfied in MVP. |
| **NFR-018** | Reliability | No content lost on restart; autosaved drafts survive crash | M | **Partial** | DB persistence verified on restart | Client draft recovery pending. |
| **NFR-019** | Concurrency | Concurrent edits detected; no silent overwrite | M | **Missing** | None | Optimistic locking mechanism pending. |
| **NFR-020** | Auditability | Audit records write-once to application roles | M | **Partial** | Decision audit events cannot be modified via API | General system-wide audit log pending. |
| **NFR-021** | Groundedness | AI evaluation reports citation correctness & unsupported-claim rate | M | **Partial** | Grounded citation tests pass with MockAIProvider | Human-reviewed test dataset pending. |
| **NFR-022** | Temporal Consistency| Historical queries never return version created after cutoff | M | **Done** | `test_version_history_acceptance.py::test_4_and_5_request_history_before_v2_timestamp_returns_v1_only` | Fully satisfied in MVP. |
| **NFR-023** | Explainability | Suggestions display reason, sources, status | M | **Done** | `test_stale_conflict_acceptance.py::test_3_conflict_candidate_is_labelled_as_suggestion` | Fully satisfied in MVP. |
| **NFR-024** | Index Freshness | Derived search/vector index reflects changes in <= 60s, rebuildable | M | **Missing** | None | Vector index and indexing worker pending. |
| **NFR-025** | Observability | Correlation ID, auth outcome, retrieval count logged without secrets | S | **Partial** | Security logger records access denials | Correlation ID middleware pending. |
| **NFR-026** | Cost Control | Enforce per-workspace limits and show quota message | S | **Missing** | None | Quota enforcement service pending. |
| **NFR-027** | Portability | Runs from containers with documented config | S | **Done** | `docker-compose.yml` for PostgreSQL 16 | Fully satisfied in MVP. |
| **NFR-028** | Extensibility | AI provider accessed through abstraction | S | **Done** | `AIProvider` ABC with `MockAIProvider` and `OpenAIProvider` | Fully satisfied in MVP. |
| **NFR-029** | Documentation | Deliver user, admin, API, deployment guides | S | **Pending** | OpenAPI generated; user guide pending | Pending documentation deliverables. |

---

## 4. Old-to-New Requirements & Acceptance Test Mapping

The existing MVP was constructed against **SRS v1.0** (34 FRs, 12 Acceptance Tests). **SRS v2.0** re-baselines the project across 14 modules (123 FRs, 25 Acceptance Tests). The following mapping establishes how existing baseline tests trace to new SRS v2.0 requirements.

### 4.1 Acceptance Test Mapping (Old AT-01..AT-12 → New AT-01..AT-25)

| Old Test ID | Old Scope / Description | New SRS v2.0 AT ID | Related New FRs | Baseline Test Proving It | Status |
|:---|:---|:---|:---|:---|:---|
| **AT-01** | User registration, password validation, and JWT login | **AT-02** | FR-001, FR-004 | `test_auth.py`, `test_auth_rbac_acceptance.py::test_fixed_1_valid_login_succeeds` | **PASS** |
| **AT-02** | Automatic personal workspace provisioning on signup | **No equivalent** (subsumed by UC-02) | FR-006 | `test_auth.py::test_register_user_success`, `test_workspaces.py` | **PASS** |
| **AT-03** | Team workspace creation, member invitation, and RBAC | **AT-01**, **AT-03** | FR-007, FR-008, FR-009 | `test_auth_rbac_acceptance.py::test_fixed_4`, `test_workspaces.py::test_add_and_update_member` | **PASS** |
| **AT-04** | Knowledge creation (v1) and editing (v2) | **AT-04**, **AT-05** | FR-013, FR-031 | `test_knowledge.py::test_1`, `test_knowledge_management.py::test_km01`, `km03` | **PASS** |
| **AT-05** | Version immutability (v1 content unchanged after v2) | **AT-05** | FR-031, FR-032, FR-033 | `test_version_history_acceptance.py::test_3_verify_v1_content_remains_unchanged` | **PASS** |
| **AT-06** | Point-in-time / as-of historical version retrieval | **AT-06** | FR-036, FR-059 | `test_version_history_acceptance.py::test_4_and_5_request_history_before_v2_timestamp_returns_v1_only` | **PASS** |
| **AT-07** | Decision record creation and evidence attachment | **AT-08** | FR-039, FR-040, FR-050 | `test_decisions.py::test_dm_01`, `test_dm_04`, `test_decision_provenance.py::test_dr01`, `dr03` | **PASS** |
| **AT-08** | Decision provenance and status change audit logging | **AT-08**, **AT-09** | FR-042, FR-048, FR-050, FR-117 | `test_decisions.py::test_dm_07`, `test_dm_10`, `test_decision_provenance.py::test_dr04`, `dr05` | **PASS** |
| **AT-09** | Stale record detection via overdue review date | **AT-22** | FR-107, FR-108 | `test_stale_conflict_acceptance.py::test_1_overdue_review_date_produces_stale_indicator` | **PASS** |
| **AT-10** | Conflict candidate suggestions and action review flow | **AT-17** | FR-078, FR-079, FR-082 | `test_stale_conflict_acceptance.py::test_3_conflict_candidate_is_labelled_as_suggestion`, `test_4` | **PASS** |
| **AT-11** | Grounded AI question answering with citations & fallback | **AT-13**, **AT-14**, **AT-15** | FR-065, FR-066, FR-067, FR-074 | `test_ai_acceptance.py::test_1`, `test_2`, `test_3`, `test_6` | **PASS** |
| **AT-12** | Cross-workspace isolation in search & AI retrieval | **AT-01**, **AT-12** | FR-009, FR-010, FR-058, FR-072 | `test_knowledge_management.py::test_km06`, `test_ai_acceptance.py::test_4`, `test_5` | **PASS** |

### 4.2 Old FR-001..FR-034 Mapping to New SRS v2.0 Functional Requirements

| Old FR ID | Old Functional Requirement Scope | New SRS v2.0 FR ID(s) | New Module | Mapping Status / Relationship |
|:---|:---|:---|:---:|:---|
| **Old FR-001** | User registration with email, full name, and password | **FR-002** | M1 | Direct equivalent (v2.0 adds email verification before sign-in) |
| **Old FR-002** | User authentication with email and password returning JWT | **FR-001** | M1 | Direct equivalent (v2.0 adds audit event logging for failed attempts) |
| **Old FR-003** | Password validation and rejection of invalid credentials | **FR-001** | M1 | Subsumed into FR-001 authentication rejection criteria |
| **Old FR-004** | Automatic personal workspace provisioning on registration | **FR-006** | M1 | Subsumed into FR-006 personal workspace creation |
| **Old FR-005** | Team workspace creation by authenticated user | **FR-006** | M1 | Subsumed into FR-006 team workspace creation |
| **Old FR-006** | Workspace member invitation and role assignment (Owner, Editor, Viewer) | **FR-007**, **FR-008** | M1 | Direct equivalent (v2.0 adds Admin role to matrix) |
| **Old FR-007** | Workspace authorization evaluation and access denial on failure | **FR-009**, **FR-010** | M1 | Direct equivalent (v2.0 broadens evaluation to search, traversal, AI) |
| **Old FR-008** | Knowledge item creation with title, content, workspace_id (version 1) | **FR-013** | M2 | Direct equivalent (v2.0 adds notebook_id, author_id, status) |
| **Old FR-009** | Knowledge item tagging and tag filtering | **FR-018** | M2 | Direct equivalent (v2.0 adds tag rename/merge/delete) |
| **Old FR-010** | Source reference recording on knowledge items | **FR-048** | M4 | Re-expressed as structured `ProvenanceRecord` in M4 |
| **Old FR-011** | Knowledge item editing creates a new immutable version (v2) | **FR-031** | M3 | Direct equivalent |
| **Old FR-012** | Version immutability: prior versions cannot be overwritten | **FR-031** | M3 | Subsumed into FR-031 immutability invariants |
| **Old FR-013** | Chronological version history retrieval for a knowledge item | **FR-032** | M3 | Direct equivalent (v2.0 adds actor and change summary) |
| **Old FR-014** | Point-in-time ("as-of") historical version retrieval by timestamp cutoff | **FR-036**, **FR-059** | M3, M6 | Direct equivalent (FR-036 item level, FR-059 search level) |
| **Old FR-015** | Version comparison (diff) highlighting additions and deletions | **FR-033** | M3 | Direct equivalent |
| **Old FR-016** | Decision record creation with question, outcome, rationale, status, date | **FR-039** | M4 | Direct equivalent |
| **Old FR-017** | Validation: required decision fields cannot be empty | **FR-039** | M4 | Subsumed into FR-039 validation rules |
| **Old FR-018** | Link accessible knowledge versions as evidence to a decision | **FR-040** | M4 | Direct equivalent |
| **Old FR-019** | Rejection of inaccessible or cross-workspace evidence references | **FR-040** | M4 | Subsumed into FR-040 cross-workspace isolation rule |
| **Old FR-020** | Retrieval and display of linked evidence records for a decision | **FR-050** | M4 | Direct equivalent (v2.0 expands to navigable provenance view) |
| **Old FR-021** | Decision provenance: record creator and recorded_at timestamp | **FR-048**, **FR-050** | M4 | Subsumed into FR-048 and FR-050 provenance display |
| **Old FR-022** | Decision status lifecycle transitions (proposed, active, superseded, revoked) | **FR-042** | M4 | Direct equivalent (v2.0 adds under review status) |
| **Old FR-023** | Audit logging of decision status transitions with actor, reason, timestamp | **FR-042**, **FR-117** | M4, M14 | Direct equivalent (FR-042 status event, FR-117 audit log) |
| **Old FR-024** | Decision history preservation across changes (no loss of prior state) | **FR-042**, **FR-091** | M4, M10 | Direct equivalent (FR-042 events, FR-091 evolution history) |
| **Old FR-025** | Set review date on knowledge item or decision | **FR-107** | M12 | Direct equivalent |
| **Old FR-026** | Automatic stale record indicator when review date is overdue | **FR-108** | M12 | Direct equivalent (v2.0 adds trigger on source changes) |
| **Old FR-027** | Conflict candidate record generation between conflicting statements | **FR-078** | M8 | Direct equivalent (v2.0 contradiction detection) |
| **Old FR-028** | Conflict candidates stored as suggestions; never auto-modify source facts | **FR-079** | M8 | Direct equivalent |
| **Old FR-029** | Review action flow: confirm, dismiss, or defer conflict flag with rationale | **FR-082**, **FR-110** | M8, M12 | Direct equivalent (FR-082 for contradiction, FR-110 for queue) |
| **Old FR-030** | Grounded AI question answering based on retrieved workspace records | **FR-065** | M7 | Direct equivalent |
| **Old FR-031** | Citations in AI answers link to accessible, retrieved source records | **FR-065**, **FR-066** | M7 | Direct equivalent (FR-066 adds runtime validation) |
| **Old FR-032** | Insufficient evidence response when retrieved evidence cannot support query | **FR-067** | M7 | Direct equivalent |
| **Old FR-033** | Cross-workspace isolation in AI retrieval (unauthorized records excluded) | **FR-010**, **FR-072** | M1, M7 | Direct equivalent (FR-010 data boundary, FR-072 provider payload) |
| **Old FR-034** | Controlled error and graceful fallback when external AI provider fails | **FR-074** | M7 | Direct equivalent (core features remain available) |

---

## 5. Architectural Conflicts & Recommended Resolutions

### Conflict 1: Audit Event Model Scope (Decision-Only vs. System-Wide)
- **Current Code:** `AuditEvent` table has `entity_id: uuid.UUID = Field(foreign_key="decision_record.id")` and `decision: DecisionRecord = Relationship(...)`. It can only record events for decision records.
- **SRS v2.0 Requirement (FR-117, FR-001, FR-007, FR-009, FR-118):** Audit log must record all successful and denied security-sensitive actions: authentication failures, membership changes, export actions, knowledge edits, and access denials across the workspace.
- **Recommended Resolution:** In Task 1 migration, evolve `AuditEvent` into a polymorphic table:
  - Add `target_type: str` (e.g., `"decision"`, `"workspace"`, `"knowledge"`, `"auth"`, `"export"`).
  - Make `entity_id` a standalone indexed UUID without a rigid foreign key constraint to `decision_record.id`.
  - Maintain backwards compatibility so existing decision audit history endpoints (`GET /decisions/{id}/history`) continue to filter by `entity_id == decision_id` without breaking baseline tests.

### Conflict 2: Workspace Roles (Missing "Admin" Role)
- **Current Code:** `WorkspaceRole` enum in `backend/app/models/workspace.py` contains only `OWNER = "owner"`, `EDITOR = "editor"`, `VIEWER = "viewer"`.
- **SRS v2.0 Requirement (FR-008):** System shall provide roles `Owner`, `Admin`, `Editor`, and `Viewer` with a documented permission matrix.
- **Recommended Resolution:**
  - Add `ADMIN = "admin"` to `WorkspaceRole` enum.
  - Update `ROLE_HIERARCHY`:
    ```python
    ROLE_HIERARCHY = {
        WorkspaceRole.VIEWER.value: 10,
        WorkspaceRole.EDITOR.value: 20,
        WorkspaceRole.ADMIN.value: 25,
        WorkspaceRole.OWNER.value: 30,
    }
    ```
  - Admins can manage members (FR-007), export data (FR-118), and configure workspace AI policy (FR-120), while only Owner can delete or transfer the workspace.

### Conflict 3: Knowledge Versioning Architecture (Single-Table Lineage vs. Separate Table)
- **Current Code:** A knowledge "version" is a separate `KnowledgeItem` row linked by `root_item_id`, `version_number`, `superseded_by_id`, `valid_from/valid_until`. `KnowledgeVersion = KnowledgeItem` is an alias.
- **SRS v2.0 Model (Figure 5):** Mentions a conceptual `KnowledgeItem` container with separate `KnowledgeVersion` rows.
- **Directive:** Standing rules state: *"Edits create new versions; history is never overwritten. Existing model: a version is a KnowledgeItem row linked by root_item_id/version_number/superseded_by_id — keep it."*
- **Recommended Resolution:** Retain the single-table lineage model. It already satisfies immutable version preservation (FR-031), diff comparisons (FR-033), and point-in-time as-of retrieval (FR-036). Formalize this in **ADR-001**.

### Conflict 4: Content Classification & Provenance Labels
- **Current Code:** `ReviewFlag.is_suggestion: bool` marks conflict suggestions. Notes and decisions lack content provenance classification.
- **SRS v2.0 Requirement (FR-049):** Content must be explicitly labelled as `user-authored`, `imported`, `extracted`, `AI-generated suggestion`, or `user-confirmed`.
- **Recommended Resolution:** Add `content_class: str = Field(default="user-authored")` to `KnowledgeItem` and `DecisionRecord`, and create a `ProvenanceRecord` table (FR-048) in migration.

### Conflict 5: Concurrent Editing Conflict Detection
- **Current Code:** Updates create a new version without verifying if the edit was based on the latest version (`last write wins`).
- **SRS v2.0 Requirement (FR-030, NFR-019):** System shall detect concurrent edits of the same note and warn the later saver with a conflict prompt instead of silently overwriting.
- **Recommended Resolution:** Accept `base_version_number: int` in `KnowledgeItemUpdate`. If the current latest version exceeds `base_version_number`, return HTTP 409 Conflict with the current latest content and diff.

### Conflict 6: Linking & Relationships (Evidence vs. Knowledge Graph)
- **Current Code:** Only `EvidenceReference` exists, linking decisions to knowledge item versions.
- **SRS v2.0 Requirement (FR-051 to FR-057):** First-class `KnowledgeRelationship` supporting typed links (`supports`, `contradicts`, `supersedes`, `derived-from`, `depends-on`, `relates-to`) between notes, decisions, tasks, and projects.
- **Recommended Resolution:** Introduce a general `KnowledgeRelationship` table. Existing evidence references can remain or bridge seamlessly into this table.

---

## 6. Proposed Architecture Decision Records (ADRs)

Per Task 0 requirement 4d, the following 6 proposed ADRs are documented with 2 options and a recommended resolution each. None are implemented during Phase 0.

### ADR-001: Notebooks Model (FR-017)
- **Context:** Notes need hierarchical organization into nested notebooks (folders) with parent-child relationships within a workspace.
- **Option 1 (Adjacency List):** Add a `Notebook` table with `id: UUID`, `workspace_id: UUID`, `name: str`, and self-referencing `parent_id: Optional[UUID] = Field(foreign_key="notebook.id")`. Hierarchical trees are traversed via simple recursive queries or fetched in a flat list and reconstructed into a tree in the client.
- **Option 2 (Materialized Path / Closure Table):** Store a materialized path string (e.g. `/root/subfolder/`) or a dedicated closure table `NotebookClosure` (`ancestor_id`, `descendant_id`, `depth`).
- **Recommendation:** **Option 1 (Adjacency List).** For personal and small-team PKM notebooks, nesting depth rarely exceeds 4–5 levels. Adjacency lists are clean in SQLModel, straightforward to migrate, impose zero dual-write synchronization bugs when moving or renaming folders, and avoid complex table overhead.

### ADR-002: Rich-Text Editor & Urdu RTL Layout (FR-014, FR-015, NFR-015)
- **Context:** The current frontend provides only a basic plaintext `<textarea>`. FR-014 requires rich text (headings, lists, checklists, tables, code blocks, hyperlinks, inline images) and bidirectional RTL text support for Urdu.
- **Option 1 (TipTap / ProseMirror):** Headless, modular ProseMirror wrapper designed for React. Supports custom extensions, markdown shortcuts, JSON/HTML/Markdown serialization, and native RTL attributes (`dir="auto"` or `dir="rtl"`).
- **Option 2 (Lexical):** Meta's extensible React text editor framework. Highly performant but has a steeper learning curve and less mature ecosystem for tables and ready-made markdown import/export.
- **Recommendation:** **Option 1 (TipTap).** TipTap fits React 19 cleanly, provides out-of-the-box extensions for tables, checklists, code syntax blocks, markdown shortcuts (FR-015), and robust RTL support for Urdu text without custom DOM surgery.

### ADR-003: Background Jobs & Indexing Pipeline (FR-064, FR-080)
- **Context:** Search indexing, vector generation, and review rule evaluation need to occur within <= 60s of record edits or permission revocations (FR-064) without blocking API response times.
- **Option 1 (FastAPI BackgroundTasks & Internal Polling Task):** Use FastAPI's native `BackgroundTasks` for post-request work and an async worker loop for scheduled staleness checks. Zero extra infrastructure dependencies.
- **Option 2 (External Distributed Queue with Redis + Celery / ARQ):** Introduce Redis and Celery or ARQ worker processes to handle background tasks.
- **Recommendation:** **Option 1 for Release 1**, with an upgrade path to ARQ in Release 2. In Release 1, background workloads are light (audit persistence, index updates, staleness flags). Running without Redis avoids adding external container dependencies while Docker is optional or in local development.

### ADR-004: Vector Indexing Strategy (FR-060, FR-064, NFR-024)
- **Context:** Release 2 introduces semantic search and grounded AI retrieval. Embeddings must be stored, searched via cosine similarity, and strictly partitioned by workspace authorization.
- **Option 1 (PostgreSQL pgvector extension):** Update PostgreSQL image in `docker-compose.yml` to `pgvector/pgvector:pg16`. Store embeddings in a derived `embedding` table joined to `knowledge_item.id`.
- **Option 2 (Standalone Vector Database like Chroma / Qdrant):** Run a dedicated vector database service alongside PostgreSQL.
- **Recommendation:** **Option 1 (pgvector).** Keeps PostgreSQL as the single authoritative transactional store. Ensures embeddings and relational authorization checks execute in the same transactional queries, eliminating dual-write out-of-sync risks and simplifying backup and restore drills.

### ADR-005: General Append-Only Audit Log (FR-117, NFR-020)
- **Context:** Currently, `AuditEvent` is restricted to decision records via a strict foreign key to `decision_record.id`. FR-117 mandates a system-wide audit trail covering authentication, membership mutations, access denials, and exports.
- **Option 1 (Polymorphic AuditEvent Table):** Evolve `AuditEvent` by replacing the rigid `foreign_key="decision_record.id"` with `target_type: str` and `target_id: Optional[UUID]`. Application role write permissions only (no UPDATE or DELETE routes).
- **Option 2 (Domain-Specific Audit Tables):** Create separate tables: `AuthAuditEvent`, `WorkspaceAuditEvent`, `KnowledgeAuditEvent`, and keep `DecisionAuditEvent`.
- **Recommendation:** **Option 1 (Polymorphic AuditEvent Table).** A single append-only audit trail allows unified export (FR-118), centralized audit log queries, and simpler compliance reporting, while preserving full backwards compatibility for decision history endpoints.

### ADR-006: Knowledge Graph Visualization Library (FR-056, NFR-004)
- **Context:** FR-056 requires an interactive graph view with filters by type, tag, time, and status, rendering up to 200 nodes within 3 seconds (NFR-004).
- **Option 1 (Cytoscape.js or Vis-Network):** Canvas/WebGL-based graph visualization engines with built-in physics layout algorithms (force-directed, circular, hierarchical) and node clustering.
- **Option 2 (SVG-based D3.js custom graph):** Custom SVG rendering using D3 force simulation.
- **Recommendation:** **Option 1 (Cytoscape.js / Vis-Network).** Canvas-based rendering easily satisfies NFR-004 (< 3 seconds for 200 nodes) without DOM performance degradation, offering native zoom, pan, and node-click navigation.

---

## 7. Proposed Task Order for Release 1

Release 1 spans Sprints S4–S8 in the SDP. To maintain tight, verified progress with zero test breakage, the work is broken into small, discrete tasks (each <= ~1 day), each targeting specific FR IDs:

| Task ID | Task Name | Module | Target FRs | In Scope (1 Sentence) | Out of Scope | Data Model Change | Done Criteria |
|:---|:---|:---:|:---|:---|:---|:---:|:---|
| **Task 1** | General Append-Only Audit Log | M14 | FR-117 | Make `AuditEvent` polymorphic and record all access denials and auth failures. | Frontend, Search, AI | Yes (Alembic migration for polymorphic `AuditEvent`) | Denied requests and auth events produce immutable DB audit records; decision audit history remains passing. |
| **Task 2** | Roles & Permission Matrix | M1 | FR-007, FR-008, FR-009 | Add `ADMIN` role, hierarchy levels, and audited membership management. | Frontend, AI, Search | Yes (Alembic migration: add `admin` to `WorkspaceRole`) | Non-admin members cannot change roles; admin can invite/remove; all mutations audited; existing RBAC tests pass. |
| **Task 3** | Private Records & Delegated Access | M1 | FR-011 | Add `is_private` flag to notes and decisions, restricting visibility to owner and explicit delegates. | Frontend, Search, AI | Yes (Alembic migration: `is_private` column) | Private records never appear in unauthorized queries; negative tests pass. |
| **Task 4** | Notebooks & Normalized Tags | M2 | FR-017, FR-018 | Add hierarchical `Notebook` model and normalized `Tag`/`ItemTag` tables with move/rename/filter. | Editor UI, Attachments, AI | Yes (Alembic migration: `Notebook`, `Tag`, `ItemTag`) | Notes can be moved between nested notebooks; tags can be renamed and filtered; tests pass. |
| **Task 5** | Optimistic Concurrency Control | M2 | FR-030, NFR-019 | Detect conflicting concurrent edits using `base_version_number` and return HTTP 409 Conflict. | Frontend merge UI, Autosave | No (uses existing `version_number`) | Saving on a stale version returns HTTP 409 with diff payload; normal saves increment version. |
| **Task 6** | Version Restore & Bidirectional Supersession | M3 | FR-034, FR-037 | Allow restoring an earlier version as a new version and maintain bidirectional successor/predecessor links. | Frontend diff UI | Yes (Alembic migration: `predecessor_id` column) | Restoring v1 creates v3 identical to v1; both records link to each other; history is never rewritten. |
| **Task 7** | Decision Alternatives & Provenance Classes | M4 | FR-041, FR-049, FR-050 | Add structured alternatives and rejected reasons to decisions, plus `content_class` labels. | AI suggestions, PDF export | Yes (Alembic migration: `alternatives`, `rejected_reasons`, `content_class`) | Alternatives recorded without inference; content class visible; provenance trace resolves. |
| **Task 8** | Typed Links, Wiki-Links & Backlinks | M5 | FR-051, FR-052, FR-053 | Implement `KnowledgeRelationship` for typed links, parse `[[wiki-links]]`, and resolve backlinks with placeholders. | Canvas graph UI, AI suggestions | Yes (Alembic migration: `KnowledgeRelationship`) | Explicit links and wiki-links resolve; restricted target nodes return non-disclosing placeholders. |
| **Task 9** | Multi-Entity Keyword & Time-Filtered Search | M6 | FR-058, FR-059 | Unified search endpoint across notes and decisions with time cutoff and metadata filters. | Semantic / vector search | No (query service enhancement) | Results filtered by workspace, tags, status, and recorded cutoff; post-cutoff versions excluded. |
| **Task 10** | Basic Tasks & Decision Completeness | M11, M9 | FR-096, FR-085, FR-107 | Implement `Task` entity linked to source records, and decision completeness validation rules. | Kanban board, Due date reminders | Yes (Alembic migration: `Task` table) | Tasks created with links to notes/decisions; incomplete decisions flag missing evidence/rationale. |
| **Task 11** | Frontend Integration Pass | M1–M5, M11 | FR-014, FR-017, FR-096 | Wire frontend pages for notebooks tree, TipTap rich text, task list, and decision alternatives. | Release 2 features | No | Vitest tests pass; forms and lists reflect new backend endpoints. |
| **Task 12** | Release 1 Gate Review | All R1 | AT-01..AT-12 | Execute full acceptance test suite (AT-01..AT-12) and document verification report. | Release 2 tasks | No | All R1 acceptance tests pass; test integrity guard clean. |

---

## 8. Conclusion & Gate Readiness

**Phase 0 Audit is Complete.**
- No application code, existing tests, migrations, or configurations were modified.
- All 16 baseline files in `acceptance_guard/manifest.json` are intact and verified with matching SHA256 hashes.
- 79 backend tests and 13 frontend tests pass with 0 errors.
- The codebase is clean, well-tested, and prepared for Task 1 (General Append-Only Audit Log) upon user approval of this gap analysis and implementation plan.
