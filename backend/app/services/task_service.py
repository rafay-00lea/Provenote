"""
task_service.py — M11 Task & Project Conversion service (FR-096 .. FR-105).
"""
import re
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.core.config import settings
from app.models.decision import AuditEvent, DecisionRecord
from app.models.knowledge import KnowledgeItem
from app.models.review import ReviewActionLog, ReviewFlag, ReviewStatus
from app.models.task import (
    Project,
    ProjectLink,
    ProjectLinkEntityType,
    Task,
    TaskEvent,
    TaskSourceType,
    TaskStatus,
    TaskSuggestion,
    TaskSuggestionStatus,
)
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.schemas.knowledge import KnowledgeItemUpdate
from app.schemas.task import (
    ProjectCreate,
    ProjectDetailRead,
    ProjectFromNoteCreate,
    ProjectFromNoteResponse,
    ProjectLinkCreate,
    ProjectLinkedItemRead,
    ProjectRead,
    ProjectUpdate,
    TaskChecklistSyncResponse,
    TaskCreate,
    TaskDetailRead,
    TaskEventRead,
    TaskFromSourceCreate,
    TaskRead,
    TaskSuggestionAcceptRequest,
    TaskSuggestionRead,
    TaskUpdate,
)
from app.services.ai_service import AIProviderError, get_ai_provider
from app.services.audit_service import emit_audit_event
from app.services.knowledge_service import KnowledgeService, _deserialize_list

CHECKLIST_UNCHECKED_RE = re.compile(r"^(\s*[-*]\s*\[\s\]\s+)(.+?)\s*$")
CHECKLIST_ANY_RE = re.compile(r"^(\s*[-*]\s*\[)([ xX])(\]\s+)(.+?)\s*$")
TODO_ACTION_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:TODO|ACTION)\s*[:\-]\s*(.+?)\s*$", re.IGNORECASE)
PROJECT_BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+(?:\[\s*[xX ]?\s*\]\s+)?(.+?)\s*$")


def _normalize_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _normalize_text(text: str) -> str:
    return " ".join(text.strip().lower().split())


def extract_rule_action_items(content: str) -> list[str]:
    """Deterministically parse unchecked checklists, TODO:, and ACTION: lines."""
    items: list[str] = []
    seen: set[str] = set()
    for line in content.splitlines():
        candidate: str | None = None
        m_chk = CHECKLIST_UNCHECKED_RE.match(line)
        if m_chk:
            candidate = m_chk.group(2).strip()
        else:
            m_todo = TODO_ACTION_RE.match(line)
            if m_todo:
                candidate = m_todo.group(1).strip()
        if candidate:
            norm = _normalize_text(candidate)
            if norm and norm not in seen:
                seen.add(norm)
                items.append(candidate)
    return items


def extract_project_breakdown_items(content: str) -> list[str]:
    """Extract candidate breakdown steps for converting an idea note into a project."""
    items = extract_rule_action_items(content)
    seen = {_normalize_text(i) for i in items}
    for line in content.splitlines():
        m = PROJECT_BULLET_RE.match(line)
        if not m:
            continue
        candidate = m.group(1).strip()
        if candidate.lower().startswith(("todo:", "action:")):
            candidate = re.sub(r"^(?:todo|action)\s*:\s*", "", candidate, flags=re.I).strip()
        norm = _normalize_text(candidate)
        if norm and norm not in seen:
            seen.add(norm)
            items.append(candidate)
    return items


def _ensure_assignee_in_workspace(
    session: Session, workspace_id: uuid.UUID, assignee_id: uuid.UUID | None
) -> None:
    if assignee_id is None:
        return
    ws = session.get(Workspace, workspace_id)
    if ws and ws.owner_id == assignee_id:
        return
    member = session.exec(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == assignee_id,
        )
    ).first()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assignee must be a member of this workspace",
        )


def _record_task_event(
    session: Session,
    *,
    task: Task,
    actor_id: uuid.UUID,
    event: str,
    from_value: str | None = None,
    to_value: str | None = None,
) -> TaskEvent:
    ev = TaskEvent(
        task_id=task.id,
        workspace_id=task.workspace_id,
        actor_id=actor_id,
        event=event,
        from_value=from_value,
        to_value=to_value,
        at=datetime.now(timezone.utc),
    )
    session.add(ev)
    return ev


def _record_source_history(
    session: Session,
    *,
    task: Task,
    actor_id: uuid.UUID,
    action_label: str,
    summary: str,
) -> None:
    """FR-105: propagate task creation/status/completion into decision/review history."""
    if task.source_id is None:
        return
    now = datetime.now(timezone.utc)
    if task.source_type == TaskSourceType.DECISION.value:
        dec = session.exec(
            select(DecisionRecord).where(
                DecisionRecord.id == task.source_id,
                DecisionRecord.workspace_id == task.workspace_id,
            )
        ).first()
        if dec:
            session.add(
                AuditEvent(
                    workspace_id=task.workspace_id,
                    entity_type="decision",
                    entity_id=dec.id,
                    action=action_label,
                    changed_by=actor_id,
                    details=summary,
                    created_at=now,
                    occurred_at=now,
                    target_type="decision",
                    target_id=dec.id,
                    outcome="success",
                )
            )
    elif task.source_type == TaskSourceType.REVIEW.value:
        flag = session.exec(
            select(ReviewFlag).where(
                ReviewFlag.id == task.source_id,
                ReviewFlag.workspace_id == task.workspace_id,
            )
        ).first()
        if flag:
            session.add(
                ReviewActionLog(
                    flag_id=flag.id,
                    workspace_id=task.workspace_id,
                    reviewer_id=actor_id,
                    action=action_label,
                    notes=summary,
                    created_at=now,
                )
            )


def _compute_due_flags(task: Task, now: datetime, due_soon_days: int = 3) -> tuple[bool, bool]:
    due = _normalize_dt(task.due_date)
    if due is None or task.status == TaskStatus.DONE.value:
        return (False, False)
    is_overdue = due < now
    is_due_soon = due <= now + timedelta(days=due_soon_days)
    return (is_due_soon, is_overdue)


def _build_task_reads(session: Session, tasks: list[Task]) -> list[TaskRead]:
    if not tasks:
        return []
    now = datetime.now(timezone.utc)

    project_ids = list({t.project_id for t in tasks if t.project_id is not None})
    project_map: dict[uuid.UUID, str] = {}
    if project_ids:
        for p in session.exec(select(Project).where(Project.id.in_(project_ids))).all():
            project_map[p.id] = p.name

    user_ids = list({t.assignee_id for t in tasks if t.assignee_id is not None})
    user_map: dict[uuid.UUID, str] = {}
    if user_ids:
        for u in session.exec(select(User).where(User.id.in_(user_ids))).all():
            user_map[u.id] = u.full_name

    note_ids = list({t.source_id for t in tasks if t.source_id and t.source_type == TaskSourceType.NOTE.value})
    decision_ids = list({t.source_id for t in tasks if t.source_id and t.source_type == TaskSourceType.DECISION.value})
    source_title_map: dict[uuid.UUID, str] = {}
    if note_ids:
        for n in session.exec(select(KnowledgeItem).where(KnowledgeItem.id.in_(note_ids))).all():
            source_title_map[n.id] = n.title
    if decision_ids:
        for d in session.exec(select(DecisionRecord).where(DecisionRecord.id.in_(decision_ids))).all():
            source_title_map[d.id] = d.title

    results: list[TaskRead] = []
    for t in tasks:
        due_soon, overdue = _compute_due_flags(t, now)
        read = TaskRead.model_validate(t)
        read.project_name = project_map.get(t.project_id) if t.project_id else None
        read.assignee_name = user_map.get(t.assignee_id) if t.assignee_id else None
        read.source_title = source_title_map.get(t.source_id) if t.source_id else None
        read.is_due_soon = due_soon
        read.is_overdue = overdue
        results.append(read)
    return results


def _build_project_reads(session: Session, projects: list[Project]) -> list[ProjectRead]:
    if not projects:
        return []
    project_ids = [p.id for p in projects]
    tasks = session.exec(
        select(Task).where(Task.project_id.in_(project_ids))
    ).all()
    total_map: dict[uuid.UUID, int] = {}
    done_map: dict[uuid.UUID, int] = {}
    for t in tasks:
        if t.project_id is None:
            continue
        total_map[t.project_id] = total_map.get(t.project_id, 0) + 1
        if t.status == TaskStatus.DONE.value:
            done_map[t.project_id] = done_map.get(t.project_id, 0) + 1

    results: list[ProjectRead] = []
    for p in projects:
        total = total_map.get(p.id, 0)
        done = done_map.get(p.id, 0)
        ratio = round(done / total, 4) if total > 0 else 0.0
        pct = round((done / total) * 100) if total > 0 else 0
        read = ProjectRead.model_validate(p)
        read.total_tasks = total
        read.done_tasks = done
        read.progress_ratio = ratio
        read.progress_percent = pct
        results.append(read)
    return results


class TaskService:
    # -----------------------------------------------------------------------
    # Projects (FR-099, FR-100, FR-104)
    # -----------------------------------------------------------------------
    @staticmethod
    def create_project(
        session: Session,
        workspace_id: uuid.UUID,
        project_in: ProjectCreate,
        current_user: User,
        source_note_id: uuid.UUID | None = None,
    ) -> ProjectRead:
        now = datetime.now(timezone.utc)
        project = Project(
            workspace_id=workspace_id,
            name=project_in.name,
            goal=project_in.goal,
            status=project_in.status.value,
            start_date=_normalize_dt(project_in.start_date),
            end_date=_normalize_dt(project_in.end_date),
            source_note_id=source_note_id,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(project)
        session.flush()
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="project_created",
            changed_by=current_user.id,
            target_type="project",
            target_id=project.id,
            outcome="success",
            details={"status": project.status},
        )
        session.commit()
        session.refresh(project)
        return _build_project_reads(session, [project])[0]

    @staticmethod
    def get_project_or_404(
        session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID
    ) -> Project:
        project = session.exec(
            select(Project).where(
                Project.id == project_id,
                Project.workspace_id == workspace_id,
            )
        ).first()
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found in this workspace",
            )
        return project

    @staticmethod
    def list_projects(session: Session, workspace_id: uuid.UUID) -> list[ProjectRead]:
        projects = list(
            session.exec(
                select(Project)
                .where(Project.workspace_id == workspace_id)
                .order_by(Project.created_at.desc())
            ).all()
        )
        return _build_project_reads(session, projects)

    @staticmethod
    def update_project(
        session: Session,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        update_in: ProjectUpdate,
        current_user: User,
    ) -> ProjectRead:
        project = TaskService.get_project_or_404(session, workspace_id, project_id)
        updated_fields: list[str] = []
        if update_in.name is not None:
            project.name = update_in.name
            updated_fields.append("name")
        if update_in.goal is not None:
            project.goal = update_in.goal
            updated_fields.append("goal")
        if update_in.status is not None:
            project.status = update_in.status.value
            updated_fields.append("status")
        if update_in.start_date is not None:
            project.start_date = _normalize_dt(update_in.start_date)
            updated_fields.append("start_date")
        if update_in.end_date is not None:
            project.end_date = _normalize_dt(update_in.end_date)
            updated_fields.append("end_date")
        project.updated_at = datetime.now(timezone.utc)
        session.add(project)
        if updated_fields:
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="project_updated",
                changed_by=current_user.id,
                target_type="project",
                target_id=project.id,
                outcome="success",
                details={"updated_fields": updated_fields},
            )
        session.commit()
        session.refresh(project)
        return _build_project_reads(session, [project])[0]

    @staticmethod
    def link_entity_to_project(
        session: Session,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        link_in: ProjectLinkCreate,
        current_user: User,
    ) -> ProjectLinkedItemRead:
        project = TaskService.get_project_or_404(session, workspace_id, project_id)
        if link_in.entity_type == ProjectLinkEntityType.NOTE:
            entity = session.exec(
                select(KnowledgeItem).where(
                    KnowledgeItem.id == link_in.entity_id,
                    KnowledgeItem.workspace_id == workspace_id,
                )
            ).first()
            if not entity:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Note not found in this workspace",
                )
            title = entity.title
            ent_status = "archived" if entity.is_archived else "active"
        else:
            entity = session.exec(
                select(DecisionRecord).where(
                    DecisionRecord.id == link_in.entity_id,
                    DecisionRecord.workspace_id == workspace_id,
                )
            ).first()
            if not entity:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Decision not found in this workspace",
                )
            title = entity.title
            ent_status = entity.status

        existing = session.exec(
            select(ProjectLink).where(
                ProjectLink.project_id == project.id,
                ProjectLink.entity_type == link_in.entity_type.value,
                ProjectLink.entity_id == link_in.entity_id,
            )
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Item is already linked to this project",
            )

        link = ProjectLink(
            project_id=project.id,
            workspace_id=workspace_id,
            entity_type=link_in.entity_type.value,
            entity_id=link_in.entity_id,
            created_by=current_user.id,
            created_at=datetime.now(timezone.utc),
        )
        session.add(link)
        session.commit()
        session.refresh(link)
        return ProjectLinkedItemRead(
            id=link.id,
            entity_type=link.entity_type,
            entity_id=link.entity_id,
            title=title,
            status=ent_status,
            open_review_count=0,
            created_at=link.created_at,
        )

    @staticmethod
    def get_project_detail(
        session: Session, workspace_id: uuid.UUID, project_id: uuid.UUID
    ) -> ProjectDetailRead:
        project = TaskService.get_project_or_404(session, workspace_id, project_id)
        base_read = _build_project_reads(session, [project])[0]

        tasks = list(
            session.exec(
                select(Task)
                .where(Task.workspace_id == workspace_id, Task.project_id == project.id)
                .order_by(Task.created_at.desc())
            ).all()
        )
        task_reads = _build_task_reads(session, tasks)

        links = list(
            session.exec(
                select(ProjectLink)
                .where(ProjectLink.project_id == project.id)
                .order_by(ProjectLink.created_at.asc())
            ).all()
        )
        note_ids = [lk.entity_id for lk in links if lk.entity_type == ProjectLinkEntityType.NOTE.value]
        dec_ids = [lk.entity_id for lk in links if lk.entity_type == ProjectLinkEntityType.DECISION.value]

        note_map: dict[uuid.UUID, KnowledgeItem] = {}
        if note_ids:
            for n in session.exec(select(KnowledgeItem).where(KnowledgeItem.id.in_(note_ids))).all():
                note_map[n.id] = n
        dec_map: dict[uuid.UUID, DecisionRecord] = {}
        if dec_ids:
            for d in session.exec(select(DecisionRecord).where(DecisionRecord.id.in_(dec_ids))).all():
                dec_map[d.id] = d

        # Count open reviews on linked notes/decisions in this workspace (FR-104)
        all_linked_ids = note_ids + dec_ids
        open_review_map: dict[uuid.UUID, int] = {}
        if all_linked_ids:
            open_flags = session.exec(
                select(ReviewFlag).where(
                    ReviewFlag.workspace_id == workspace_id,
                    ReviewFlag.entity_id.in_(all_linked_ids),
                    ReviewFlag.status == ReviewStatus.PENDING.value,
                )
            ).all()
            for fl in open_flags:
                open_review_map[fl.entity_id] = open_review_map.get(fl.entity_id, 0) + 1

        linked_reads: list[ProjectLinkedItemRead] = []
        total_open_reviews = 0
        for lk in links:
            open_cnt = open_review_map.get(lk.entity_id, 0)
            total_open_reviews += open_cnt
            if lk.entity_type == ProjectLinkEntityType.NOTE.value:
                n = note_map.get(lk.entity_id)
                title = n.title if n else None
                st = ("archived" if n.is_archived else "active") if n else None
            else:
                d = dec_map.get(lk.entity_id)
                title = d.title if d else None
                st = d.status if d else None
            linked_reads.append(
                ProjectLinkedItemRead(
                    id=lk.id,
                    entity_type=lk.entity_type,
                    entity_id=lk.entity_id,
                    title=title,
                    status=st,
                    open_review_count=open_cnt,
                    created_at=lk.created_at,
                )
            )

        suggestions = list(
            session.exec(
                select(TaskSuggestion)
                .where(
                    TaskSuggestion.workspace_id == workspace_id,
                    TaskSuggestion.project_id == project.id,
                    TaskSuggestion.status == TaskSuggestionStatus.SUGGESTED.value,
                )
                .order_by(TaskSuggestion.created_at.asc())
            ).all()
        )

        return ProjectDetailRead(
            **base_read.model_dump(),
            tasks=task_reads,
            linked_items=linked_reads,
            open_review_count=total_open_reviews,
            suggested_tasks=[TaskSuggestionRead.model_validate(s) for s in suggestions],
        )

    @staticmethod
    def create_project_from_note(
        session: Session,
        workspace_id: uuid.UUID,
        req: ProjectFromNoteCreate,
        current_user: User,
    ) -> ProjectFromNoteResponse:
        """FR-100: create project linked to note and propose a labelled breakdown
        (NO tasks are created until the user accepts suggestions)."""
        latest_note = KnowledgeService.get_latest_version(session, workspace_id, req.note_id)
        now = datetime.now(timezone.utc)
        project = Project(
            workspace_id=workspace_id,
            name=(req.name.strip() if req.name and req.name.strip() else latest_note.title)[:255],
            goal=req.goal if req.goal is not None else latest_note.content[:300],
            status="active",
            start_date=_normalize_dt(req.start_date),
            end_date=_normalize_dt(req.end_date),
            source_note_id=latest_note.id,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(project)
        session.flush()

        session.add(
            ProjectLink(
                project_id=project.id,
                workspace_id=workspace_id,
                entity_type=ProjectLinkEntityType.NOTE.value,
                entity_id=latest_note.id,
                created_by=current_user.id,
                created_at=now,
            )
        )

        suggested = TaskService._propose_suggestions_for_note(
            session=session,
            workspace_id=workspace_id,
            note=latest_note,
            current_user=current_user,
            project_id=project.id,
            breakdown_mode=True,
        )
        emit_audit_event(
            session=session,
            workspace_id=workspace_id,
            action="project_created",
            changed_by=current_user.id,
            target_type="project",
            target_id=project.id,
            outcome="success",
            details={"status": project.status},
        )
        session.commit()
        session.refresh(project)
        project_read = _build_project_reads(session, [project])[0]
        return ProjectFromNoteResponse(
            project=project_read,
            suggested_tasks=[TaskSuggestionRead.model_validate(s) for s in suggested],
        )

    # -----------------------------------------------------------------------
    # Tasks CRUD & Conversion (FR-096, FR-097, FR-101, FR-103, FR-105)
    # -----------------------------------------------------------------------
    @staticmethod
    def create_task(
        session: Session,
        workspace_id: uuid.UUID,
        task_in: TaskCreate,
        current_user: User,
    ) -> TaskRead:
        if task_in.project_id is not None:
            TaskService.get_project_or_404(session, workspace_id, task_in.project_id)
        _ensure_assignee_in_workspace(session, workspace_id, task_in.assignee_id)

        now = datetime.now(timezone.utc)
        task = Task(
            workspace_id=workspace_id,
            project_id=task_in.project_id,
            title=task_in.title,
            description=task_in.description,
            status=task_in.status.value,
            priority=task_in.priority.value,
            due_date=_normalize_dt(task_in.due_date),
            assignee_id=task_in.assignee_id,
            source_type=TaskSourceType.MANUAL.value,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(task)
        session.flush()
        _record_task_event(
            session,
            task=task,
            actor_id=current_user.id,
            event="created",
            to_value=task.status,
        )
        session.commit()
        session.refresh(task)
        return _build_task_reads(session, [task])[0]

    @staticmethod
    def create_task_from_source(
        session: Session,
        workspace_id: uuid.UUID,
        req: TaskFromSourceCreate,
        current_user: User,
    ) -> TaskRead:
        if req.project_id is not None:
            TaskService.get_project_or_404(session, workspace_id, req.project_id)
        _ensure_assignee_in_workspace(session, workspace_id, req.assignee_id)

        resolved_source_id = req.source_id
        resolved_version = req.source_version
        default_title = req.selected_text or req.title or "Follow-up task"

        if req.source_type == TaskSourceType.NOTE:
            note = KnowledgeService.get_item(session, workspace_id, req.source_id)
            if resolved_version is None:
                resolved_version = note.version_number
            default_title = req.title or req.selected_text or f"Follow up: {note.title}"
        elif req.source_type == TaskSourceType.DECISION:
            dec = session.exec(
                select(DecisionRecord).where(
                    DecisionRecord.id == req.source_id,
                    DecisionRecord.workspace_id == workspace_id,
                )
            ).first()
            if not dec:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Decision not found in this workspace",
                )
            default_title = req.title or req.selected_text or f"Action for decision: {dec.title}"
        elif req.source_type == TaskSourceType.REVIEW:
            flag = session.exec(
                select(ReviewFlag).where(
                    ReviewFlag.id == req.source_id,
                    ReviewFlag.workspace_id == workspace_id,
                )
            ).first()
            if not flag:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Review flag not found in this workspace",
                )
            default_title = req.title or req.selected_text or f"Resolve review: {flag.flag_type}"

        final_title = (req.title.strip() if req.title and req.title.strip() else default_title)[:255]
        if not final_title:
            raise HTTPException(status_code=422, detail="Task title cannot be empty")

        now = datetime.now(timezone.utc)
        task = Task(
            workspace_id=workspace_id,
            project_id=req.project_id,
            title=final_title,
            description=req.description,
            status=TaskStatus.TODO.value,
            priority=req.priority.value,
            due_date=_normalize_dt(req.due_date),
            assignee_id=req.assignee_id,
            source_type=req.source_type.value,
            source_id=resolved_source_id,
            source_version=resolved_version,
            source_excerpt=req.selected_text or final_title,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(task)
        session.flush()
        _record_task_event(
            session,
            task=task,
            actor_id=current_user.id,
            event="created",
            to_value=task.status,
        )
        _record_source_history(
            session,
            task=task,
            actor_id=current_user.id,
            action_label="task_created",
            summary=f"Linked task created ({task.status})",
        )
        session.commit()
        session.refresh(task)
        return _build_task_reads(session, [task])[0]

    @staticmethod
    def get_task_or_404(
        session: Session, workspace_id: uuid.UUID, task_id: uuid.UUID
    ) -> Task:
        task = session.exec(
            select(Task).where(Task.id == task_id, Task.workspace_id == workspace_id)
        ).first()
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found in this workspace",
            )
        return task

    @staticmethod
    def list_tasks(
        session: Session,
        workspace_id: uuid.UUID,
        *,
        status_filter: TaskStatus | None = None,
        assignee_id: uuid.UUID | None = None,
        project_id: uuid.UUID | None = None,
        source_type: TaskSourceType | None = None,
        source_id: uuid.UUID | None = None,
        due_before: datetime | None = None,
        due_after: datetime | None = None,
    ) -> list[TaskRead]:
        query = select(Task).where(Task.workspace_id == workspace_id)
        if status_filter is not None:
            query = query.where(Task.status == status_filter.value)
        if assignee_id is not None:
            query = query.where(Task.assignee_id == assignee_id)
        if project_id is not None:
            query = query.where(Task.project_id == project_id)
        if source_type is not None:
            query = query.where(Task.source_type == source_type.value)
        if source_id is not None:
            if source_type == TaskSourceType.NOTE:
                # Match either the requested note version or any version sharing its root_item_id
                note = session.exec(
                    select(KnowledgeItem).where(
                        KnowledgeItem.id == source_id,
                        KnowledgeItem.workspace_id == workspace_id,
                    )
                ).first()
                if note:
                    lineage_ids = list(
                        session.exec(
                            select(KnowledgeItem.id).where(
                                KnowledgeItem.workspace_id == workspace_id,
                                KnowledgeItem.root_item_id == note.root_item_id,
                            )
                        ).all()
                    )
                    query = query.where(Task.source_id.in_(lineage_ids))
                else:
                    query = query.where(Task.source_id == source_id)
            else:
                query = query.where(Task.source_id == source_id)
        if due_before is not None:
            query = query.where(Task.due_date <= _normalize_dt(due_before))
        if due_after is not None:
            query = query.where(Task.due_date >= _normalize_dt(due_after))

        tasks = list(session.exec(query.order_by(Task.created_at.desc())).all())
        return _build_task_reads(session, tasks)

    @staticmethod
    def get_task_detail(
        session: Session, workspace_id: uuid.UUID, task_id: uuid.UUID
    ) -> TaskDetailRead:
        task = TaskService.get_task_or_404(session, workspace_id, task_id)
        task_read = _build_task_reads(session, [task])[0]

        events = list(
            session.exec(
                select(TaskEvent)
                .where(TaskEvent.task_id == task.id)
                .order_by(TaskEvent.at.asc())
            ).all()
        )
        actor_ids = list({e.actor_id for e in events})
        actor_map: dict[uuid.UUID, str] = {}
        if actor_ids:
            for u in session.exec(select(User).where(User.id.in_(actor_ids))).all():
                actor_map[u.id] = u.full_name

        event_reads = [
            TaskEventRead(
                id=e.id,
                task_id=e.task_id,
                actor_id=e.actor_id,
                actor_name=actor_map.get(e.actor_id),
                event=e.event,
                from_value=e.from_value,
                to_value=e.to_value,
                at=e.at,
            )
            for e in events
        ]
        return TaskDetailRead(**task_read.model_dump(), events=event_reads)

    @staticmethod
    def update_task(
        session: Session,
        workspace_id: uuid.UUID,
        task_id: uuid.UUID,
        update_in: TaskUpdate,
        current_user: User,
    ) -> TaskRead:
        task = TaskService.get_task_or_404(session, workspace_id, task_id)
        if update_in.project_id is not None:
            TaskService.get_project_or_404(session, workspace_id, update_in.project_id)
        if update_in.assignee_id is not None:
            _ensure_assignee_in_workspace(session, workspace_id, update_in.assignee_id)

        changes: list[str] = []
        if update_in.title is not None and update_in.title != task.title:
            changes.append("title")
            task.title = update_in.title
        if update_in.description is not None and update_in.description != task.description:
            changes.append("description")
            task.description = update_in.description
        if update_in.project_id is not None and update_in.project_id != task.project_id:
            changes.append("project_id")
            task.project_id = update_in.project_id
        if update_in.priority is not None and update_in.priority.value != task.priority:
            changes.append("priority")
            task.priority = update_in.priority.value
        if update_in.due_date is not None:
            changes.append("due_date")
            task.due_date = _normalize_dt(update_in.due_date)
        if update_in.assignee_id is not None and update_in.assignee_id != task.assignee_id:
            changes.append("assignee_id")
            task.assignee_id = update_in.assignee_id

        if changes:
            task.updated_at = datetime.now(timezone.utc)
            session.add(task)
            _record_task_event(
                session,
                task=task,
                actor_id=current_user.id,
                event="updated",
                to_value=",".join(changes),
            )
            session.commit()
            session.refresh(task)
        return _build_task_reads(session, [task])[0]

    @staticmethod
    def update_task_status(
        session: Session,
        workspace_id: uuid.UUID,
        task_id: uuid.UUID,
        new_status: TaskStatus,
        current_user: User,
    ) -> TaskRead:
        task = TaskService.get_task_or_404(session, workspace_id, task_id)
        old_status = task.status
        if old_status != new_status.value:
            task.status = new_status.value
            task.updated_at = datetime.now(timezone.utc)
            session.add(task)
            ev_name = "completed" if new_status == TaskStatus.DONE else "status_changed"
            _record_task_event(
                session,
                task=task,
                actor_id=current_user.id,
                event=ev_name,
                from_value=old_status,
                to_value=new_status.value,
            )
            _record_source_history(
                session,
                task=task,
                actor_id=current_user.id,
                action_label=f"task_{ev_name}",
                summary=f"Linked task transitioned {old_status} -> {new_status.value}",
            )
            session.commit()
            session.refresh(task)
        return _build_task_reads(session, [task])[0]

    @staticmethod
    def get_due_reminders(
        session: Session,
        workspace_id: uuid.UUID,
        current_user: User,
        days: int = 3,
    ) -> list[TaskRead]:
        now = datetime.now(timezone.utc)
        horizon = now + timedelta(days=days)
        tasks = list(
            session.exec(
                select(Task)
                .where(
                    Task.workspace_id == workspace_id,
                    Task.status != TaskStatus.DONE.value,
                    Task.due_date.is_not(None),
                    Task.due_date <= horizon,
                )
                .order_by(Task.due_date.asc())
            ).all()
        )
        # Scope reminders to current user (assigned to them, or unassigned tasks they created)
        mine = [
            t
            for t in tasks
            if t.assignee_id == current_user.id
            or (t.assignee_id is None and t.created_by == current_user.id)
        ]
        return _build_task_reads(session, mine)

    # -----------------------------------------------------------------------
    # Task Suggestions from Notes (FR-098)
    # -----------------------------------------------------------------------
    @staticmethod
    def _propose_suggestions_for_note(
        session: Session,
        *,
        workspace_id: uuid.UUID,
        note: KnowledgeItem,
        current_user: User,
        project_id: uuid.UUID | None = None,
        breakdown_mode: bool = False,
        include_ai: bool = True,
    ) -> list[TaskSuggestion]:
        rule_texts = (
            extract_project_breakdown_items(note.content)
            if breakdown_mode
            else extract_rule_action_items(note.content)
        )
        candidates: list[tuple[str, str]] = [(t, "rule") for t in rule_texts]
        seen_norm = {_normalize_text(t) for t in rule_texts}

        # AI policy gate: only call provider when enabled and note has content
        ai_enabled = include_ai and settings.AI_PROVIDER.lower() not in ("disabled", "none", "off")
        if ai_enabled and note.content.strip():
            try:
                ai_items = get_ai_provider().suggest_tasks(note.title, note.content)
            except AIProviderError:
                ai_items = []
            for item_txt in ai_items:
                norm = _normalize_text(item_txt)
                if norm and norm not in seen_norm:
                    seen_norm.add(norm)
                    candidates.append((item_txt.strip(), "ai"))

        existing_rows = list(
            session.exec(
                select(TaskSuggestion).where(
                    TaskSuggestion.workspace_id == workspace_id,
                    TaskSuggestion.source_note_id == note.id,
                    TaskSuggestion.source_version == note.version_number,
                )
            ).all()
        )
        existing_by_norm = {row.normalized_text: row for row in existing_rows}

        now = datetime.now(timezone.utc)
        for text, method in candidates:
            norm = _normalize_text(text)
            if norm in existing_by_norm:
                # Never re-propose rejected or already accepted/suggested text+version
                continue
            s = TaskSuggestion(
                workspace_id=workspace_id,
                source_note_id=note.id,
                source_version=note.version_number,
                project_id=project_id,
                text=text,
                normalized_text=norm,
                status=TaskSuggestionStatus.SUGGESTED.value,
                method=method,
                created_by=current_user.id,
                created_at=now,
            )
            session.add(s)
            existing_by_norm[norm] = s

        session.flush()
        active = [
            row
            for row in existing_by_norm.values()
            if row.status == TaskSuggestionStatus.SUGGESTED.value
            and (project_id is None or row.project_id == project_id)
        ]
        active.sort(key=lambda r: r.created_at)
        return active

    @staticmethod
    def scan_note_suggestions(
        session: Session,
        workspace_id: uuid.UUID,
        note_id: uuid.UUID,
        current_user: User,
        include_ai: bool = True,
    ) -> list[TaskSuggestionRead]:
        latest = KnowledgeService.get_latest_version(session, workspace_id, note_id)
        active = TaskService._propose_suggestions_for_note(
            session=session,
            workspace_id=workspace_id,
            note=latest,
            current_user=current_user,
            include_ai=include_ai,
        )
        session.commit()
        return [TaskSuggestionRead.model_validate(s) for s in active]

    @staticmethod
    def list_note_suggestions(
        session: Session,
        workspace_id: uuid.UUID,
        note_id: uuid.UUID,
        status_filter: TaskSuggestionStatus | None = None,
    ) -> list[TaskSuggestionRead]:
        note = KnowledgeService.get_latest_version(session, workspace_id, note_id)
        query = select(TaskSuggestion).where(
            TaskSuggestion.workspace_id == workspace_id,
            TaskSuggestion.source_note_id == note.id,
            TaskSuggestion.source_version == note.version_number,
        )
        if status_filter is not None:
            query = query.where(TaskSuggestion.status == status_filter.value)
        rows = list(session.exec(query.order_by(TaskSuggestion.created_at.asc())).all())
        return [TaskSuggestionRead.model_validate(s) for s in rows]

    @staticmethod
    def accept_suggestion(
        session: Session,
        workspace_id: uuid.UUID,
        suggestion_id: uuid.UUID,
        accept_in: TaskSuggestionAcceptRequest,
        current_user: User,
    ) -> TaskRead:
        suggestion = session.exec(
            select(TaskSuggestion).where(
                TaskSuggestion.id == suggestion_id,
                TaskSuggestion.workspace_id == workspace_id,
            )
        ).first()
        if not suggestion:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task suggestion not found in this workspace",
            )
        if suggestion.status != TaskSuggestionStatus.SUGGESTED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Suggestion is already {suggestion.status}",
            )

        target_project_id = accept_in.project_id or suggestion.project_id
        if target_project_id is not None:
            TaskService.get_project_or_404(session, workspace_id, target_project_id)
        _ensure_assignee_in_workspace(session, workspace_id, accept_in.assignee_id)

        now = datetime.now(timezone.utc)
        title = (accept_in.title.strip() if accept_in.title and accept_in.title.strip() else suggestion.text)[:255]
        task = Task(
            workspace_id=workspace_id,
            project_id=target_project_id,
            title=title,
            description="",
            status=TaskStatus.TODO.value,
            priority=accept_in.priority.value,
            due_date=_normalize_dt(accept_in.due_date),
            assignee_id=accept_in.assignee_id,
            source_type=TaskSourceType.NOTE.value,
            source_id=suggestion.source_note_id,
            source_version=suggestion.source_version,
            source_excerpt=suggestion.text,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(task)
        session.flush()

        _record_task_event(
            session,
            task=task,
            actor_id=current_user.id,
            event="created",
            to_value=task.status,
        )
        suggestion.status = TaskSuggestionStatus.ACCEPTED.value
        suggestion.created_task_id = task.id
        suggestion.decided_at = now
        suggestion.decided_by = current_user.id
        session.add(suggestion)
        session.commit()
        session.refresh(task)
        return _build_task_reads(session, [task])[0]

    @staticmethod
    def reject_suggestion(
        session: Session,
        workspace_id: uuid.UUID,
        suggestion_id: uuid.UUID,
        current_user: User,
    ) -> TaskSuggestionRead:
        suggestion = session.exec(
            select(TaskSuggestion).where(
                TaskSuggestion.id == suggestion_id,
                TaskSuggestion.workspace_id == workspace_id,
            )
        ).first()
        if not suggestion:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task suggestion not found in this workspace",
            )
        if suggestion.status != TaskSuggestionStatus.SUGGESTED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Suggestion is already {suggestion.status}",
            )
        suggestion.status = TaskSuggestionStatus.REJECTED.value
        suggestion.decided_at = datetime.now(timezone.utc)
        suggestion.decided_by = current_user.id
        session.add(suggestion)
        session.commit()
        session.refresh(suggestion)
        return TaskSuggestionRead.model_validate(suggestion)

    # -----------------------------------------------------------------------
    # Explicit Checklist Consistency Sync (FR-102)
    # -----------------------------------------------------------------------
    @staticmethod
    def sync_checklist(
        session: Session,
        workspace_id: uuid.UUID,
        task_id: uuid.UUID,
        direction: str,
        current_user: User,
    ) -> TaskChecklistSyncResponse:
        task = TaskService.get_task_or_404(session, workspace_id, task_id)
        if task.source_type != TaskSourceType.NOTE.value or task.source_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Checklist sync requires a task linked to a source note",
            )

        latest = KnowledgeService.get_latest_version(session, workspace_id, task.source_id)
        target_norms = {
            _normalize_text(x)
            for x in (task.source_excerpt, task.title)
            if x and x.strip()
        }

        lines = latest.content.splitlines()
        matched_idx: int | None = None
        matched_checked: bool = False
        matched_groups: tuple[str, str, str, str] | None = None

        for idx, line in enumerate(lines):
            m = CHECKLIST_ANY_RE.match(line)
            if not m:
                continue
            item_text_norm = _normalize_text(m.group(4))
            if item_text_norm in target_norms:
                matched_idx = idx
                matched_checked = m.group(2).lower() == "x"
                matched_groups = (m.group(1), m.group(2), m.group(3), m.group(4))
                break

        if matched_idx is None or matched_groups is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Matching checklist item not found in latest note version",
            )

        changed = False
        if direction == "task_to_note":
            desired_checked = task.status == TaskStatus.DONE.value
            if matched_checked != desired_checked:
                prefix, _, mid, body = matched_groups
                mark = "x" if desired_checked else " "
                lines[matched_idx] = f"{prefix}{mark}{mid}{body}"
                new_content = "\n".join(lines)
                new_note = KnowledgeService.update_item(
                    session,
                    workspace_id,
                    latest.id,
                    KnowledgeItemUpdate(
                        title=latest.title,
                        content=new_content,
                        tags=_deserialize_list(latest.tags),
                        source_references=_deserialize_list(latest.source_references),
                        review_date=latest.review_date,
                    ),
                    changed_by=current_user.id,
                )
                task.source_id = new_note.id
                task.source_version = new_note.version_number
                task.updated_at = datetime.now(timezone.utc)
                session.add(task)
                _record_task_event(
                    session,
                    task=task,
                    actor_id=current_user.id,
                    event="checklist_synced",
                    from_value=f"note_v{latest.version_number}",
                    to_value=f"note_v{new_note.version_number}:[{mark}]",
                )
                session.commit()
                session.refresh(task)
                latest = new_note
                changed = True
        elif direction == "note_to_task":
            if matched_checked and task.status != TaskStatus.DONE.value:
                old_status = task.status
                task.status = TaskStatus.DONE.value
                task.updated_at = datetime.now(timezone.utc)
                session.add(task)
                _record_task_event(
                    session,
                    task=task,
                    actor_id=current_user.id,
                    event="checklist_synced",
                    from_value=old_status,
                    to_value=TaskStatus.DONE.value,
                )
                session.commit()
                session.refresh(task)
                changed = True
            elif not matched_checked and task.status == TaskStatus.DONE.value:
                task.status = TaskStatus.TODO.value
                task.updated_at = datetime.now(timezone.utc)
                session.add(task)
                _record_task_event(
                    session,
                    task=task,
                    actor_id=current_user.id,
                    event="checklist_synced",
                    from_value=TaskStatus.DONE.value,
                    to_value=TaskStatus.TODO.value,
                )
                session.commit()
                session.refresh(task)
                changed = True

        return TaskChecklistSyncResponse(
            task=_build_task_reads(session, [task])[0],
            note_id=latest.id,
            note_version=latest.version_number,
            synced_direction=direction,
            changed=changed,
        )
