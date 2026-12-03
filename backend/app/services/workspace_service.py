import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlmodel import Session, select
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember, WorkspaceRole
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceDetailRead,
    WorkspaceMemberAdd,
    WorkspaceMemberRead,
    WorkspaceRead,
    WorkspaceUpdate,
)
from app.services.audit_service import emit_audit_event

class WorkspaceService:
    @staticmethod
    def create_workspace(session: Session, workspace_in: WorkspaceCreate, owner: User) -> Workspace:
        now = datetime.now(timezone.utc)
        workspace = Workspace(
            name=workspace_in.name,
            description=workspace_in.description,
            type=workspace_in.type.value,
            owner_id=owner.id,
            created_at=now,
            updated_at=now,
        )
        session.add(workspace)
        session.flush()

        member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner.id,
            role=WorkspaceRole.OWNER.value,
            joined_at=now,
        )
        session.add(member)

        # Audit: workspace created (FR-117)
        emit_audit_event(
            session=session,
            workspace_id=workspace.id,
            action="workspace_created",
            changed_by=owner.id,
            target_type="workspace",
            target_id=workspace.id,
            outcome="success",
            details={"workspace_type": workspace_in.type.value},
        )

        session.commit()
        session.refresh(workspace)
        return workspace

    @staticmethod
    def list_user_workspaces(session: Session, user: User) -> list[WorkspaceRead]:
        # Fetch memberships for this user
        memberships = session.exec(
            select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)
        ).all()
        
        ws_role_map = {m.workspace_id: m.role for m in memberships}
        ws_ids = list(ws_role_map.keys())

        # Also include any workspaces owned by the user (if any missing from memberships)
        owned_workspaces = session.exec(
            select(Workspace).where(Workspace.owner_id == user.id)
        ).all()
        for ow in owned_workspaces:
            if ow.id not in ws_role_map:
                ws_role_map[ow.id] = WorkspaceRole.OWNER.value
                ws_ids.append(ow.id)

        if not ws_ids:
            return []

        workspaces = session.exec(
            select(Workspace).where(Workspace.id.in_(ws_ids)).order_by(Workspace.created_at.desc())
        ).all()

        results = []
        for ws in workspaces:
            data = WorkspaceRead.model_validate(ws)
            data.current_user_role = ws_role_map.get(ws.id, WorkspaceRole.VIEWER.value)
            results.append(data)
        return results

    @staticmethod
    def get_workspace_detail(session: Session, workspace_id: uuid.UUID, current_user: User) -> WorkspaceDetailRead:
        workspace = session.get(Workspace, workspace_id)
        if not workspace:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

        # Fetch members with user info
        members = session.exec(
            select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id)
        ).all()

        user_ids = [m.user_id for m in members]
        users = session.exec(select(User).where(User.id.in_(user_ids))).all() if user_ids else []
        user_map = {u.id: u for u in users}

        member_reads = []
        current_role = None
        for m in members:
            u = user_map.get(m.user_id)
            if m.user_id == current_user.id:
                current_role = m.role
            member_reads.append(
                WorkspaceMemberRead(
                    id=m.id,
                    workspace_id=m.workspace_id,
                    user_id=m.user_id,
                    user_email=u.email if u else None,
                    user_full_name=u.full_name if u else None,
                    role=m.role,
                    joined_at=m.joined_at,
                )
            )

        if current_user.is_superuser:
            current_role = WorkspaceRole.OWNER.value
        elif workspace.owner_id == current_user.id and not current_role:
            current_role = WorkspaceRole.OWNER.value

        detail = WorkspaceDetailRead.model_validate(workspace)
        detail.current_user_role = current_role
        detail.members = member_reads
        return detail

    @staticmethod
    def update_workspace(
        session: Session, workspace: Workspace, update_in: WorkspaceUpdate, changed_by: uuid.UUID | None = None
    ) -> Workspace:
        updated_fields: list[str] = []
        if update_in.name is not None:
            workspace.name = update_in.name
            updated_fields.append("name")
        if update_in.description is not None:
            workspace.description = update_in.description
            updated_fields.append("description")
        workspace.updated_at = datetime.now(timezone.utc)
        session.add(workspace)

        # Audit: workspace updated (FR-117) — field names only, no free text
        if changed_by is not None:
            emit_audit_event(
                session=session,
                workspace_id=workspace.id,
                action="workspace_updated",
                changed_by=changed_by,
                target_type="workspace",
                target_id=workspace.id,
                outcome="success",
                details={"updated_fields": updated_fields} if updated_fields else None,
            )

        session.commit()
        session.refresh(workspace)
        return workspace

    @staticmethod
    def add_member(
        session: Session, workspace_id: uuid.UUID, member_in: WorkspaceMemberAdd, changed_by: uuid.UUID | None = None
    ) -> WorkspaceMember:
        target_user = None
        if member_in.user_id:
            target_user = session.get(User, member_in.user_id)
        elif member_in.email:
            target_user = session.exec(
                select(User).where(User.email == member_in.email.lower().strip())
            ).first()

        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User to add as member was not found",
            )

        # Check existing membership
        existing = session.exec(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == target_user.id,
            )
        ).first()

        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this workspace",
            )

        new_member = WorkspaceMember(
            workspace_id=workspace_id,
            user_id=target_user.id,
            role=member_in.role.value,
            joined_at=datetime.now(timezone.utc),
        )
        session.add(new_member)

        # Audit: member added (FR-117)
        if changed_by is not None:
            emit_audit_event(
                session=session,
                workspace_id=workspace_id,
                action="member_added",
                changed_by=changed_by,
                target_type="workspace_member",
                target_id=target_user.id,
                outcome="success",
                details={"role": member_in.role.value},
            )

        session.commit()
        session.refresh(new_member)
        return new_member

    @staticmethod
    def remove_member(
        session: Session, workspace: Workspace, user_id: uuid.UUID, changed_by: uuid.UUID | None = None
    ) -> None:
        if workspace.owner_id == user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the workspace owner from the workspace",
            )

        member = session.exec(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace.id,
                WorkspaceMember.user_id == user_id,
            )
        ).first()

        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Member not found in this workspace",
            )

        removed_role = member.role
        session.delete(member)

        # Audit: member removed (FR-117)
        if changed_by is not None:
            emit_audit_event(
                session=session,
                workspace_id=workspace.id,
                action="member_removed",
                changed_by=changed_by,
                target_type="workspace_member",
                target_id=user_id,
                outcome="success",
                details={"previous_role": removed_role},
            )

        session.commit()
