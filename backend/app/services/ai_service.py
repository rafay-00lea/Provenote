import re
import uuid
from abc import ABC, abstractmethod
from typing import Any
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.core.config import settings
from app.models.decision import DecisionRecord
from app.models.knowledge import KnowledgeItem
from app.schemas.ai import AIAnswerResponse, AICitation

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


class MockAIProvider(BaseAIProvider):
    """Configurable mock AI provider for offline use, tests, and controlled fixtures."""

    def __init__(self, model_name: str = "mock-gpt"):
        self.model_name = model_name
        self.should_fail: bool = False
        self.error_message: str = "AI provider rate limit reached or service unavailable"
        self.fixed_response: str | None = None
        self.fixed_task_suggestions: list[str] | None = None
        self.fixed_contradiction_result: dict[str, Any] | None = None
        self.recorded_calls: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.should_fail = False
        self.error_message = "AI provider rate limit reached or service unavailable"
        self.fixed_response = None
        self.fixed_task_suggestions = None
        self.fixed_contradiction_result = None
        self.recorded_calls = []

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


class AIService:
    @staticmethod
    def retrieve_evidence(
        session: Session,
        workspace_id: uuid.UUID,
        question: str,
        max_results: int = 5,
    ) -> list[AICitation]:
        """
        Retrieve relevant knowledge items and decisions strictly scoped to workspace_id.
        Unauthorized or cross-workspace records are never scanned or returned.
        """
        question_tokens = _tokenize(question)
        if not question_tokens:
            return []

        # 1. Query only non-superseded, non-archived knowledge items in this workspace
        query_knowledge = select(KnowledgeItem).where(
            KnowledgeItem.workspace_id == workspace_id,
            KnowledgeItem.superseded_by_id.is_(None),
            KnowledgeItem.is_archived == False,  # noqa: E712
        )
        items = session.exec(query_knowledge).all()

        scored_items: list[tuple[float, KnowledgeItem]] = []
        for item in items:
            title_tokens = _tokenize(item.title)
            content_tokens = _tokenize(item.content)
            tag_tokens = _tokenize(item.tags)

            score = 0.0
            # Matches in title are heavily weighted
            score += len(question_tokens & title_tokens) * 3.0
            # Matches in tags
            score += len(question_tokens & tag_tokens) * 2.0
            # Matches in content
            score += len(question_tokens & content_tokens) * 1.0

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

        # 2. Also search active decisions in this workspace if room allows
        if len(citations) < max_results:
            remaining = max_results - len(citations)
            query_decisions = select(DecisionRecord).where(
                DecisionRecord.workspace_id == workspace_id,
            )
            decisions = session.exec(query_decisions).all()

            scored_decisions: list[tuple[float, DecisionRecord]] = []
            for d in decisions:
                d_tokens = (
                    _tokenize(d.title)
                    | _tokenize(d.decision_question)
                    | _tokenize(d.selected_outcome)
                    | _tokenize(d.rationale)
                )
                score = float(len(question_tokens & d_tokens))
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
    def answer_question(
        session: Session,
        workspace_id: uuid.UUID,
        question: str,
    ) -> AIAnswerResponse:
        """
        Generate an answer using retrieved evidence from the authorized workspace.
        Enforces:
        - Permission check must have already passed (via route dependency).
        - Retrieval strictly scoped to workspace_id.
        - If no relevant evidence: returns insufficient evidence without sending content to AI provider.
        - If AI provider fails: raises controlled HTTPException 503.
        """
        evidence = AIService.retrieve_evidence(session, workspace_id, question)

        if not evidence:
            return AIAnswerResponse(
                question=question,
                answer="Insufficient evidence: The available workspace knowledge does not contain enough information to answer this question.",
                has_sufficient_evidence=False,
                citations=[],
                model_used="none",
            )

        provider = get_ai_provider()
        try:
            answer_text, has_evidence = provider.generate_answer(question, evidence)
        except AIProviderError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"AI provider is currently unavailable: {str(e)}",
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Unexpected error during AI answer generation: {str(e)}",
            )

        return AIAnswerResponse(
            question=question,
            answer=answer_text,
            has_sufficient_evidence=has_evidence,
            citations=evidence if has_evidence else [],
            model_used=provider.model_name,
        )
