# Gap Analysis & Verification Status (SRS v2.0 vs. `decision-knowledge-mvp`)

**Date:** 2026-12-03  
**Branch:** `srs-v2`  
**Supervising Baseline:** `SRS_Smart_Note_Taking_PKM_v2.0` (123 FRs, 29 NFRs, 25 ATs across Modules M1–M14)  

---

## 1. Executive Summary & Overall Totals

This document refreshes the Phase 0 audit after completing Blocks B1–B7 and Modules M5–M14. Status rules:
- **Done:** Implemented in code **and** verified by automated tests executed in this session.
- **Partial:** Core functionality implemented and tested, with documented sub-capabilities or role/UI parts unimplemented.
- **Missing:** Not implemented (or intentionally skipped per scope).

### Overall Counts
- **Functional Requirements (`FR-001`..`FR-123`, total 123):**
  - **Done:** 67 (54.5%)
  - **Partial:** 13 (10.6%)
  - **Missing:** 43 (35.0%)
- **Non-Functional Requirements (`NFR-001`..`NFR-029`, total 29):**
  - **Done:** 11 (37.9%)
  - **Partial:** 7 (24.1%)
  - **Missing / Unverified (load/usability/ops drills):** 11 (37.9%)

### Module Summary Table (FR-001..FR-123)

| Module | Name | Total FRs | Done | Partial | Missing | Done % |
|---|---|---:|---:|---:|---:|---:|
| M1 | Identity, Auth, Workspaces & Access | 12 | 4 | 3 | 5 | 33.3% |
| M2 | Rich Note Capture & Notebooks | 18 | 8 | 2 | 8 | 44.4% |
| M3 | Immutable Versioning & Temporal History | 8 | 7 | 1 | 0 | 87.5% |
| M4 | Decision Records & Provenance | 12 | 4 | 4 | 4 | 33.3% |
| M5 | Knowledge Graph & Linking | 7 | 5 | 0 | 2 | 71.4% |
| M6 | Search & Retrieval | 7 | 2 | 2 | 3 | 28.6% |
| M7 | Grounded AI Assistant | 13 | 9 | 0 | 4 | 69.2% |
| M8 | Contradiction Detection | 7 | 7 | 0 | 0 | 100.0% |
| M9 | Knowledge Gap Identification | 6 | 4 | 0 | 2 | 66.7% |
| M10 | Idea & Decision Evolution Tracking | 5 | 2 | 1 | 2 | 40.0% |
| M11 | Task & Project Conversion | 11 | 9 | 1 | 1 | 81.8% |
| M12 | Staleness & Review Workflows | 6 | 3 | 0 | 3 | 50.0% |
| M13 | Dashboard & Analytics | 4 | 2 | 0 | 2 | 50.0% |
| M14 | Audit, Export & Governance | 7 | 1 | 0 | 6 | 14.3% |
| **Total** | **All Modules (M1–M14)** | **123** | **67** | **13** | **43** | **54.5%** |

---

## 2. Functional Requirements Matrix (`FR-001`..`FR-123`)

### M1 — Identity, Auth, Workspaces & Access (`FR-001`..`FR-012`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-001 | Done | [auth.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/auth.py), [auth_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/auth_service.py); `test_auth.py::test_login_success`, `test_auth_rbac_acceptance.py::test_fixed_1_valid_login_succeeds`, `test_audit_log.py::test_login_failure_wrong_password_persists_audit_and_redacts_logger` |
| FR-002 | Partial | [auth.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/auth.py); `test_auth.py::test_register_user_success` (registration implemented; email verification token flow missing) |
| FR-003 | Missing | Password reset token flow not implemented |
| FR-004 | Missing | Server-side JWT revocation/blocklist on logout not implemented |
| FR-005 | Missing | User profile preferences (theme/default workspace/notifications) not implemented |
| FR-006 | Done | [workspaces.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/workspaces.py); `test_workspaces.py::test_create_team_workspace`, `test_workspaces.py::test_list_workspaces_shows_personal_workspace` |
| FR-007 | Partial | [workspace_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/workspace_service.py); `test_workspaces.py::test_add_and_update_member`, `test_audit_log.py::test_workspace_and_member_lifecycle_creates_audit_events` (Owner membership management audited; Admin role not implemented) |
| FR-008 | Partial | [deps.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/core/deps.py); `test_workspaces.py::test_viewer_permission_restriction` (Owner/Editor/Viewer enforced; Admin role pending) |
| FR-009 | Done | [deps.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/core/deps.py); `test_auth_rbac_acceptance.py::test_fixed_4_workspace_a_users_cannot_read_workspace_b_records`, `test_audit_log.py::test_denial_403_and_404_persists_after_http_exception` |
| FR-010 | Done | [search_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/search_service.py), [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py), [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_workspaces.py::test_workspace_isolation_non_member`, `test_search.py::test_search_authorization_viewer_outsider_and_cross_workspace` |
| FR-011 | Missing | Per-record `is_private` visibility & delegate sharing not implemented |
| FR-012 | Missing | Optional TOTP two-factor authentication not implemented |

### M2 — Rich Note Capture & Notebooks (`FR-013`..`FR-030`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-013 | Done | [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/knowledge.py), [knowledge_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/knowledge_service.py); `test_knowledge.py`, `test_version_history_acceptance.py::test_1_create_version_v1` |
| FR-014 | Done | [content_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/content_service.py), [PageEditor.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageEditor.jsx); `test_page_content.py::test_derive_text_all_blocks_urdu_and_wiki_links`, `frontend/src/test/page_editor.test.jsx` (TipTap rich-text editor with `content_json`, derived plain `content`, and RTL `dir="auto"` Urdu support) |
| FR-015 | Missing | Markdown import/export not implemented |
| FR-016 | Done | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [PageEditor.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageEditor.jsx); `test_page_content.py::test_draft_overwrite_and_author_only_isolation`, `frontend/src/test/page_editor.test.jsx` (1.5s debounced draft autosave + Ctrl+S/60s idle version commit) |
| FR-017 | Done | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [PageTree.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageTree.jsx); `test_notebooks_pages.py`, `test_notebook_flow.py`, `frontend/src/test/notebooks_tree.test.jsx` |
| FR-018 | Partial | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [KnowledgeDetailPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/KnowledgeDetailPage.jsx); `test_tags_templates.py::test_tags_update_without_empty_version_and_tree_filter` (tag chips & tree/search filtering work; workspace-wide tag rename/merge deferred) |
| FR-019 | Done | [template_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/template_service.py), [PageTree.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageTree.jsx); `test_tags_templates.py::test_templates_list_and_copy_does_not_mutate_template`, `frontend/src/test/templates_attachments.test.jsx` |
| FR-020 | Done | [attachment_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/attachment_service.py), [storage_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/storage_service.py), [AttachmentsPanel.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/AttachmentsPanel.jsx); `test_attachments.py`, `frontend/src/test/templates_attachments.test.jsx` (local-disk attachments up to 5 MB) |
| FR-021..FR-024 | Missing | PDF/DOCX text extraction, bulk file import, web clipper, OCR, voice transcription not implemented |
| FR-025 | Done | [notebooks.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/notebooks.py); `test_tags_templates.py`, `test_attachments.py`, `test_notebook_flow.py` |
| FR-026 | Partial | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [PageTree.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageTree.jsx); `test_notebooks_pages.py::test_archive_restore_preserves_history_and_audit_entries`, `test_page_history_restore.py::test_archived_pages_list_and_restore_page` (archive & restore page implemented; pin/favourite not implemented) |
| FR-027..FR-029 | Missing | Bulk operations, comments/@mentions, per-note sharing not implemented |
| FR-030 | Done | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [PageEditor.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageEditor.jsx); `test_page_content.py::test_versions_hash_dedup_draft_cleanup_and_two_session_conflict_409`, `frontend/src/test/page_editor.test.jsx` (`base_version_number` 409 conflict protection + UI banner) |

### M3 — Immutable Versioning & Temporal History (`FR-031`..`FR-038`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-031 | Done | [knowledge_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/knowledge_service.py); `test_version_history_acceptance.py::test_2_update_the_item_and_create_v2`, `test_3_verify_v1_content_remains_unchanged`, `test_audit_log.py::test_knowledge_lifecycle_creates_audit_events` |
| FR-032 | Done | [knowledge_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/knowledge_service.py), [evolution_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/evolution_service.py); `test_version_history_acceptance.py::test_complete_version_history_and_historical_retrieval_flow`, `test_evolution.py::test_note_evolution_ordering_and_all_event_types` |
| FR-033 | Done | [knowledge_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/knowledge_service.py), [KnowledgeDetailPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/KnowledgeDetailPage.jsx); `test_knowledge_management.py` |
| FR-034 | Done | [notebook_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/notebook_service.py), [PageHistoryPanel.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/PageHistoryPanel.jsx); `test_page_history_restore.py::test_restore_version_creates_new_version_preserves_history_and_checks_auth`, `test_notebook_flow.py`, `frontend/src/test/page_history.test.jsx` |
| FR-035 | Partial | [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/knowledge.py), [contradiction_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/contradiction_service.py); `test_contradiction_rules.py::test_temporal_guard_prevents_flagging_separated_intervals_or_supersession` (`valid_from`/`valid_until` exist; explicit validation UI/endpoint missing) |
| FR-036 | Done | [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/knowledge.py); `test_version_history_acceptance.py::test_4_and_5_request_history_before_v2_timestamp_returns_v1_only`, `test_6_and_7_request_history_after_v2_timestamp_returns_latest_version` |
| FR-037 | Done | [knowledge_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/knowledge_service.py), [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py); `test_version_history_acceptance.py`, `test_evolution.py::test_decision_evolution_ordering_supersession_and_highlights` |
| FR-038 | Done | [search_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/search_service.py), [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_search.py::test_search_as_of_cutoff_never_returns_later_versions`, `test_ai_citations.py::test_fr068_scope_filters_and_time_cutoff_never_returns_later_versions` |

### M4 — Decision Records & Provenance (`FR-039`..`FR-050`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-039 | Done | [decision.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/decision.py), [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py); `test_decisions.py`, `test_decision_provenance.py` |
| FR-040 | Done | [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py); `test_decision_provenance.py` |
| FR-041 | Missing | Structured alternatives & rejected-option reasoning fields not implemented |
| FR-042 | Done | [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py); `test_decisions.py`, `test_evolution.py::test_decision_evolution_ordering_supersession_and_highlights` |
| FR-043 | Missing | Decision participants/approvers list not implemented |
| FR-044 | Partial | [gap_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/gap_service.py); `test_gap_rules.py::test_decision_completeness_detects_missing_and_complete_cases` (`decision_date` checked; dedicated assumptions/constraints fields missing) |
| FR-045 | Missing | Decision draft creation from selected note text not implemented |
| FR-046 | Partial | [decisions.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/decisions.py); `test_decisions.py` (status filter supported; owner/tag/date filters missing) |
| FR-047 | Missing | ADR Markdown/PDF export not implemented |
| FR-048 | Partial | [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/knowledge.py); `source_references` stored; dedicated `ProvenanceRecord` table not implemented |
| FR-049 | Partial | [contradiction.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/contradiction.py), [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); suggestions/summaries labelled; general authorship class badge not on all records |
| FR-050 | Done | [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py), [evolution_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/evolution_service.py); `test_decision_provenance.py`, `test_evolution.py` |

### M5 — Knowledge Graph & Linking (`FR-051`..`FR-057`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-051 | Done | [graph.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/graph.py), [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py), [LinksPanel.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/LinksPanel.jsx); `test_links.py::test_create_list_delete_explicit_typed_links_and_uniqueness`, `links.test.jsx` |
| FR-052 | Done | [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py), [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/knowledge.py); `test_links.py::test_wiki_link_create_and_remove_on_edit_plus_backlinks`, `links.test.jsx` |
| FR-053 | Done | [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py); `test_links.py::test_links_authorization_viewer_outsider_and_cross_workspace`, `test_graph.py::test_graph_and_impact_non_disclosing_placeholders_at10` |
| FR-054 | Missing | AI link suggestions skipped per scope |
| FR-055 | Missing | Concept extraction skipped per scope |
| FR-056 | Done | [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py), [GraphPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/GraphPage.jsx); `test_graph.py::test_graph_reuses_existing_edges_and_applies_filters_and_limit` |
| FR-057 | Done | [graph_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/graph_service.py), [LinksPanel.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/LinksPanel.jsx); `test_graph.py::test_impact_analysis_direct_neighbours_and_relationship_paths`, `links.test.jsx` |

### M6 — Search & Retrieval (`FR-058`..`FR-064`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-058 | Done | [search_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/search_service.py), [SearchPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/SearchPage.jsx); `test_search.py::test_search_filters_latest_only_snippet_and_pagination`, `search.test.jsx` |
| FR-059 | Done | [search_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/search_service.py); `test_search.py::test_search_as_of_cutoff_never_returns_later_versions` |
| FR-060 | Missing | Semantic retrieval / embeddings skipped per scope |
| FR-061 | Partial | [search_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/search_service.py); `test_search.py` (`<mark>` keyword snippets implemented; semantic ranking skipped) |
| FR-062 | Missing | Related-notes panel not implemented |
| FR-063 | Missing | Saved searches & recent queries not implemented |
| FR-064 | Partial | Live SQL queries reflect edits/revocations immediately; embedding index not implemented |

### M7 — Grounded AI Assistant (`FR-065`..`FR-077`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-065 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_acceptance.py::test_1_supported_question_returns_evidence_based_answer`, `test_2_citations_link_to_real_accessible_records` |
| FR-066 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_citations.py::test_at16_malicious_foreign_citation_removed_or_fails_safely`, `ai_hardening.test.jsx` |
| FR-067 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_acceptance.py::test_3_unsupported_question_produces_insufficient_evidence_response` |
| FR-068 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py), [AIAssistantPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/AIAssistantPage.jsx); `test_ai_citations.py::test_fr068_scope_filters_and_time_cutoff_never_returns_later_versions`, `ai_hardening.test.jsx` |
| FR-069 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py), [ai.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/ai.py); `test_ai_citations.py::test_fr069_summarize_labelled_ai_generated_with_citations` |
| FR-070 | Missing | AI tag/title suggestion not implemented |
| FR-071 | Missing | Multi-turn conversation threads not implemented |
| FR-072 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider`, `test_ai_citations.py::test_fr072_policy_off_sends_nothing_and_fr074_outage_keeps_core_features` |
| FR-073 | Missing | Per-workspace query/token quota limits not implemented |
| FR-074 | Done | [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_acceptance.py::test_6_ai_provider_failure_produces_a_controlled_error`, `test_ai_citations.py::test_fr072_policy_off_sends_nothing_and_fr074_outage_keeps_core_features` |
| FR-075 | Done | [ai.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/ai.py), [AIAssistantPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/AIAssistantPage.jsx); `test_ai_citations.py::test_fr075_fr076_interaction_log_feedback_and_authorization`, `ai_hardening.test.jsx` |
| FR-076 | Done | [ai.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/ai.py), [ai_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/ai_service.py); `test_ai_citations.py::test_fr075_fr076_interaction_log_feedback_and_authorization`, `test_m7_migration_sqlite` |
| FR-077 | Missing | AI writing assistance not implemented |

### M8 — Contradiction Detection (`FR-078`..`FR-084`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-078..FR-084 | Done (7/7) | [contradiction.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/contradiction.py), [contradiction_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/contradiction_service.py), [contradictions.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/contradictions.py), [ContradictionCard.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/ContradictionCard.jsx); `test_contradiction_rules.py` (7 tests), `test_contradictions_api.py` (9 tests), `contradictions.test.jsx` (2 tests) |

### M9 — Knowledge Gap Identification (`FR-085`..`FR-090`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-085..FR-088 | Done (4/4) | [gap.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/gap.py), [gap_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/gap_service.py), [gaps.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/gaps.py), [KnowledgeGapsPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/KnowledgeGapsPage.jsx); `test_gap_rules.py` (4 tests), `test_gaps_api.py` (3 tests), `gaps.test.jsx` (2 tests) |
| FR-089..FR-090 | Missing | AI research topic suggestions & notebook/tag coverage map not implemented |

### M10 — Idea & Decision Evolution Tracking (`FR-091`..`FR-095`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-091 | Done | [evolution_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/evolution_service.py), [evolution.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/evolution.py), [DecisionDetailPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/DecisionDetailPage.jsx); `test_evolution.py::test_decision_evolution_ordering_supersession_and_highlights` |
| FR-092 | Partial | [evolution_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/evolution_service.py), [KnowledgeDetailPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/KnowledgeDetailPage.jsx); `test_evolution.py::test_note_evolution_ordering_and_all_event_types` (versions, derived links, reviews, tasks, contradictions, gaps done; `FR-093` idea states skipped per scope) |
| FR-093 | Missing | Idea states (`seed`, `developing`, `validated`, `adopted`, `abandoned`) skipped per scope |
| FR-094 | Done | [decision_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/decision_service.py), [EvolutionTimeline.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/EvolutionTimeline.jsx); `test_evolution.py::test_decision_evolution_ordering_supersession_and_highlights`, `evolution.test.jsx` |
| FR-095 | Missing | AI-generated evolution narrative skipped per scope |

### M11 — Task & Project Conversion (`FR-096`..`FR-106`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-096..FR-102 | Done (7/7) | [task.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/task.py), [task_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/task_service.py), [tasks.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/tasks.py), [TasksPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/TasksPage.jsx), [ProjectsPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/ProjectsPage.jsx); `test_tasks.py` (5 tests), `test_task_suggestions.py` (3 tests), `test_projects.py` (2 tests), `tasks.test.jsx` (3 tests) |
| FR-103 | Partial | [task_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/task_service.py), [Layout.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/components/Layout.jsx); `test_tasks.py::test_reminders_and_task_event_append_only` (in-app due-soon reminders implemented; email delivery not implemented) |
| FR-104..FR-105 | Done (2/2) | `test_projects.py`, `test_tasks.py::test_from_source_note_decision_review_and_history_propagation` |
| FR-106 | Missing | Task dependencies & calendar/iCal export not implemented |

### M12 — Staleness & Review Workflows (`FR-107`..`FR-112`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-107 | Done | [knowledge.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/knowledge.py); `test_stale_conflict_acceptance.py::test_1_overdue_review_date_produces_stale_indicator`, `test_2_future_review_date_does_not_produce_overdue_indicator` |
| FR-108 | Done | [review_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/review_service.py); `test_stale_conflict_acceptance.py::test_1_overdue_review_date_produces_stale_indicator`, `test_6_ai_suggestions_never_automatically_modify_source_records` |
| FR-109 | Missing | Per-workspace configurable staleness age rules not implemented |
| FR-110 | Done | [reviews.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/reviews.py); `test_stale_conflict_acceptance.py::test_4_dismissing_flag_records_action`, `test_5_unauthorized_review_actions_are_rejected` |
| FR-111..FR-112 | Missing | Notification preferences & review flag assignment not implemented |

### M13 — Dashboard & Analytics (`FR-113`..`FR-116`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-113 | Done | [dashboard_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/dashboard_service.py), [DashboardPage.jsx](file:///c:/Users/Splashyy/decision-knowledge-mvp/frontend/src/pages/DashboardPage.jsx); `test_dashboard.py::test_dashboard_counts_and_10_latest_activity_events`, `dashboard.test.jsx` |
| FR-114 | Done | [dashboard_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/dashboard_service.py); `test_dashboard.py::test_dashboard_viewer_permitted_and_cross_workspace_denied`, `dashboard.test.jsx` |
| FR-115..FR-116 | Missing | Admin workspace insights & AI feedback analytics charts not implemented |

### M14 — Audit, Export & Governance (`FR-117`..`FR-123`)
| ID | Status | Evidence (Files & Executed Passing Tests) |
|---|---|---|
| FR-117 | Done | [decision.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/models/decision.py), [audit_service.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/services/audit_service.py), [audit.py](file:///c:/Users/Splashyy/decision-knowledge-mvp/backend/app/routers/audit.py); `test_audit_log.py` (15 passing tests) |
| FR-118..FR-123 | Missing | Workspace JSON/Markdown export, retention deletion policy, AI toggle/notice UI, quota dashboard, system admin console not implemented |

---

## 3. Non-Functional Requirements Matrix (`NFR-001`..`NFR-029`)

| ID | Category | Status | Evidence / Notes |
|---|---|---|---|
| NFR-001..005 | Performance & Availability | Missing | Load/p90 latency benchmarks (`10k` records, `20` concurrent users, uptime SLA) not executed |
| NFR-006 | Security (Auth/Input/No Secrets) | Done | Argon2id password hashing, Pydantic validation, allowlisted audit details; `test_audit_log.py::test_scan_all_audit_rows_for_secrets_tokens_api_keys_and_body_text` |
| NFR-007 | Security (OWASP Top 10) | Partial | Access control, SQLi parameterization (`test_search.py::test_search_urdu_unicode_and_sql_injection_harmless`), XSS escaping tested; full external OWASP audit not run |
| NFR-008 | Rate Limiting | Missing | Endpoint rate limiting middleware not implemented |
| NFR-009 | Privacy (AI Policy & Auth) | Done | `test_ai_acceptance.py::test_5_unauthorized_content_is_never_sent_to_the_ai_provider`, `test_ai_citations.py::test_fr072_policy_off_sends_nothing_and_fr074_outage_keeps_core_features` |
| NFR-010..011 | Accessibility & SUS Usability | Missing | WCAG 2.1 AA automated audit & >=5-user SUS study not run |
| NFR-012 | Maintainability (API & Tests) | Done | OpenAPI docs + 154 pytest + 26 vitest tests passing |
| NFR-013..014 | Scalability & Browser Matrix | Missing | `100k` load test & multi-browser matrix not executed |
| NFR-015 | Localization (Unicode/Urdu) | Done | `test_search.py::test_search_urdu_unicode_and_sql_injection_harmless` |
| NFR-016 | Backup & Recovery | Missing | Automated 14-day backup & restore drill not implemented |
| NFR-017 | Data Integrity | Done | FK constraints + `test_decisions.py`, `test_links.py`, `test_tasks.py` |
| NFR-018 | Reliability (Crash Recovery) | Partial | PostgreSQL persistence verified (`test_live_e2e_integration.py`); browser draft autosave not implemented |
| NFR-019 | Concurrency | Missing | Optimistic version conflict (`base_version_number`) not implemented |
| NFR-020 | Auditability (Write-Once) | Partial | ORM & bulk mutation guards verified (`test_audit_log.py::test_append_only_blocks_orm_and_bulk_mutations`); DB trigger hardening optional/unapplied |
| NFR-021 | Groundedness | Partial | Insufficient-evidence & citation removal verified (`test_ai_citations.py`); human evaluation protocol not conducted |
| NFR-022 | Temporal Consistency | Done | `test_version_history_acceptance.py`, `test_search.py::test_search_as_of_cutoff_never_returns_later_versions`, `test_ai_citations.py::test_fr068_scope_filters_and_time_cutoff_never_returns_later_versions` |
| NFR-023 | Explainability | Done | Suggestion labels, reasons, sources, and confidence shown (`test_contradictions_api.py`, `test_gaps_api.py`, `test_task_suggestions.py`) |
| NFR-024 | Index Freshness | Partial | Synchronous DB queries reflect changes immediately; vector embedding index not implemented |
| NFR-025 | Observability | Partial | `AIInteraction` & `AuditEvent` record outcomes/latency without secrets (`test_ai_citations.py`, `test_audit_log.py`); request correlation ID middleware not added |
| NFR-026 | Cost Control | Missing | Per-workspace AI quota enforcement not implemented |
| NFR-027 | Portability (Docker) | Partial | PostgreSQL 16 `docker-compose.yml` verified; backend/frontend container images not built in compose |
| NFR-028 | Extensibility (Provider Abstraction) | Done | `BaseAIProvider` / `MockAIProvider` / `OpenAIProvider` verified across `test_ai_acceptance.py`, `test_ai_citations.py`, `test_contradictions_api.py`, `test_task_suggestions.py` |
| NFR-029 | Documentation | Done | [PRESENTATION.md](file:///c:/Users/Splashyy/decision-knowledge-mvp/docs/PRESENTATION.md), [TRACEABILITY.md](file:///c:/Users/Splashyy/decision-knowledge-mvp/docs/TRACEABILITY.md), [VERIFICATION.md](file:///c:/Users/Splashyy/decision-knowledge-mvp/docs/VERIFICATION.md), and OpenAPI `/api/docs` |
