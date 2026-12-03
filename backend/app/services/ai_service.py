from datetime import datetime, timezone
import re
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.core.config import settings
from app.models.ai import AIFeedback, AIInteraction, AIInteractionSource
from app.models.decision import DecisionRecord
from app.models.knowledge import KnowledgeItem
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.ai import (
    AIAnswerResponse,
    AICitation,
    AIFeedbackCreate,
    AIFeedbackRead,
    AIInteractionRead,
    AIInteractionSourceRead,
    AISummarizeResponse,
)
from app.services.knowledge_service import _deserialize_list

STOP_WORDS = {
    "a", "an", "the", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "and", "or", "but", "if", "then", "else", "what",
    "which", "who", "when", "where", "why", "how", "all", "any", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "can", "will",
    "just", "should", "now", "our", "we", "us", "this", "that", "these", "those",
}


def _tokenize(text: str) -> set[str]:
    """Extract lowercase alpha-numeric tokens excluding stopwords."""
    words = re.findall(r"\b[a-zA-Z0-9_\-\.]{2,}\b", text.lower())
    return {w for w in words if w not in STOP_WORDS}


class AIProviderError(Exception):
    """Raised when an external AI provider fails or reaches API limits."""
    pass


class BaseAIProvider(ABC):
    model_name: str = "base"

    @abstractmethod
    def generate_answer(
        self, question: str, context: list[AICitation]
    ) -> tuple[str, bool]:
        """
        Generate an answer from the retrieved evidence context.
        Returns: (answer_text, has_sufficient_evidence)
        """
        pass

    def suggest_tasks(self, title: str, content: str) -> list[str]:
        """Optional task suggestion extraction from authorized note content.
        Returns plain task-description strings (never auto-persisted)."""
        return []

    def classify_contradiction(self, statement_a: str, statement_b: str) -> dict[str, Any]:
        """Classify whether two statement excerpts conflict.
        Returns dict with keys: contradicts (bool), confidence (low|medium|high), explanation (str)."""
        return {"contradicts": False, "confidence": "low", "explanation": ""}

    def get_last_cited_ids(self) -> list[uuid.UUID] | None:
        """Optional hook returning IDs cited by the provider's last call (None = all context)."""
        return None

    def summarize_records(
        self, scope_label: str, context: list[AICitation]
    ) -> tuple[str, bool]:
        """Generate a grounded summary from scoped context records."""
        if not context:
            return ("Insufficient evidence: No authorized records match the selected scope.", False)
        parts = [f"- {c.title} (v{c.version_number or 1}): {c.snippet.strip()}" for c in context[:5]]
        return (f"Summary of {scope_label}:\n" + "\n".join(parts), True)


class MockAIProvider(BaseAIProvider):
    """Configurable mock AI provider for offline use, tests, and controlled fixtures."""

    def __init__(self, model_name: str = "mock-gpt"):
        self.model_name = model_name
        self.should_fail: bool = False
        self.error_message: str = "AI provider rate limit reached or service unavailable"
        self.fixed_response: str | None = None
        self.fixed_task_suggestions: list[str] | None = None
        self.fixed_contradiction_result: dict[str, Any] | None = None
        self.fixed_cited_ids: list[uuid.UUID] | None = None
        self.recorded_calls: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.should_fail = False
        self.error_message = "AI provider rate limit reached or service unavailable"
        self.fixed_response = None
        self.fixed_task_suggestions = None
        self.fixed_contradiction_result = None
        self.fixed_cited_ids = None
        self.recorded_calls = []

    def get_last_cited_ids(self) -> list[uuid.UUID] | None:
        return list(self.fixed_cited_ids) if self.fixed_cited_ids is not None else None

    def summarize_records(
        self, scope_label: str, context: list[AICitation]
    ) -> tuple[str, bool]:
        if self.should_fail:
            raise AIProviderError(self.error_message)
        self.recorded_calls.append(
            {
                "mode": "summarize",
                "scope": scope_label,
                "context": [
                    {
                        "id": str(c.id),
                        "title": c.title,
                        "version_number": c.version_number,
                        "snippet": c.snippet,
                        "workspace_id": str(c.workspace_id),
                    }
                    for c in context
                ],
            }
        )
        if not context:
            return ("Insufficient evidence: No authorized records match the selected scope.", False)
        if self.fixed_response is not None:
            return (self.fixed_response, True)
        parts = [f"- {c.title} (v{c.version_number or 1}): {c.snippet.strip()}" for c in context[:5]]
        return (f"Summary of {scope_label}:\n" + "\n".join(parts), True)

    def generate_answer(
        self, question: str, context: list[AICitation]
    ) -> tuple[str, bool]:
        if self.should_fail:
            raise AIProviderError(self.error_message)

        # Record what was sent to verify unauthorized content is never sent
        self.recorded_calls.append({
            "question": question,
            "context": [
                {
                    "id": str(c.id),
                    "title": c.title,
                    "version_number": c.version_number,
                    "snippet": c.snippet,
                    "workspace_id": str(c.workspace_id),
                }
                for c in context
            ],
        })

        if self.fixed_response is not None:
            return (self.fixed_response, True)

        if not context:
            return (
                "Insufficient evidence: The available workspace knowledge does not contain enough information to answer this question.",
                False,
            )

        # Evidence-based synthesis from context snippets
        primary = context[0]
        answer = f"Based on '{primary.title}' (version {primary.version_number or 1}): {primary.snippet.strip()}"
        return (answer, True)

    def suggest_tasks(self, title: str, content: str) -> list[str]:
        if self.should_fail:
            raise AIProviderError(self.error_message)
        self.recorded_calls.append({"mode": "suggest_tasks", "title": title})
        if self.fixed_task_suggestions is not None:
            return list(self.fixed_task_suggestions)
        suggestions: list[str] = []
        for raw_line in content.splitlines():
            line = raw_line.strip().lstrip("-* ").strip()
            lower = line.lower()
            if lower.startswith(("need to ", "must ", "follow up:", "next step:")):
                cleaned = re.sub(r"^(?:follow up|next step)\s*:\s*", "", line, flags=re.I).strip()
                if cleaned:
                    suggestions.append(cleaned)
        return suggestions[:5]

    def classify_contradiction(self, statement_a: str, statement_b: str) -> dict[str, Any]:
        if self.should_fail:
            raise AIProviderError(self.error_message)
        self.recorded_calls.append(
            {
                "mode": "classify_contradiction",
                "statement_a": statement_a,
                "statement_b": statement_b,
            }
        )
        if self.fixed_contradiction_result is not None:
            return dict(self.fixed_contradiction_result)
        low_a, low_b = statement_a.lower(), statement_b.lower()
        opposites = [("use", "not use"), ("enable", "disable"), ("allow", "forbid"), ("always", "never")]
        for x, y in opposites:
            if (x in low_a and y in low_b) or (y in low_a and x in low_b):
                return {
                    "contradicts": True,
                    "confidence": "medium",
                    "explanation": f"Mock AI noted opposing polarity ({x} vs {y}).",
                }
        return {"contradicts": False, "confidence": "low", "explanation": ""}


class OpenAIProvider(BaseAIProvider):
    """Provider integrating with OpenAI API when configured."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        self.api_key = api_key
        self.model_name = model
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                import openai
                self._client = openai.OpenAI(api_key=self.api_key)
            except Exception as e:
                raise AIProviderError(f"Failed to initialize OpenAI client: {e}")
        return self._client

    def generate_answer(
        self, question: str, context: list[AICitation]
    ) -> tuple[str, bool]:
        if not self.api_key:
            raise AIProviderError("OpenAI API key not configured")

        if not context:
            return (
                "Insufficient evidence: The available workspace knowledge does not contain enough information to answer this question.",
                False,
            )

        client = self._get_client()

        context_str = "\n\n".join(
            f"Source [{c.title} v{c.version_number or 1}]:\n{c.snippet}"
            for c in context
        )

        system_prompt = (
            "You are an assistant answering questions strictly based on the provided evidence.\n"
            "If the evidence is not sufficient to answer the question, state that you do not have sufficient evidence.\n"
            "Always reference the sources provided."
        )
        user_prompt = f"Evidence:\n{context_str}\n\nQuestion: {question}"

        try:
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,
                max_tokens=500,
            )
            content = response.choices[0].message.content or ""
            is_insufficient = (
                "insufficient evidence" in content.lower()
                or "not enough information" in content.lower()
                or "do not have sufficient" in content.lower()
            )
            return (content, not is_insufficient)
        except Exception as e:
            raise AIProviderError(f"OpenAI API call failed: {e}")

    def suggest_tasks(self, title: str, content: str) -> list[str]:
        if not self.api_key:
            raise AIProviderError("OpenAI API key not configured")
        client = self._get_client()
        try:
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": "Extract concrete action items as short single-line bullet points. Output one item per line with no numbering.",
                    },
                    {"role": "user", "content": f"Title: {title}\n\n{content[:2000]}"},
                ],
                temperature=0.2,
                max_tokens=250,
            )
            raw = response.choices[0].message.content or ""
            return [
                ln.strip().lstrip("-*• ").strip()
                for ln in raw.splitlines()
                if ln.strip()
            ][:8]
        except Exception as e:
            raise AIProviderError(f"OpenAI task suggestion failed: {e}")

    def classify_contradiction(self, statement_a: str, statement_b: str) -> dict[str, Any]:
        if not self.api_key:
            raise AIProviderError("OpenAI API key not configured")
        client = self._get_client()
        try:
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Given two brief statements, respond with JSON only: "
                            '{"contradicts": bool, "confidence": "low"|"medium"|"high", "explanation": "brief sentence"}'
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Statement A: {statement_a[:400]}\nStatement B: {statement_b[:400]}",
                    },
                ],
                temperature=0.0,
                max_tokens=150,
            )
            import json as _json
            raw = response.choices[0].message.content or "{}"
            parsed = _json.loads(raw)
            conf = parsed.get("confidence", "low")
            if conf not in ("low", "medium", "high"):
                conf = "low"
            return {
                "contradicts": bool(parsed.get("contradicts", False)),
                "confidence": conf,
                "explanation": str(parsed.get("explanation", ""))[:300],
            }
        except Exception as e:
            raise AIProviderError(f"OpenAI contradiction classification failed: {e}")


# Global default provider
_active_provider: BaseAIProvider = MockAIProvider(model_name="mock-provider")


def get_ai_provider() -> BaseAIProvider:
    global _active_provider
    return _active_provider


def set_ai_provider(provider: BaseAIProvider) -> None:
    global _active_provider
    _active_provider = provider


PROMPT_VERSION = "v1.0"


def _norm_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _ai_policy_enabled() -> bool:
    return settings.AI_PROVIDER.lower() not in ("disabled", "none", "off")


def _can_read_workspace(session: Session, workspace_id: uuid.UUID, user: User | None) -> bool:
    if user is None:
        return True
    ws = session.get(Workspace, workspace_id)
    if not ws:
        return False
    if ws.owner_id == user.id:
        return True
    member = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    ).first()
    return member is not None


class AIService:
    @staticmethod
    def _scoped_knowledge_items(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        scope_type: str = "workspace",
        scope_id: uuid.UUID | None = None,
        scope_tag: str | None = None,
        as_of: datetime | None = None,
    ) -> list[KnowledgeItem]:
        if scope_type == "decision":
            return []

        norm_as_of = _norm_dt(as_of)
        if norm_as_of is not None:
            all_rows = session.exec(
                select(KnowledgeItem).where(KnowledgeItem.workspace_id == workspace_id)
            ).all()
            by_root: dict[uuid.UUID, KnowledgeItem] = {}
            for row in all_rows:
                created = _norm_dt(row.created_at)
                if created is not None and created > norm_as_of:
                    continue
                prev = by_root.get(row.root_item_id)
                if prev is None or row.version_number > prev.version_number:
                    by_root[row.root_item_id] = row
            items = [it for it in by_root.values() if not it.is_archived]
        else:
            items = list(
                session.exec(
                    select(KnowledgeItem).where(
                        KnowledgeItem.workspace_id == workspace_id,
                        KnowledgeItem.superseded_by_id.is_(None),
                        KnowledgeItem.is_archived == False,  # noqa: E712
                    )
                ).all()
            )

        if scope_type == "note" and scope_id is not None:
            items = [it for it in items if it.id == scope_id or it.root_item_id == scope_id]
        elif scope_type in ("tag", "notebook") and scope_tag:
            target_tag = scope_tag.strip().lower()
            items = [
                it
                for it in items
                if any(t.lower() == target_tag for t in _deserialize_list(it.tags))
            ]

        return items

    @staticmethod
    def _scoped_decisions(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        scope_type: str = "workspace",
        scope_id: uuid.UUID | None = None,
        as_of: datetime | None = None,
    ) -> list[DecisionRecord]:
        if scope_type in ("note", "tag", "notebook"):
            return []
        decisions = list(
            session.exec(
                select(DecisionRecord).where(DecisionRecord.workspace_id == workspace_id)
            ).all()
        )
        norm_as_of = _norm_dt(as_of)
        if norm_as_of is not None:
            decisions = [
                d for d in decisions if (_norm_dt(d.created_at) or norm_as_of) <= norm_as_of
            ]
        if scope_type == "decision" and scope_id is not None:
            decisions = [d for d in decisions if d.id == scope_id]
        return decisions

    @staticmethod
    def retrieve_evidence(
        session: Session,
        workspace_id: uuid.UUID,
        question: str,
        max_results: int = 5,
        *,
        scope_type: str = "workspace",
        scope_id: uuid.UUID | None = None,
        scope_tag: str | None = None,
        as_of: datetime | None = None,
        require_token_match: bool = True,
    ) -> list[AICitation]:
        """
        Retrieve relevant knowledge items and decisions strictly scoped to workspace_id,
        selected scope, and optional as_of temporal cutoff (FR-065, FR-068).
        """
        question_tokens = _tokenize(question)
        if require_token_match and not question_tokens:
            return []

        items = AIService._scoped_knowledge_items(
            session,
            workspace_id,
            scope_type=scope_type,
            scope_id=scope_id,
            scope_tag=scope_tag,
            as_of=as_of,
        )

        scored_items: list[tuple[float, KnowledgeItem]] = []
        for item in items:
            if require_token_match:
                title_tokens = _tokenize(item.title)
                content_tokens = _tokenize(item.content)
                tag_tokens = _tokenize(item.tags)
                score = (
                    len(question_tokens & title_tokens) * 3.0
                    + len(question_tokens & tag_tokens) * 2.0
                    + len(question_tokens & content_tokens) * 1.0
                )
            else:
                score = 1.0

            if score > 0:
                scored_items.append((score, item))

        scored_items.sort(key=lambda x: x[0], reverse=True)

        citations: list[AICitation] = []
        for _, item in scored_items[:max_results]:
            snippet = item.content[:300] + ("..." if len(item.content) > 300 else "")
            citations.append(
                AICitation(
                    id=item.id,
                    title=item.title,
                    version_number=item.version_number,
                    snippet=snippet,
                    workspace_id=item.workspace_id,
                    entity_type="knowledge_item",
                )
            )

        if len(citations) < max_results:
            remaining = max_results - len(citations)
            decisions = AIService._scoped_decisions(
                session,
                workspace_id,
                scope_type=scope_type,
                scope_id=scope_id,
                as_of=as_of,
            )

            scored_decisions: list[tuple[float, DecisionRecord]] = []
            for d in decisions:
                if require_token_match:
                    d_tokens = (
                        _tokenize(d.title)
                        | _tokenize(d.decision_question)
                        | _tokenize(d.selected_outcome)
                        | _tokenize(d.rationale)
                    )
                    score = float(len(question_tokens & d_tokens))
                else:
                    score = 1.0
                if score > 0:
                    scored_decisions.append((score, d))

            scored_decisions.sort(key=lambda x: x[0], reverse=True)
            for _, d in scored_decisions[:remaining]:
                snippet = f"Decision: {d.selected_outcome}. Rationale: {d.rationale}"[:300]
                citations.append(
                    AICitation(
                        id=d.id,
                        title=d.title,
                        version_number=1,
                        snippet=snippet,
                        workspace_id=d.workspace_id,
                        entity_type="decision_record",
                    )
                )

        return citations

    @staticmethod
    def validate_citations(
        session: Session,
        workspace_id: uuid.UUID,
        retrieved: list[AICitation],
        cited_ids: list[uuid.UUID] | None,
        current_user: User | None = None,
    ) -> tuple[list[AICitation], list[uuid.UUID]]:
        """
        FR-066: Verify before display that every cited record was retrieved for this request
        and remains readable by the requester in `workspace_id`. Invalid IDs are stripped.
        """
        if not _can_read_workspace(session, workspace_id, current_user):
            return ([], [c.id for c in retrieved])

        retrieved_by_id = {c.id: c for c in retrieved}
        invalid_ids: list[uuid.UUID] = []

        if cited_ids is None:
            candidate_citations = list(retrieved)
        else:
            candidate_citations = []
            seen: set[uuid.UUID] = set()
            for cid in cited_ids:
                if cid in seen:
                    continue
                seen.add(cid)
                if cid in retrieved_by_id:
                    candidate_citations.append(retrieved_by_id[cid])
                else:
                    invalid_ids.append(cid)

        validated: list[AICitation] = []
        for cit in candidate_citations:
            if cit.workspace_id != workspace_id:
                invalid_ids.append(cit.id)
                continue
            if cit.entity_type == "decision_record":
                rec = session.get(DecisionRecord, cit.id)
                ok = rec is not None and rec.workspace_id == workspace_id
            else:
                rec = session.get(KnowledgeItem, cit.id)
                ok = rec is not None and rec.workspace_id == workspace_id and not rec.is_archived
            if ok:
                validated.append(cit)
            else:
                invalid_ids.append(cit.id)

        return (validated, invalid_ids)

    @staticmethod
    def _record_interaction(
        session: Session,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID | None,
        operation: str,
        model_id: str,
        scope_type: str,
        scope_value: str | None,
        as_of: datetime | None,
        outcome: str,
        latency_ms: int,
        valid_sources: list[AICitation],
        invalid_ids: list[uuid.UUID],
    ) -> uuid.UUID | None:
        if user_id is None:
            return None
        interaction = AIInteraction(
            workspace_id=workspace_id,
            user_id=user_id,
            operation=operation,
            model_id=model_id,
            prompt_version=PROMPT_VERSION,
            scope_type=scope_type,
            scope_value=scope_value,
            as_of=_norm_dt(as_of),
            outcome=outcome,
            latency_ms=max(0, latency_ms),
            created_at=datetime.now(timezone.utc),
        )
        session.add(interaction)
        session.flush()

        for s in valid_sources:
            session.add(
                AIInteractionSource(
                    interaction_id=interaction.id,
                    entity_type=s.entity_type,
                    entity_id=s.id,
                    version_number=s.version_number,
                    validated=True,
                )
            )
        for inv_id in invalid_ids:
            session.add(
                AIInteractionSource(
                    interaction_id=interaction.id,
                    entity_type="invalid",
                    entity_id=inv_id,
                    version_number=None,
                    validated=False,
                )
            )
        session.commit()
        return interaction.id

    @staticmethod
    def answer_question(
        session: Session,
        workspace_id: uuid.UUID,
        question: str,
        *,
        current_user: User | None = None,
        scope_type: str = "workspace",
        scope_id: uuid.UUID | None = None,
        scope_tag: str | None = None,
        as_of: datetime | None = None,
    ) -> AIAnswerResponse:
        """
        Generate a grounded answer using scoped evidence from the authorized workspace.
        Preserves FR-065, FR-067, FR-072, FR-074 and enforces FR-066 citation validation,
        FR-068 scope/cutoff control, and FR-076 interaction logging.
        """
        t0 = time.monotonic()
        user_id = current_user.id if current_user else None
        scope_val = str(scope_id) if scope_id else scope_tag

        if not _ai_policy_enabled():
            AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="ask",
                model_id="disabled",
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="policy_blocked",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="AI features are disabled by workspace AI policy",
            )

        evidence = AIService.retrieve_evidence(
            session,
            workspace_id,
            question,
            scope_type=scope_type,
            scope_id=scope_id,
            scope_tag=scope_tag,
            as_of=as_of,
        )

        if not evidence:
            interaction_id = AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="ask",
                model_id="none",
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="insufficient_evidence",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            return AIAnswerResponse(
                question=question,
                answer="Insufficient evidence: The available workspace knowledge does not contain enough information to answer this question.",
                has_sufficient_evidence=False,
                citations=[],
                model_used="none",
                prompt_version=PROMPT_VERSION,
                validated_sources=True,
                invalid_citations_removed=0,
                scope_type=scope_type,
                interaction_id=interaction_id,
            )

        provider = get_ai_provider()
        try:
            answer_text, has_evidence = provider.generate_answer(question, evidence)
        except AIProviderError as e:
            AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="ask",
                model_id=provider.model_name,
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="provider_error",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AI provider is currently unavailable: {str(e)}",
            )
        except Exception as e:
            AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="ask",
                model_id=provider.model_name,
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="provider_error",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Unexpected error during AI answer generation: {str(e)}",
            )

        cited_ids = provider.get_last_cited_ids() if has_evidence else []
        valid_citations, invalid_ids = AIService.validate_citations(
            session, workspace_id, evidence, cited_ids, current_user=current_user
        )

        # FR-066: fail safely if provider claimed evidence but all cited IDs were invalid/foreign
        if has_evidence and not valid_citations:
            has_evidence = False
            answer_text = (
                "Insufficient evidence: Cited sources failed citation validation or are no longer accessible."
            )

        outcome = "success" if has_evidence else "insufficient_evidence"
        interaction_id = AIService._record_interaction(
            session,
            workspace_id=workspace_id,
            user_id=user_id,
            operation="ask",
            model_id=provider.model_name,
            scope_type=scope_type,
            scope_value=scope_val,
            as_of=as_of,
            outcome=outcome,
            latency_ms=int((time.monotonic() - t0) * 1000),
            valid_sources=valid_citations if has_evidence else [],
            invalid_ids=invalid_ids,
        )

        return AIAnswerResponse(
            question=question,
            answer=answer_text,
            has_sufficient_evidence=has_evidence,
            citations=valid_citations if has_evidence else [],
            model_used=provider.model_name,
            prompt_version=PROMPT_VERSION,
            validated_sources=has_evidence,
            invalid_citations_removed=len(invalid_ids),
            scope_type=scope_type,
            interaction_id=interaction_id,
        )

    @staticmethod
    def summarize_scope(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        current_user: User | None = None,
        scope_type: str = "note",
        scope_id: uuid.UUID | None = None,
        scope_tag: str | None = None,
        as_of: datetime | None = None,
    ) -> AISummarizeResponse:
        """FR-069: Summarize a note, tag/notebook set, decision, or workspace with AI-generated label & validated citations."""
        t0 = time.monotonic()
        user_id = current_user.id if current_user else None
        scope_val = str(scope_id) if scope_id else scope_tag

        if not _ai_policy_enabled():
            AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="summarize",
                model_id="disabled",
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="policy_blocked",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="AI features are disabled by workspace AI policy",
            )

        evidence = AIService.retrieve_evidence(
            session,
            workspace_id,
            "",
            max_results=10,
            scope_type=scope_type,
            scope_id=scope_id,
            scope_tag=scope_tag,
            as_of=as_of,
            require_token_match=False,
        )

        if not evidence:
            interaction_id = AIService._record_interaction(
                session,
                workspace_id=workspace_id,
                user_id=user_id,
                operation="summarize",
                model_id="none",
                scope_type=scope_type,
                scope_value=scope_val,
                as_of=as_of,
                outcome="insufficient_evidence",
                latency_ms=int((time.monotonic() - t0) * 1000),
                valid_sources=[],
                invalid_ids=[],
            )
            return AISummarizeResponse(
                is_ai_generated=True,
                label="AI-generated summary",
                summary="Insufficient evidence: No authorized records match the selected scope.",
                has_sufficient_evidence=False,
                citations=[],
                validated_sources=True,
                invalid_citations_removed=0,
                model_used="none",
                prompt_version=PROMPT_VERSION,
                scope_type=scope_type,
                interaction_id=interaction_id,
            )

        provider = get_ai_provider()
        scope_label = f"{scope_type}" + (f" ({scope_val})" if scope_val else "")
        try:
            summary_text, has_evidence = provider.summarize_records(scope_label, evidence)
        except AIProviderError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AI provider is currently unavailable: {str(e)}",
            )

        cited_ids = provider.get_last_cited_ids() if has_evidence else []
        valid_citations, invalid_ids = AIService.validate_citations(
            session, workspace_id, evidence, cited_ids, current_user=current_user
        )
        if has_evidence and not valid_citations:
            has_evidence = False
            summary_text = "Insufficient evidence: Summary citations failed validation."

        interaction_id = AIService._record_interaction(
            session,
            workspace_id=workspace_id,
            user_id=user_id,
            operation="summarize",
            model_id=provider.model_name,
            scope_type=scope_type,
            scope_value=scope_val,
            as_of=as_of,
            outcome="success" if has_evidence else "insufficient_evidence",
            latency_ms=int((time.monotonic() - t0) * 1000),
            valid_sources=valid_citations if has_evidence else [],
            invalid_ids=invalid_ids,
        )

        return AISummarizeResponse(
            is_ai_generated=True,
            label="AI-generated summary",
            summary=summary_text,
            has_sufficient_evidence=has_evidence,
            citations=valid_citations if has_evidence else [],
            validated_sources=has_evidence,
            invalid_citations_removed=len(invalid_ids),
            model_used=provider.model_name,
            prompt_version=PROMPT_VERSION,
            scope_type=scope_type,
            interaction_id=interaction_id,
        )

    @staticmethod
    def submit_feedback(
        session: Session,
        workspace_id: uuid.UUID,
        interaction_id: uuid.UUID,
        feedback_in: AIFeedbackCreate,
        current_user: User,
    ) -> AIFeedbackRead:
        interaction = session.exec(
            select(AIInteraction).where(
                AIInteraction.id == interaction_id,
                AIInteraction.workspace_id == workspace_id,
            )
        ).first()
        if not interaction:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="AI interaction not found in this workspace",
            )
        fb = AIFeedback(
            interaction_id=interaction.id,
            workspace_id=workspace_id,
            user_id=current_user.id,
            rating=feedback_in.rating,
            unsupported_claim=feedback_in.unsupported_claim,
            notes=feedback_in.notes.strip(),
            created_at=datetime.now(timezone.utc),
        )
        session.add(fb)
        session.commit()
        session.refresh(fb)
        return AIFeedbackRead.model_validate(fb)

    @staticmethod
    def list_interactions(
        session: Session, workspace_id: uuid.UUID, limit: int = 50
    ) -> list[AIInteractionRead]:
        rows = list(
            session.exec(
                select(AIInteraction)
                .where(AIInteraction.workspace_id == workspace_id)
                .order_by(AIInteraction.created_at.desc())
                .limit(max(1, min(limit, 100)))
            ).all()
        )
        if not rows:
            return []
        ids = [r.id for r in rows]
        sources = session.exec(
            select(AIInteractionSource).where(AIInteractionSource.interaction_id.in_(ids))
        ).all()
        src_map: dict[uuid.UUID, list[AIInteractionSourceRead]] = {}
        for s in sources:
            src_map.setdefault(s.interaction_id, []).append(
                AIInteractionSourceRead.model_validate(s)
            )
        feedbacks = session.exec(
            select(AIFeedback).where(AIFeedback.interaction_id.in_(ids))
        ).all()
        fb_count: dict[uuid.UUID, int] = {}
        for f in feedbacks:
            fb_count[f.interaction_id] = fb_count.get(f.interaction_id, 0) + 1

        return [
            AIInteractionRead(
                id=r.id,
                workspace_id=r.workspace_id,
                user_id=r.user_id,
                operation=r.operation,
                model_id=r.model_id,
                prompt_version=r.prompt_version,
                scope_type=r.scope_type,
                scope_value=r.scope_value,
                as_of=r.as_of,
                outcome=r.outcome,
                latency_ms=r.latency_ms,
                created_at=r.created_at,
                sources=src_map.get(r.id, []),
                feedback_count=fb_count.get(r.id, 0),
            )
            for r in rows
        ]
