"""Core persistence and indexing mixin for ContextStore."""

from __future__ import annotations

# ruff: noqa: F405 - split mixin intentionally imports shared helper surface.

from system.kernel.scope_tokens import normalize_project_scope_token

from .context_store_models import *  # noqa: F401,F403


class ContextStoreCoreMixin:
    def _configure_paths(self, *, use_canonical_roots: bool) -> None:
        self.project_id = normalize_project_scope_token(self.project_id)
        self.project_root = (
            self.root / "projects" / self.project_id
            if self.project_id is not None
            else self.root
        )
        self.storage_root = self.project_root if self.project_id is not None else self.root

        if self.project_id is not None:
            self.files_dir = self.project_root / "files"
            self.file_records_dir = self.files_dir / "_records"
            self.media_dir = self.project_root / "visions"
            self.items_dir = self.project_root / "sessions" / "items"
            self.index_file = self.project_root / "sessions" / "context.json"
            self.work_items_dir = self.project_root / "state" / "artifacts"
            self.saved_views_dir = self.project_root / "state" / "views"
            self.action_logs_dir = self.project_root / "logs" / "actions"
            self.checkpoints_dir = self.project_root / "state" / "checkpoints"
            self.runs_dir = self.project_root / "state" / "runs"
            return

        if use_canonical_roots:
            self.files_dir = USER_FILES_ROOT
            self.file_records_dir = self.files_dir / "_records"
            self.media_dir = USER_VISIONS_ROOT
            self.items_dir = USER_SESSIONS_ROOT / "items"
            self.index_file = USER_SESSIONS_ROOT / "context.json"
            self.work_items_dir = USER_ARTIFACTS_ROOT
            self.saved_views_dir = USER_VIEWS_ROOT
            self.action_logs_dir = USER_ACTION_LOGS_ROOT
            self.checkpoints_dir = USER_STATE_ROOT / "checkpoints"
            self.runs_dir = USER_ARTIFACTS_ROOT.parent / "runs"
            return

        self.files_dir = self.root / "files"
        self.file_records_dir = self.files_dir / "_records"
        self.media_dir = self.root / "visions"
        self.items_dir = self.root / "items"
        self.index_file = self.root / "context.json"
        self.work_items_dir = self.root / "artifacts"
        self.saved_views_dir = self.root / "views"
        self.action_logs_dir = self.root / "logs" / "actions"
        self.checkpoints_dir = self.root / "checkpoints"
        self.runs_dir = self.root / "runs"

    def _ensure_paths(self):
        self.root.mkdir(parents=True, exist_ok=True)
        self.project_root.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.file_records_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.items_dir.mkdir(parents=True, exist_ok=True)
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        self.work_items_dir.mkdir(parents=True, exist_ok=True)
        self.saved_views_dir.mkdir(parents=True, exist_ok=True)
        self.action_logs_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoints_dir.mkdir(parents=True, exist_ok=True)

    def _load(self):
        if not self.index_file.exists():
            self._save()
            payload = {}
        else:
            try:
                payload = json.loads(self.index_file.read_text(encoding="utf-8"))
            except Exception:
                payload = {}

        self.turns = []
        self.files = self._load_file_records()
        self.visions = []
        self.vagueness = []
        self.items = self._load_items()
        self.work_items = self._load_work_items()
        self.action_logs = self._load_action_logs()
        self.saved_views = self._load_saved_views()
        self.job_checkpoints = self._load_job_checkpoints()

        for raw in payload.get("turns", []):
            try:
                self.turns.append(QueryTurn(**raw))
            except TypeError:
                continue

        for raw in payload.get("visions", []):
            try:
                if isinstance(raw, dict) and "favorite" not in raw:
                    tags = raw.get("tags", [])
                    raw = {
                        **raw,
                        "favorite": isinstance(tags, list) and "favorite" in tags,
                    }
                if isinstance(raw, dict):
                    provenance = raw.get("provenance")
                    if isinstance(provenance, dict):
                        raw = {
                            **raw,
                            "provenance": self._parse_provenance(provenance),
                        }
                    else:
                        raw = {
                            **raw,
                            "provenance": self._default_provenance_for_vision(raw),
                        }
                    if "updated_at" not in raw:
                        raw = {
                            **raw,
                            "updated_at": str(raw.get("created_at", "") or _utc_now()),
                        }
                    if "project_id" not in raw and self.project_id is not None:
                        raw = {
                            **raw,
                            "project_id": self.project_id,
                        }
                self.visions.append(VisionAsset(**raw))
            except TypeError:
                continue

        for raw in payload.get("vagueness", []):
            try:
                self.vagueness.append(VaguenessItem(**raw))
            except TypeError:
                continue

        self._sync_vision_records()

    def _save(self):
        payload = {
            "version": 6,
            "updated_at": _utc_now(),
            "turns": [asdict(turn) for turn in self.turns],
            "visions": [asset.to_dict() for asset in self.visions],
            "vagueness": [asdict(item) for item in self.vagueness],
        }
        self.index_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _parse_provenance(self, payload: dict) -> ProvenanceMetadata:
        return ProvenanceMetadata(
            created_by=str(
                payload.get("created_by", "context_store") or "context_store"
            ),
            parent_id=(
                str(payload.get("parent_id")).strip()
                if payload.get("parent_id") not in (None, "")
                else None
            ),
            source=str(payload.get("source", "local") or "local"),
            version=str(payload.get("version", "1.0.0") or "1.0.0"),
        )

    def _created_by_for_source(
        self,
        source: str,
        *,
        default: str = "context_store",
        tool_name: str = "",
    ) -> str:
        source_token = str(source or "local").strip().lower() or "local"
        if source_token == "upload":
            return "user.upload"
        if source_token in {"fetch", "reference"} or source_token.startswith("http"):
            return "web.fetch"
        if source_token in {"generate", "generated"}:
            return "tools.vision"
        if source_token in {"write_file", "export", "export_model"} or tool_name:
            return "tools.runtime"
        return default

    def _default_provenance_for_vision(self, payload: dict) -> ProvenanceMetadata:
        parent_id = payload.get("parent_vision_id")
        return ProvenanceMetadata(
            created_by=self._created_by_for_source(
                str(payload.get("source", "local") or "local")
            ),
            parent_id=str(parent_id).strip() if parent_id else None,
            source=str(payload.get("source", "local") or "local"),
            version="1.0.0",
        )

    def _default_provenance_for_file(self, payload: dict) -> ProvenanceMetadata:
        return ProvenanceMetadata(
            created_by=self._created_by_for_source(
                str(payload.get("source", "local") or "local"),
                default="system.storage",
                tool_name=str(payload.get("source_tool_name", "") or ""),
            ),
            source=str(payload.get("source", "local") or "local"),
            version="1.0.0",
        )

    def _parse_optional_text(self, value: object) -> Optional[str]:
        return _normalize_optional_token(value)

    def _effective_project_id(self, project_id: Optional[str] = None) -> Optional[str]:
        token = _normalize_optional_token(project_id)
        if token is not None:
            return token
        return self.project_id

    def _matches_project_id(
        self,
        record_project_id: Optional[str],
        project_id: Optional[str] = None,
    ) -> bool:
        expected = self._effective_project_id(project_id)
        if expected is None:
            return True
        actual = _normalize_optional_token(record_project_id)
        if actual is None:
            return self.project_id == expected
        return actual == expected

    def _record_storage_ref(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    def _record_path(self, directory: Path, record_id: str) -> Path:
        return directory / f"{record_id}.json"

    def _file_record_path(self, file_id: str) -> Path:
        return self.file_records_dir / f"{file_id}.record.json"

    def _vision_record_path(self, vision_id: str) -> Path:
        return self.media_dir / f"{vision_id}.record.json"

    def _item_record_path(self, item_id: str) -> Path:
        return self.items_dir / f"{item_id}.json"

    def _work_item_record_path(self, work_item_id: str) -> Path:
        return self._record_path(self.work_items_dir, work_item_id)

    def _checkpoint_record_path(self, checkpoint_id: str) -> Path:
        return self._record_path(self.checkpoints_dir, checkpoint_id)

    def _resolve_store_path(self, raw_path: Path) -> Path:
        path = Path(raw_path).expanduser()
        if path.is_absolute():
            return path.resolve()
        return (self.storage_root / path).resolve()

    def _write_record(self, path: Path, payload: Dict[str, object]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _load_json_records(self, directory: Path) -> List[dict]:
        rows: List[dict] = []
        if not directory.exists():
            return rows
        for file_path in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(file_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
        return rows

    def _load_file_records(self) -> List[FileRecord]:
        rows: List[FileRecord] = []
        for raw in self._load_json_records(self.file_records_dir):
            try:
                provenance = raw.get("provenance")
                file_id = str(raw.get("file_id", "")).strip()
                location = str(raw.get("location", "") or "").strip()
                if not file_id or not location:
                    continue
                rows.append(
                    FileRecord(
                        file_id=file_id,
                        title=str(raw.get("title", "") or "").strip() or file_id,
                        location=location,
                        source=str(raw.get("source", "local") or "local"),
                        role=str(raw.get("role", "file") or "file"),
                        description=str(raw.get("description", "") or ""),
                        notes=str(raw.get("notes", "") or ""),
                        preview=str(raw.get("preview", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        favorite=bool(raw.get("favorite", False)),
                        archived=bool(raw.get("archived", False)),
                        media_type=str(raw.get("media_type", "") or ""),
                        size_bytes=int(raw.get("size_bytes", 0) or 0),
                        query_id=self._parse_optional_text(raw.get("query_id")),
                        related_vision_ids=list(raw.get("related_vision_ids", []) or []),
                        source_tool_name=str(raw.get("source_tool_name", "") or ""),
                        project_id=self._parse_optional_text(raw.get("project_id"))
                        or self.project_id,
                        storage_mode=str(raw.get("storage_mode", "managed") or "managed"),
                        storage_ref=(
                            str(raw.get("storage_ref", "") or "")
                            or self._record_storage_ref(self._file_record_path(file_id))
                        ),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=(
                            str(raw.get("updated_at", "") or "")
                            or str(raw.get("created_at", "") or _utc_now())
                        ),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else self._default_provenance_for_file(raw)
                        ),
                    )
                )
            except (TypeError, ValueError):
                continue
        return rows

    def _load_work_items(self) -> List[WorkItemRecord]:
        rows: List[WorkItemRecord] = []
        for raw in self._load_json_records(self.work_items_dir):
            try:
                provenance = raw.get("provenance")
                rows.append(
                    WorkItemRecord(
                        work_item_id=str(raw.get("work_item_id", "")).strip(),
                        kind=str(raw.get("kind", "response") or "response"),
                        title=str(raw.get("title", "") or "").strip(),
                        status=str(raw.get("status", "completed") or "completed"),
                        query_text=str(raw.get("query_text", "") or ""),
                        content=str(raw.get("content", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        clarifying_questions=list(
                            raw.get("clarifying_questions", []) or []
                        ),
                        test_proposals=list(raw.get("test_proposals", []) or []),
                        custom_tests=list(raw.get("custom_tests", []) or []),
                        steps=list(raw.get("steps", []) or []),
                        related_vision_ids=list(
                            raw.get("related_vision_ids", []) or []
                        ),
                        related_file_ids=list(raw.get("related_file_ids", []) or []),
                        related_tool_ids=list(raw.get("related_tool_ids", []) or []),
                        related_action_ids=list(
                            raw.get("related_action_ids", []) or []
                        ),
                        response_interaction=(
                            dict(raw.get("response_interaction") or {})
                            if isinstance(raw.get("response_interaction"), dict)
                            else {}
                        ),
                        storage_ref=str(raw.get("storage_ref", "") or ""),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=str(raw.get("updated_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="agent.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_items(self) -> List[ItemRecord]:
        rows: List[ItemRecord] = []
        for raw in self._load_json_records(self.items_dir):
            try:
                provenance = raw.get("provenance")
                item_id = str(raw.get("item_id", "") or "").strip()
                kind = str(raw.get("kind", "response") or "response").strip()
                if not item_id or not kind:
                    continue
                rows.append(
                    ItemRecord(
                        item_id=item_id,
                        kind=kind,
                        content=str(raw.get("content", "") or ""),
                        title=str(raw.get("title", "") or ""),
                        media_type=str(raw.get("media_type", "") or ""),
                        data_ref=str(raw.get("data_ref", "") or ""),
                        tags=list(raw.get("tags", []) or []),
                        related_vision_ids=list(
                            raw.get("related_vision_ids", []) or []
                        ),
                        related_tool_ids=list(raw.get("related_tool_ids", []) or []),
                        session_id=str(raw.get("session_id", "") or ""),
                        promoted_to_vision_id=self._parse_optional_text(
                            raw.get("promoted_to_vision_id")
                        ),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="agent.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_action_logs(self) -> List[ActionLogRecord]:
        rows: List[ActionLogRecord] = []
        for raw in self._load_json_records(self.action_logs_dir):
            try:
                provenance = raw.get("provenance")
                rows.append(
                    ActionLogRecord(
                        action_id=str(raw.get("action_id", "")).strip(),
                        action_type=str(raw.get("action_type", "tool_execution") or "tool_execution"),
                        status=str(raw.get("status", "succeeded") or "succeeded"),
                        tool_name=str(raw.get("tool_name", "") or "").strip(),
                        input_summary=dict(raw.get("input_summary", {}) or {}),
                        input_payload=deepcopy(dict(raw.get("input_payload", {}) or {})),
                        output=dict(raw.get("output", {}) or {}),
                        error=str(raw.get("error", "") or ""),
                        cost=dict(raw.get("cost", {}) or {}),
                        confirmation=dict(raw.get("confirmation", {}) or {}),
                        job_id=str(raw.get("job_id", "") or "").strip(),
                        checkpoint_id=str(raw.get("checkpoint_id", "") or "").strip(),
                        budget_snapshot=deepcopy(
                            dict(raw.get("budget_snapshot", {}) or {})
                        ),
                        risk=deepcopy(dict(raw.get("risk", {}) or {})),
                        approval_request=deepcopy(
                            dict(raw.get("approval_request", {}) or {})
                        ),
                        related_action_id=str(
                            raw.get("related_action_id", "") or ""
                        ).strip(),
                        storage_ref=str(raw.get("storage_ref", "") or ""),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        completed_at=str(raw.get("completed_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="tools.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _load_job_checkpoints(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for raw in self._load_json_records(self.checkpoints_dir):
            if not isinstance(raw, dict):
                continue
            checkpoint_id = str(raw.get("checkpoint_id", "") or "").strip()
            job_id = str(raw.get("job_id", "") or "").strip()
            if not checkpoint_id or not job_id:
                continue
            rows.append(
                {
                    "checkpoint_id": checkpoint_id,
                    "job_id": job_id,
                    "status": str(raw.get("status", "paused") or "paused"),
                    "state": deepcopy(dict(raw.get("state", {}) or {})),
                    "view_state": deepcopy(dict(raw.get("view_state", {}) or {})),
                    "metadata": deepcopy(dict(raw.get("metadata", {}) or {})),
                    "created_at": str(raw.get("created_at", "") or _utc_now()),
                    "storage_ref": str(raw.get("storage_ref", "") or ""),
                }
            )
        rows.sort(key=lambda item: str(item.get("created_at", "")))
        return rows

    def _load_saved_views(self) -> List[SavedViewRecord]:
        rows: List[SavedViewRecord] = []
        for raw in self._load_json_records(self.saved_views_dir):
            try:
                provenance = raw.get("provenance")
                state_payload = raw.get("state", {})
                if not isinstance(state_payload, dict):
                    state_payload = {}
                rows.append(
                    SavedViewRecord(
                        view_id=str(raw.get("view_id", "")).strip(),
                        name=str(raw.get("name", "") or "").strip(),
                        description=str(raw.get("description", "") or ""),
                        view_type=str(
                            raw.get("view_type", state_payload.get("view_type", "PERSPECTIVE"))
                            or "PERSPECTIVE"
                        ),
                        state=deepcopy(dict(state_payload or {})),
                        settings_snapshot=deepcopy(
                            dict(raw.get("settings_snapshot", {}) or {})
                        ),
                        persistence_scope=deepcopy(
                            dict(raw.get("persistence_scope", {}) or {})
                        ),
                        is_placeholder=bool(raw.get("is_placeholder", False)),
                        storage_ref=str(raw.get("storage_ref", "") or ""),
                        created_at=str(raw.get("created_at", "") or _utc_now()),
                        updated_at=str(raw.get("updated_at", "") or _utc_now()),
                        provenance=(
                            self._parse_provenance(provenance)
                            if isinstance(provenance, dict)
                            else ProvenanceMetadata(created_by="views.runtime")
                        ),
                    )
                )
            except TypeError:
                continue
        return rows

    def _build_vision_record(self, asset: VisionAsset) -> VisionRecord:
        record_path = self._vision_record_path(asset.id)
        return VisionRecord(
            vision_id=asset.id,
            kind=asset.kind,
            title=asset.title,
            source=asset.source,
            location=asset.location,
            preview=asset.preview,
            description=asset.description,
            notes=asset.notes,
            role=asset.role,
            thumbnail_ref=asset.thumbnail_ref,
            tags=list(asset.tags),
            favorite=bool(getattr(asset, "favorite", False)),
            archived=bool(getattr(asset, "archived", False)),
            query_id=asset.query_id,
            parent_vision_id=asset.parent_vision_id,
            source_file_id=asset.source_file_id,
            source_tool_name=asset.source_tool_name,
            project_id=asset.project_id,
            storage_ref=self._record_storage_ref(record_path),
            created_at=asset.created_at,
            updated_at=asset.updated_at,
            provenance=asset.provenance,
        )

    def _write_file_record(self, record: FileRecord) -> FileRecord:
        record.storage_ref = self._record_storage_ref(self._file_record_path(record.file_id))
        self.files = [item for item in self.files if item.file_id != record.file_id]
        self.files.append(record)
        self._write_record(self._file_record_path(record.file_id), record.to_dict())
        return record

    def _write_vision_record(self, asset: VisionAsset) -> VisionRecord:
        record = self._build_vision_record(asset)
        self._write_record(self._vision_record_path(asset.id), record.to_dict())
        return record

    def _write_item_record(self, record: ItemRecord) -> ItemRecord:
        self.items = [item for item in self.items if item.item_id != record.item_id]
        self.items.append(record)
        self._write_record(self._item_record_path(record.item_id), record.to_dict())
        return record

    def _write_work_item_record(self, record: WorkItemRecord) -> WorkItemRecord:
        self.work_items = [
            item for item in self.work_items if item.work_item_id != record.work_item_id
        ]
        self.work_items.append(record)
        self._write_record(
            self._work_item_record_path(record.work_item_id),
            record.to_dict(),
        )
        return record

    def _audit_runtime_crud(
        self,
        *,
        resource: str,
        operation: str,
        resource_id: str,
        before: Any = None,
        after: Any = None,
        actor: str = "user",
        actor_id: Optional[str] = None,
    ) -> None:
        actor_token = _normalize_audit_actor(actor)
        audit_actor_id = _normalize_optional_token(actor_id)
        self.create_action_log(
            action_type="runtime_crud",
            status="succeeded",
            tool_name=f"{resource}.{operation}",
            input_summary={
                "resource": resource,
                "operation": operation,
                "resource_id": str(resource_id or "").strip(),
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "project_id": self.project_id,
            },
            input_payload={
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            output={
                "resource": resource,
                "operation": operation,
                "resource_id": str(resource_id or "").strip(),
                "actor": actor_token,
                "actor_id": audit_actor_id,
                "before": summarize_for_audit(before or {}),
                "after": summarize_for_audit(after or {}),
            },
            provenance=ProvenanceMetadata(
                created_by="system.storage",
                parent_id=audit_actor_id,
                source=actor_token,
            ),
        )

    def _sync_vision_records(self) -> None:
        for asset in self.visions:
            self._write_vision_record(asset)

    def _infer_file_role(self, file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix in {".stl", ".obj", ".step", ".stp"}:
            return "export"
        if suffix in {".py", ".js", ".ts", ".tsx", ".html", ".css"}:
            return "code"
        if suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}:
            return "config"
        if suffix in {".md", ".txt", ".csv"}:
            return "document"
        if suffix == ".pdf":
            return "report"
        if suffix in self.IMAGE_SUFFIXES:
            return "image"
        return "file"

    def _storage_mode_for_path(self, file_path: Path) -> str:
        return "managed" if _is_relative_to(file_path, self.files_dir) else "external"

    def _allocate_managed_file_path(
        self,
        source_path: Path,
        *,
        preferred_name: str = "",
    ) -> Path:
        file_name = Path(preferred_name or source_path.name or f"{_new_id('file')}.bin").name
        candidate = self.files_dir / file_name
        if not candidate.exists():
            return candidate
        return self.files_dir / f"{candidate.stem}_{uuid.uuid4().hex[:8]}{candidate.suffix}"

    def _link_file_to_vision(self, file_id: str, vision_id: str) -> None:
        record = self.get_file_record(file_id)
        if record is None:
            return
        if vision_id in record.related_vision_ids:
            return
        record.related_vision_ids = sorted({*record.related_vision_ids, vision_id})
        record.updated_at = _utc_now()
        self._write_file_record(record)

    def _unlink_file_from_vision(self, file_id: str, vision_id: str) -> None:
        record = self.get_file_record(file_id)
        if record is None or vision_id not in record.related_vision_ids:
            return
        record.related_vision_ids = [
            related for related in record.related_vision_ids if related != vision_id
        ]
        record.updated_at = _utc_now()
        self._write_file_record(record)

    def reset(self):
        """Clear all stored context and remove saved media files."""
        for file_path in self.files_dir.rglob("*"):
            if file_path.is_file():
                file_path.unlink(missing_ok=True)
        for file_path in self.media_dir.glob("*"):
            if file_path.is_file():
                file_path.unlink(missing_ok=True)

        for directory in (
            self.work_items_dir,
            self.items_dir,
            self.saved_views_dir,
            self.action_logs_dir,
            self.checkpoints_dir,
        ):
            for file_path in directory.rglob("*"):
                if file_path.is_file():
                    file_path.unlink(missing_ok=True)

        self.turns.clear()
        self.files.clear()
        self.visions.clear()
        self.vagueness.clear()
        self.items.clear()
        self.work_items.clear()
        self.action_logs.clear()
        self.saved_views.clear()
        self.job_checkpoints.clear()
        self._save()

    def get_turns(self, limit: Optional[int] = None) -> List[QueryTurn]:
        turns = list(self.turns)
        if limit is not None and limit >= 0:
            turns = turns[-limit:]
        return turns

    def get_turn(self, turn_id: str) -> Optional[QueryTurn]:
        return next((turn for turn in self.turns if turn.id == turn_id), None)

    def get_files(self) -> List[FileRecord]:
        return list(self.files)

    def get_file_record(self, file_id: str) -> Optional[FileRecord]:
        return next((record for record in self.files if record.file_id == file_id), None)

    def get_file_record_by_location(self, location: str) -> Optional[FileRecord]:
        token = str(location or "").strip()
        if not token:
            return None
        return next((record for record in self.files if record.location == token), None)

    def list_file_records(
        self,
        *,
        limit: Optional[int] = None,
        role: Optional[str] = None,
        favorite: Optional[bool] = None,
    ) -> List[FileRecord]:
        items = list(self.files)
        if role is not None and str(role).strip():
            expected = str(role).strip().lower()
            items = [item for item in items if str(item.role).strip().lower() == expected]
        if favorite is not None:
            items = [item for item in items if bool(item.favorite) == bool(favorite)]
        items.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            items = items[:limit]
        return items

    def get_visions(self, project_id: Optional[str] = None) -> List[VisionAsset]:
        return [
            asset
            for asset in self.visions
            if self._matches_project_id(asset.project_id, project_id)
        ]

    def get_vision(
        self,
        vision_id: str,
        *,
        project_id: Optional[str] = None,
    ) -> Optional[VisionAsset]:
        return next(
            (
                asset
                for asset in self.visions
                if asset.id == vision_id
                and self._matches_project_id(asset.project_id, project_id)
            ),
            None,
        )

    def list_vision_records(
        self,
        *,
        limit: Optional[int] = None,
        kind: Optional[str] = None,
        favorite: Optional[bool] = None,
        project_id: Optional[str] = None,
    ) -> List[VisionRecord]:
        items = [
            asset
            for asset in self.visions
            if self._matches_project_id(asset.project_id, project_id)
        ]
        if kind is not None and str(kind).strip():
            expected = str(kind).strip().lower()
            items = [
                asset for asset in items if str(asset.kind).strip().lower() == expected
            ]
        if favorite is not None:
            items = [asset for asset in items if bool(getattr(asset, "favorite", False)) == bool(favorite)]
        records = [self._build_vision_record(asset) for asset in items]
        records.sort(key=lambda item: item.updated_at, reverse=True)
        if limit is not None and limit >= 0:
            records = records[:limit]
        return records

    def get_vision_record(
        self,
        vision_id: str,
        *,
        project_id: Optional[str] = None,
    ) -> Optional[VisionRecord]:
        asset = self.get_vision(vision_id, project_id=project_id)
        if asset is None:
            return None
        return self._build_vision_record(asset)

