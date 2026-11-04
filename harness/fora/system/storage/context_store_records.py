"""Record-oriented CRUD mixin for ContextStore."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

import re

from .context_store_models import *  # noqa: F401,F403

_SAFE_RECORD_ID_RE = re.compile(r"[A-Za-z0-9_\-]{1,128}")


class ContextStoreRecordsMixin:
    def list_items(
        self,
        *,
        limit: Optional[int] = None,
        kind: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[ItemRecord]:
        items = list(self.items)
        if kind is not None and str(kind).strip():
            expected_kind = str(kind).strip().lower()
            items = [item for item in items if item.kind.strip().lower() == expected_kind]
        if session_id is not None and str(session_id).strip():
            expected_session_id = str(session_id).strip()
            items = [
                item for item in items if item.session_id.strip() == expected_session_id
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_item(self, item_id: str) -> Optional[ItemRecord]:
        return next((item for item in self.items if item.item_id == item_id), None)

    def create_item(
        self,
        *,
        kind: str = "response",
        content: str,
        title: str = "",
        media_type: str = "",
        data_ref: str = "",
        tags: Optional[List[str]] = None,
        related_vision_ids: Optional[List[str]] = None,
        related_tool_ids: Optional[List[str]] = None,
        session_id: str = "",
        provenance: Optional[ProvenanceMetadata] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> ItemRecord:
        record = ItemRecord(
            item_id=_new_id("item"),
            kind=str(kind or "response").strip() or "response",
            content=str(content or ""),
            title=str(title or "").strip(),
            media_type=str(media_type or "").strip(),
            data_ref=str(data_ref or "").strip(),
            tags=_normalize_tags(tags),
            related_vision_ids=_normalize_tokens(related_vision_ids),
            related_tool_ids=_normalize_tokens(related_tool_ids),
            session_id=str(session_id or "").strip(),
            provenance=provenance
            or ProvenanceMetadata(created_by="agent.runtime", source="local"),
        )
        written = self._write_item_record(record)
        self._audit_runtime_crud(
            resource="items",
            operation="create",
            resource_id=written.item_id,
            before=None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_item(
        self,
        item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
        **updates: Any,
    ) -> Optional[ItemRecord]:
        record = self.get_item(item_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name == "kind" and value is not None:
                token = str(value).strip()
                if token:
                    record.kind = token
                continue
            if field_name == "content" and value is not None:
                record.content = str(value)
                continue
            if field_name in {"title", "media_type", "data_ref", "session_id"}:
                if value is not None:
                    setattr(record, field_name, str(value).strip())
                continue
            if field_name == "tags" and value is not None:
                record.tags = _normalize_tags(value)
                continue
            if field_name in {"related_vision_ids", "related_tool_ids"} and value is not None:
                setattr(record, field_name, _normalize_tokens(value))
                continue
            if field_name == "promoted_to_vision_id":
                record.promoted_to_vision_id = self._parse_optional_text(value)
        written = self._write_item_record(record)
        self._audit_runtime_crud(
            resource="items",
            operation="update",
            resource_id=written.item_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def delete_item(
        self,
        item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_item(item_id)
        if record is None:
            return False
        before_payload = record.to_dict()
        self.items = [item for item in self.items if item.item_id != item_id]
        self._item_record_path(item_id).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="items",
            operation="delete",
            resource_id=item_id,
            before=before_payload,
            after={"item_id": item_id, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def promote_item_to_vision(
        self,
        item_id: str,
        *,
        kind: Optional[str] = None,
        title: str = "",
        source: str = "item",
        description: str = "",
        notes: str = "",
        tags: Optional[List[str]] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> VisionRecord:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError(f"Unknown item: {item_id}")

        promoted_id = self._parse_optional_text(item.promoted_to_vision_id)
        if promoted_id:
            existing = self.get_vision_record(promoted_id)
            if existing is not None:
                return existing

        location = str(item.data_ref or "").strip()
        if not location:
            extension = mimetypes.guess_extension(str(item.media_type or "").strip()) or ".txt"
            target = self.media_dir / f"{item.item_id}{extension}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.content, encoding="utf-8")
            created_media_path = target
            location = self._to_stored_location(target)

        merged_tags = sorted({*item.tags, *_normalize_tags(tags)})
        created_media_path = None
        asset = self.create_vision(
            kind=str(kind or item.kind).strip() or "item",
            title=str(title or item.title).strip() or item.item_id,
            source=str(source or "item").strip() or "item",
            location=location,
            preview=item.content,
            tags=merged_tags,
            description=str(description or ""),
            notes=str(notes or ""),
            audit_actor=audit_actor,
            audit_actor_id=audit_actor_id,
        )
        try:
            updated = self.update_item(
                item_id,
                promoted_to_vision_id=asset.id,
                audit_actor=audit_actor,
                audit_actor_id=audit_actor_id,
            )
        except Exception:
            self.delete_vision(asset.id, delete_file=False)
            if created_media_path is not None:
                created_media_path.unlink(missing_ok=True)
            raise
        if updated is None:
            self.delete_vision(asset.id, delete_file=False)
            if created_media_path is not None:
                created_media_path.unlink(missing_ok=True)
            raise RuntimeError(f"Failed to persist promoted item: {item_id}")
        record = self.get_vision_record(asset.id)
        if record is None:
            raise RuntimeError(f"Failed to build promoted vision record: {asset.id}")
        return record

    def list_work_items(
        self,
        *,
        limit: Optional[int] = None,
        status: Optional[str] = None,
        kind: Optional[str] = None,
    ) -> List[WorkItemRecord]:
        items = list(self.work_items)
        if status is not None and str(status).strip():
            expected_status = str(status).strip().lower()
            items = [
                item
                for item in items
                if str(item.status).strip().lower() == expected_status
            ]
        if kind is not None and str(kind).strip():
            expected_kind = str(kind).strip().lower()
            items = [
                item for item in items if str(item.kind).strip().lower() == expected_kind
            ]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_work_item(self, work_item_id: str) -> Optional[WorkItemRecord]:
        return next(
            (item for item in self.work_items if item.work_item_id == work_item_id),
            None,
        )

    def list_action_logs(
        self,
        *,
        limit: Optional[int] = None,
        tool_name: Optional[str] = None,
        status: Optional[str] = None,
        job_id: Optional[str] = None,
    ) -> List[ActionLogRecord]:
        items = list(self.action_logs)
        if tool_name is not None and str(tool_name).strip():
            expected_tool = str(tool_name).strip().lower()
            items = [
                item
                for item in items
                if str(item.tool_name).strip().lower() == expected_tool
            ]
        if status is not None and str(status).strip():
            expected_status = str(status).strip().lower()
            items = [
                item
                for item in items
                if str(item.status).strip().lower() == expected_status
            ]
        if job_id is not None and str(job_id).strip():
            expected_job_id = str(job_id).strip()
            items = [item for item in items if str(item.job_id).strip() == expected_job_id]
        items.sort(key=lambda item: item.created_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_action_log(self, action_id: str) -> Optional[ActionLogRecord]:
        return next(
            (item for item in self.action_logs if item.action_id == action_id),
            None,
        )

    def update_action_log(self, action_id: str, **updates: Any) -> Optional[ActionLogRecord]:
        record = self.get_action_log(action_id)
        if record is None:
            return None

        dict_fields = {
            "input_summary",
            "input_payload",
            "output",
            "cost",
            "confirmation",
            "budget_snapshot",
            "risk",
            "approval_request",
        }
        scalar_fields = {
            "action_type",
            "status",
            "tool_name",
            "error",
            "job_id",
            "checkpoint_id",
            "related_action_id",
            "storage_ref",
            "created_at",
            "completed_at",
        }

        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name in dict_fields and value is not None:
                setattr(record, field_name, deepcopy(dict(value)))
                continue
            if field_name in scalar_fields and value is not None:
                setattr(record, field_name, str(value) if field_name != "status" else str(value))

        if "status" in updates and "completed_at" not in updates:
            new_status = updates.get("status")
            if new_status is not None and str(new_status).strip().lower() in {
                "completed",
                "succeeded",
                "complete",
                "blocked",
                "failed",
                "cancelled",
                "canceled",
                "approved",
            }:
                record.completed_at = _utc_now()
        self.action_logs = [
            item if item.action_id != action_id else record for item in self.action_logs
        ]
        self._write_record(self._record_path(self.action_logs_dir, action_id), record.to_dict())
        return record

    def list_job_checkpoints(
        self,
        job_id: str,
        *,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        token = str(job_id).strip()
        if not token:
            raise ValueError("job_id is required.")
        items = [
            deepcopy(item)
            for item in self.job_checkpoints
            if str(item.get("job_id", "")).strip() == token
        ]
        items.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_job_checkpoint(self, checkpoint_id: str) -> Optional[Dict[str, Any]]:
        token = str(checkpoint_id).strip()
        if not token:
            return None
        for item in self.job_checkpoints:
            if str(item.get("checkpoint_id", "")).strip() == token:
                return deepcopy(item)
        return None

    def list_saved_views(self, *, limit: Optional[int] = None) -> List[SavedViewRecord]:
        items = list(self.saved_views)
        items.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_saved_view(self, view_id: str) -> Optional[SavedViewRecord]:
        return next((item for item in self.saved_views if item.view_id == view_id), None)

    def get_vagueness(self) -> List[VaguenessItem]:
        return list(self.vagueness)

    def get_vagueness_item(self, vagueness_id: str) -> Optional[VaguenessItem]:
        return next((item for item in self.vagueness if item.id == vagueness_id), None)

    def get_unresolved_vagueness(
        self, limit: Optional[int] = None
    ) -> List[VaguenessItem]:
        items = [item for item in self.vagueness if not item.resolved]
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_visions_for_turn(self, turn_id: str) -> List[VisionAsset]:
        turn = self.get_turn(turn_id)
        if turn is None:
            return []
        return [asset for asset in self.visions if asset.id in turn.vision_ids]

    def get_vagueness_for_turn(self, turn_id: str) -> List[VaguenessItem]:
        turn = self.get_turn(turn_id)
        if turn is None:
            return []
        return [item for item in self.vagueness if item.id in turn.vagueness_ids]


    def delete_vagueness(self, vagueness_id: str) -> bool:
        """Delete a vagueness item and unlink it from turns."""
        index = next(
            (i for i, item in enumerate(self.vagueness) if item.id == vagueness_id), -1
        )
        if index < 0:
            return False

        self.vagueness.pop(index)
        for turn in self.turns:
            if vagueness_id in turn.vagueness_ids:
                turn.vagueness_ids = [
                    item for item in turn.vagueness_ids if item != vagueness_id
                ]

        self._save()
        return True

    def link_vagueness_to_vision(self, vagueness_id: str, vision_id: str) -> bool:
        """Associate a vagueness item with a vision asset."""
        vagueness = self.get_vagueness_item(vagueness_id)
        vision = self.get_vision(vision_id)
        if vagueness is None or vision is None:
            return False

        if vision_id in vagueness.linked_vision_ids:
            return False

        vagueness.linked_vision_ids.append(vision_id)
        self._save()
        return True

    def create_turn(
        self,
        query: str,
        response: str,
        vision_ids: Optional[List[str]] = None,
        vagueness_ids: Optional[List[str]] = None,
        test_proposals: Optional[List[dict]] = None,
        custom_tests: Optional[List[dict]] = None,
        agent_steps: Optional[List[dict]] = None,
        attachment_paths: Optional[List[str]] = None,
        context_preview: str = "",
    ) -> QueryTurn:
        turn = QueryTurn(
            id=_new_id("turn"),
            query=query,
            response=response,
            vision_ids=list(vision_ids or []),
            vagueness_ids=list(vagueness_ids or []),
            test_proposals=list(test_proposals or []),
            custom_tests=list(custom_tests or []),
            agent_steps=list(agent_steps or []),
            attachment_paths=list(attachment_paths or []),
            context_preview=context_preview,
        )
        self.turns.append(turn)

        for vision_id in turn.vision_ids:
            asset = self.get_vision(vision_id)
            if asset is not None and not asset.query_id:
                asset.query_id = turn.id
                asset.updated_at = _utc_now()

        self._save()
        return turn

    def link_vagueness_to_turn(self, turn_id: str, vagueness_ids: List[str]):
        turn = self.get_turn(turn_id)
        if turn is None:
            return

        for vagueness_id in vagueness_ids:
            if vagueness_id not in turn.vagueness_ids:
                turn.vagueness_ids.append(vagueness_id)

        self._save()

    def create_work_item(
        self,
        *,
        title: str,
        kind: str = "response",
        status: str = "completed",
        query_text: str = "",
        content: str = "",
        tags: Optional[List[str]] = None,
        clarifying_questions: Optional[List[str]] = None,
        test_proposals: Optional[List[dict]] = None,
        custom_tests: Optional[List[dict]] = None,
        steps: Optional[List[dict]] = None,
        related_vision_ids: Optional[List[str]] = None,
        related_file_ids: Optional[List[str]] = None,
        related_tool_ids: Optional[List[str]] = None,
        related_action_ids: Optional[List[str]] = None,
        response_interaction: Optional[Dict[str, Any]] = None,
        provenance: Optional[ProvenanceMetadata] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> WorkItemRecord:
        work_item_id = _new_id("work_item")
        record_path = self._work_item_record_path(work_item_id)
        record = WorkItemRecord(
            work_item_id=work_item_id,
            kind=str(kind or "response"),
            title=str(title or work_item_id).strip() or work_item_id,
            status=str(status or "completed"),
            query_text=str(query_text or ""),
            content=str(content or ""),
            tags=list(tags or []),
            clarifying_questions=list(clarifying_questions or []),
            test_proposals=list(test_proposals or []),
            custom_tests=list(custom_tests or []),
            steps=list(steps or []),
            related_vision_ids=list(related_vision_ids or []),
            related_file_ids=list(related_file_ids or []),
            related_tool_ids=list(related_tool_ids or []),
            related_action_ids=list(related_action_ids or []),
            response_interaction=dict(response_interaction or {}),
            storage_ref=self._record_storage_ref(record_path),
            provenance=provenance
            or ProvenanceMetadata(created_by="agent.runtime", source="local"),
        )
        written = self._write_work_item_record(record)
        self._audit_runtime_crud(
            resource="work_items",
            operation="create",
            resource_id=written.work_item_id,
            before=None,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def update_work_item(
        self,
        work_item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
        **updates: Any,
    ) -> Optional[WorkItemRecord]:
        record = self.get_work_item(work_item_id)
        if record is None:
            return None
        before_payload = record.to_dict()
        for field_name, value in updates.items():
            if field_name == "provenance":
                if isinstance(value, ProvenanceMetadata):
                    record.provenance = value
                elif isinstance(value, dict):
                    record.provenance = self._parse_provenance(value)
                continue
            if field_name in {"kind", "title", "status"} and value is not None:
                token = str(value).strip()
                if token:
                    setattr(record, field_name, token)
                continue
            if field_name in {"query_text", "content"} and value is not None:
                setattr(record, field_name, str(value))
                continue
            if field_name == "tags" and value is not None:
                record.tags = _normalize_tags(value)
                continue
            if field_name in {
                "related_vision_ids",
                "related_file_ids",
                "related_tool_ids",
                "related_action_ids",
            } and value is not None:
                setattr(record, field_name, _normalize_tokens(value))
                continue
            if field_name == "response_interaction" and value is not None:
                if isinstance(value, dict):
                    record.response_interaction = deepcopy(value)
                continue
            if field_name in {"clarifying_questions"} and value is not None:
                if isinstance(value, str):
                    record.clarifying_questions = [value] if value.strip() else []
                elif isinstance(value, (list, tuple, set)):
                    record.clarifying_questions = [
                        str(item).strip()
                        for item in value
                        if str(item).strip()
                    ]
                continue
            if field_name in {"test_proposals", "custom_tests", "steps"} and value is not None:
                if isinstance(value, list):
                    setattr(record, field_name, deepcopy(value))
                continue
        record.updated_at = _utc_now()
        written = self._write_work_item_record(record)
        self._audit_runtime_crud(
            resource="work_items",
            operation="update",
            resource_id=written.work_item_id,
            before=before_payload,
            after=written.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return written

    def delete_work_item(
        self,
        work_item_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        record = self.get_work_item(work_item_id)
        if record is None:
            return False
        before_payload = record.to_dict()
        self.work_items = [
            item for item in self.work_items if item.work_item_id != work_item_id
        ]
        self._work_item_record_path(work_item_id).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="work_items",
            operation="delete",
            resource_id=work_item_id,
            before=before_payload,
            after={"work_item_id": work_item_id, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def create_action_log(
        self,
        *,
        action_type: str = "tool_execution",
        status: str = "succeeded",
        tool_name: str = "",
        input_summary: Optional[Dict[str, object]] = None,
        input_payload: Optional[Dict[str, object]] = None,
        output: Optional[Dict[str, object]] = None,
        error: str = "",
        cost: Optional[Dict[str, object]] = None,
        confirmation: Optional[Dict[str, object]] = None,
        job_id: str = "",
        checkpoint_id: str = "",
        budget_snapshot: Optional[Dict[str, object]] = None,
        risk: Optional[Dict[str, object]] = None,
        approval_request: Optional[Dict[str, object]] = None,
        related_action_id: str = "",
        provenance: Optional[ProvenanceMetadata] = None,
    ) -> ActionLogRecord:
        action_id = _new_id("action")
        record_path = self._record_path(self.action_logs_dir, action_id)
        record = ActionLogRecord(
            action_id=action_id,
            action_type=str(action_type or "tool_execution"),
            status=str(status or "succeeded"),
            tool_name=str(tool_name or "").strip(),
            input_summary=dict(input_summary or {}),
            input_payload=deepcopy(dict(input_payload or {})),
            output=dict(output or {}),
            error=str(error or ""),
            cost=dict(cost or {}),
            confirmation=dict(confirmation or {}),
            job_id=str(job_id or "").strip(),
            checkpoint_id=str(checkpoint_id or "").strip(),
            budget_snapshot=deepcopy(dict(budget_snapshot or {})),
            risk=deepcopy(dict(risk or {})),
            approval_request=deepcopy(dict(approval_request or {})),
            related_action_id=str(related_action_id or "").strip(),
            storage_ref=self._record_storage_ref(record_path),
            provenance=provenance
            or ProvenanceMetadata(created_by="tools.runtime", source="local"),
        )
        self.action_logs.append(record)
        self._write_record(record_path, record.to_dict())
        return record

    def create_job_checkpoint(
        self,
        *,
        job_id: str,
        state: Optional[Dict[str, object]] = None,
        workspace_state: Optional[Dict[str, object]] = None,
        metadata: Optional[Dict[str, object]] = None,
        checkpoint_id: Optional[str] = None,
        status: str = "paused",
    ) -> Dict[str, Any]:
        job_token = str(job_id).strip()
        if not job_token:
            raise ValueError("job_id is required.")
        token = str(checkpoint_id or _new_id("checkpoint")).strip() or _new_id("checkpoint")
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid checkpoint_id.")
        record_path = self._checkpoint_record_path(token)
        payload = {
            "checkpoint_id": token,
            "job_id": job_token,
            "status": str(status or "paused"),
            "state": deepcopy(dict(state or {})),
            "workspace_state": deepcopy(dict(workspace_state or {})),
            "metadata": deepcopy(dict(metadata or {})),
            "created_at": _utc_now(),
            "storage_ref": self._record_storage_ref(record_path),
        }
        self.job_checkpoints = [
            item
            for item in self.job_checkpoints
            if str(item.get("checkpoint_id", "")).strip() != token
        ]
        self.job_checkpoints.append(deepcopy(payload))
        self._write_record(record_path, payload)
        return deepcopy(payload)

    def restore_job_checkpoint(self, checkpoint_id: str) -> Dict[str, Any]:
        checkpoint = self.get_job_checkpoint(checkpoint_id)
        if checkpoint is None:
            raise KeyError(f"Unknown checkpoint '{checkpoint_id}'")
        return checkpoint

    def save_view(
        self,
        *,
        name: str,
        state: Optional[Dict[str, object]] = None,
        description: str = "",
        view_id: Optional[str] = None,
        view_type: str = "PERSPECTIVE",
        settings_snapshot: Optional[Dict[str, object]] = None,
        persistence_scope: Optional[Dict[str, object]] = None,
        is_placeholder: bool = False,
        provenance: Optional[ProvenanceMetadata] = None,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> SavedViewRecord:
        token = str(view_id or _new_id("view")).strip() or _new_id("view")
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid view_id.")
        existing = self.get_saved_view(token)
        before_payload = existing.to_dict() if existing is not None else None
        created_at = existing.created_at if existing is not None else _utc_now()
        record_path = self._record_path(self.saved_views_dir, token)
        record = SavedViewRecord(
            view_id=token,
            name=str(name or token).strip() or token,
            description=str(description or ""),
            view_type=str(view_type or "PERSPECTIVE").strip() or "PERSPECTIVE",
            state=deepcopy(dict(state or {})),
            settings_snapshot=deepcopy(dict(settings_snapshot or {})),
            persistence_scope=deepcopy(dict(persistence_scope or {})),
            is_placeholder=bool(is_placeholder),
            storage_ref=self._record_storage_ref(record_path),
            created_at=created_at,
            updated_at=_utc_now(),
            provenance=provenance
            or (
                existing.provenance
                if existing is not None
                else ProvenanceMetadata(created_by="views.runtime", source="local")
            ),
        )
        self.saved_views = [
            item for item in self.saved_views if item.view_id != record.view_id
        ]
        self.saved_views.append(record)
        self._write_record(record_path, record.to_dict())
        self._audit_runtime_crud(
            resource="saved_views",
            operation="update" if existing is not None else "create",
            resource_id=record.view_id,
            before=before_payload,
            after=record.to_dict(),
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return record

    def delete_saved_view(
        self,
        view_id: str,
        *,
        audit_actor: str = "user",
        audit_actor_id: Optional[str] = None,
    ) -> bool:
        token = str(view_id).strip()
        if not token:
            raise ValueError("view_id is required.")
        if not _SAFE_RECORD_ID_RE.fullmatch(token):
            raise ValueError("Invalid view_id.")
        existing = self.get_saved_view(token)
        if existing is None:
            return False
        before_payload = existing.to_dict()
        self.saved_views = [item for item in self.saved_views if item.view_id != token]
        self._record_path(self.saved_views_dir, token).unlink(missing_ok=True)
        self._audit_runtime_crud(
            resource="saved_views",
            operation="delete",
            resource_id=token,
            before=before_payload,
            after={"view_id": token, "deleted": True},
            actor=audit_actor,
            actor_id=audit_actor_id,
        )
        return True

    def create_vagueness(
        self,
        query_id: str,
        question: str,
        answer: str = "",
        linked_vision_ids: Optional[List[str]] = None,
    ) -> VaguenessItem:
        answer = str(answer or "")
        item = VaguenessItem(
            id=_new_id("vague"),
            query_id=query_id,
            question=question,
            answer=answer,
            resolved=bool(answer.strip()),
            linked_vision_ids=list(linked_vision_ids or []),
            resolved_at=_utc_now() if answer.strip() else "",
        )
        self.vagueness.append(item)
        self._save()
        return item

    def resolve_vagueness(self, vagueness_id: str, answer: str):
        item = self.get_vagueness_item(vagueness_id)
        if item is None:
            return

        answer = str(answer or "")
        item.answer = answer
        item.resolved = bool(answer.strip())
        item.resolved_at = _utc_now() if item.resolved else ""
        self._save()

