"""
content_service.py — Pure TipTap/ProseMirror JSON validation and text derivation (FR-014).
"""
import json
from typing import Any
from urllib.parse import urlparse
from fastapi import HTTPException, status

MAX_CONTENT_JSON_BYTES = 1_000_000  # 1 MB

ALLOWED_NODE_TYPES: frozenset[str] = frozenset({
    "doc",
    "paragraph",
    "text",
    "heading",
    "bulletList",
    "orderedList",
    "listItem",
    "taskList",
    "taskItem",
    "blockquote",
    "codeBlock",
    "horizontalRule",
    "hardBreak",
    "table",
    "tableRow",
    "tableHeader",
    "tableCell",
    "image",
})

ALLOWED_MARK_TYPES: frozenset[str] = frozenset({
    "bold",
    "italic",
    "strike",
    "code",
    "underline",
    "link",
    "highlight",
})

ALLOWED_LINK_SCHEMES: frozenset[str] = frozenset({"http", "https", "mailto"})


def _validate_node(node: Any) -> None:
    if not isinstance(node, dict):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid content_json: every node must be an object",
        )
    node_type = node.get("type")
    if not isinstance(node_type, str) or node_type not in ALLOWED_NODE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported node type in content_json: {node_type!r}",
        )

    marks = node.get("marks")
    if marks is not None:
        if not isinstance(marks, list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid content_json: marks must be a list",
            )
        for mark in marks:
            if not isinstance(mark, dict):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Invalid content_json: mark must be an object",
                )
            m_type = mark.get("type")
            if not isinstance(m_type, str) or m_type not in ALLOWED_MARK_TYPES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Unsupported mark type in content_json: {m_type!r}",
                )
            if m_type == "link":
                attrs = mark.get("attrs") or {}
                href = str(attrs.get("href", "")).strip()
                parsed = urlparse(href)
                if parsed.scheme.lower() not in ALLOWED_LINK_SCHEMES:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail=f"Unsafe or unsupported link scheme: {parsed.scheme!r}",
                    )

    children = node.get("content")
    if children is not None:
        if not isinstance(children, list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid content_json: content must be a list",
            )
        for child in children:
            _validate_node(child)


def validate_content_json(content_json: Any) -> dict[str, Any]:
    """Validate size <= 1 MB, doc root, allowlisted nodes/marks, and safe link schemes."""
    if not isinstance(content_json, dict) or content_json.get("type") != "doc":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="content_json must be a JSON object with root type 'doc'",
        )
    encoded_size = len(json.dumps(content_json, ensure_ascii=False).encode("utf-8"))
    if encoded_size > MAX_CONTENT_JSON_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="content_json exceeds the 1 MB maximum size",
        )
    _validate_node(content_json)
    return content_json


def _inline_text(node: dict[str, Any]) -> str:
    n_type = node.get("type")
    if n_type == "text":
        return str(node.get("text", ""))
    if n_type == "hardBreak":
        return "\n"
    parts = [_inline_text(ch) for ch in (node.get("content") or []) if isinstance(ch, dict)]
    return "".join(parts)


def _derive_list_item(item_node: dict[str, Any]) -> str:
    blocks: list[str] = []
    for ch in item_node.get("content") or []:
        if not isinstance(ch, dict):
            continue
        derived = _derive_block(ch)
        if derived:
            blocks.append(derived)
    return "\n".join(blocks).strip()


def _derive_block(node: dict[str, Any]) -> str:
    n_type = node.get("type")
    attrs = node.get("attrs") or {}
    children = [ch for ch in (node.get("content") or []) if isinstance(ch, dict)]

    if n_type == "doc":
        lines = [_derive_block(ch) for ch in children]
        return "\n".join(ln for ln in lines if ln != "")

    if n_type == "heading":
        level = max(1, min(6, int(attrs.get("level", 1) or 1)))
        return f"{'#' * level} {_inline_text(node)}".strip()

    if n_type == "paragraph":
        return _inline_text(node)

    if n_type == "bulletList":
        items = [f"- {_derive_list_item(ch)}" for ch in children if ch.get("type") == "listItem"]
        return "\n".join(items)

    if n_type == "orderedList":
        start = int(attrs.get("start", 1) or 1)
        items: list[str] = []
        idx = start
        for ch in children:
            if ch.get("type") == "listItem":
                items.append(f"{idx}. {_derive_list_item(ch)}")
                idx += 1
        return "\n".join(items)

    if n_type == "taskList":
        items = [_derive_block(ch) for ch in children if ch.get("type") == "taskItem"]
        return "\n".join(items)

    if n_type == "taskItem":
        checked = bool(attrs.get("checked", False))
        mark = "[x]" if checked else "[ ]"
        return f"- {mark} {_derive_list_item(node)}".strip()

    if n_type == "blockquote":
        inner = "\n".join(_derive_block(ch) for ch in children if _derive_block(ch))
        return "\n".join(f"> {line}" for line in inner.splitlines())

    if n_type == "codeBlock":
        lang = str(attrs.get("language", "") or "").strip()
        code_txt = _inline_text(node)
        return f"```{lang}\n{code_txt}\n```"

    if n_type == "horizontalRule":
        return "---"

    if n_type == "table":
        rows = [_derive_block(ch) for ch in children if ch.get("type") == "tableRow"]
        return "\n".join(rows)

    if n_type == "tableRow":
        cells = [_derive_list_item(ch) for ch in children if ch.get("type") in ("tableHeader", "tableCell")]
        return " | ".join(cells)

    if n_type == "image":
        alt = str(attrs.get("alt", "") or "").strip()
        return alt or "[image]"

    return _inline_text(node)


def derive_text(content_json: dict[str, Any] | None) -> str:
    """Derive clean plain/Markdown text from TipTap/ProseMirror JSON (preserving [[wiki links]])."""
    if not content_json or not isinstance(content_json, dict):
        return ""
    return _derive_block(content_json).strip()
