import copy
from typing import Any


_TEMPLATES: dict[str, dict[str, Any]] = {
    "meeting": {
        "key": "meeting",
        "name": "Meeting Notes",
        "description": "Agenda, attendees, discussion notes, and action items.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Meeting Notes"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Attendees"}]},
                {"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Participant 1"}]}]}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Agenda & Notes"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Key discussion points..."}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Action Items"}]},
                {
                    "type": "taskList",
                    "content": [
                        {
                            "type": "taskItem",
                            "attrs": {"checked": False},
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Follow up on next steps"}]}],
                        }
                    ],
                },
            ],
        },
    },
    "research": {
        "key": "research",
        "name": "Research Note",
        "description": "Question, sources, findings, and open questions.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Research Note"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Research Question"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "What are we investigating?"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Findings"}]},
                {"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Key observation"}]}]}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Open Questions"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Remaining unknowns..."}]},
            ],
        },
    },
    "idea": {
        "key": "idea",
        "name": "Idea Brief",
        "description": "Problem, proposed idea, and potential impact.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Idea Brief"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Problem"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Describe the problem or opportunity."}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Proposal"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Outline the idea."}]},
            ],
        },
    },
    "decision": {
        "key": "decision",
        "name": "Decision Record",
        "description": "Context, options considered, decision, and rationale.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Decision Record"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Context"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Background and constraints."}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Options Considered"}]},
                {"type": "bulletList", "content": [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Option A"}]}]}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Rationale"}]},
                {"type": "blockquote", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Why this option was chosen."}]}]},
            ],
        },
    },
    "project_brief": {
        "key": "project_brief",
        "name": "Project Brief",
        "description": "Goal, scope, milestones, and owners.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Project Brief"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Goal & Scope"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "Project objectives and boundaries."}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Milestones"}]},
                {
                    "type": "taskList",
                    "content": [
                        {
                            "type": "taskItem",
                            "attrs": {"checked": False},
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Milestone 1"}]}],
                        }
                    ],
                },
            ],
        },
    },
    "journal": {
        "key": "journal",
        "name": "Daily Journal",
        "description": "Highlights, reflections, and priorities.",
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Daily Journal"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Highlights"}]},
                {"type": "paragraph", "content": [{"type": "text", "text": "What went well today?"}]},
                {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Next Priorities"}]},
                {
                    "type": "taskList",
                    "content": [
                        {
                            "type": "taskItem",
                            "attrs": {"checked": False},
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Top priority"}]}],
                        }
                    ],
                },
            ],
        },
    },
}


def list_templates() -> list[dict[str, Any]]:
    return [copy.deepcopy(tpl) for tpl in _TEMPLATES.values()]


def get_template(template_key: str) -> dict[str, Any] | None:
    tpl = _TEMPLATES.get(template_key)
    return copy.deepcopy(tpl) if tpl is not None else None
