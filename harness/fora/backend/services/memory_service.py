"""Forge memory service and file-backed Phase 1 store."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from threading import RLock
from typing import Any, Callable, Dict, Iterable, List
import uuid

from harness.fora.backend.services.memory_compaction import (
    DEFAULT_AUTO_COMPACT_MESSAGE_THRESHOLD,
    DEFAULT_RECENT_TURNS_TO_KEEP,
    ForgeMemoryCompactionCompiler,
)
from harness.fora.backend.services.memory_context_builder import MemoryContextBuilder
from harness.fora.backend.services.memory_extraction import (
    ConservativeMemoryExtractionEngine,
    classify_memory_privacy,
    has_sensitive_memory_text,
    redact_sensitive_memory_text,
)
from harness.fora.backend.services.persistence_service import PersistenceService
from system.kernel.logging import get_logger, log_event
from system.kernel.paths import USER_STATE_ROOT, ensure_canonical_roots
from system.kernel.utils import safe_json_load_file


logger = get_logger(__name__)

SAVED_CONTEXT_NOTE_SCHEMA = "forge.memory.v1.saved_context_note"
DURABLE_MEMORY_SCHEMA = "forge.memory.v1.durable_memory"
SUMMARY_SCHEMA = "forge.memory.v1.summary"
ASSEMBLY_TRACE_SCHEMA = "forge.memory.v1.assembly_trace"
TOMBSTONE_SCHEMA = "forge.memory.v1.tombstone"
CANDIDATE_SCHEMA = "forge.memory.v1.candidate"
COMPACTION_JOB_SCHEMA = "forge.memory.v1.compaction_job"

READ_SCOPE_ALIASES = {
    "conversation": "current_session",
    "session": "current_session",
    "current_session": "current_session",
    "project": "current_project",
    "current_project": "current_project",
    "workspace": "all_projects",
    "all_projects": "all_projects",
}
WRITE_SCOPES = {"project", "all_projects"}
SUMMARY_SCOPES = {"session", "project"}
DURABLE_KINDS = {
    "project_fact",
    "user_preference",
    "project_rule",
    "workflow_rule",
    "tooling_fact",
    "correction",
    "decision",
    "constraint",
}
SUMMARY_KINDS = {"compaction", "rolling_project_state", "work_item"}
ACTIVE_STATUSES = {"active", "archived", "deleted", "needs_review"}
CANDIDATE_STATUSES = {"needs_review", "accepted", "rejected", "deleted"}
COMPACTION_JOB_STATUSES = {"pending", "running", "succeeded", "noop", "failed"}
AUTO_SAVE_CONFIDENCE_THRESHOLD = 0.85
REVIEW_CONFIDENCE_THRESHOLD = 0.55
DELETE_REASONS = {
    "user_forget",
    "incorrect",
    "expired",
    "privacy",
    "scope_change",
    "migration",
}
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE),
    re.compile(r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?cookie|password)\b", re.IGNORECASE),
    re.compile(r"\b(?:sk|pk|ghp|gho|github_pat)_[A-Za-z0-9_\-]{16,}\b"),
)
TOMBSTONE_SOURCE_KEYS = (
    "memory_id",
    "note_id",
    "summary_id",
    "message_id",
    "assistant_message_id",
    "turn_id",
    "tool_call_id",
    "artifact_id",
    "content_hash",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_time(value: Any) -> datetime | None:
    token = str(value or "").strip()
    if not token:
        return None
    try:
        parsed = datetime.fromisoformat(token.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _json_object(value: Any) -> Dict[str, Any]:
    return deepcopy(value) if isinstance(value, dict) else {}


def _object_list(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [deepcopy(item) for item in value if isinstance(item, dict)]


def _string_list(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _clamped_float(value: Any, default: float) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        numeric = default
    return max(0.0, min(1.0, numeric))


def _required(value: Any, field_name: str) -> str:
    token = str(value or "").strip()
    if not token:
        raise ValueError(f"{field_name} is required.")
    return token


def normalize_memory_read_scope(value: Any) -> str:
    token = str(value or "").strip().lower()
    return READ_SCOPE_ALIASES.get(token, "current_session")


def _normalize_write_scope(value: Any) -> str:
    token = str(value or "project").strip().lower()
    if token not in WRITE_SCOPES:
        raise ValueError("scope must be one of: project, all_projects.")
    return token


def _normalize_summary_scope(value: Any) -> str:
    token = str(value or "session").strip().lower()
    if token not in SUMMARY_SCOPES:
        raise ValueError("summary scope must be one of: session, project.")
    return token


def _normalize_status(value: Any, allowed: set[str], default: str = "active") -> str:
    token = str(value or default).strip().lower()
    if token not in allowed:
        raise ValueError(f"status must be one of: {', '.join(sorted(allowed))}.")
    return token


def _normalize_delete_reason(value: Any) -> str:
    token = str(value or "user_forget").strip().lower()
    if token not in DELETE_REASONS:
        raise ValueError(f"reason must be one of: {', '.join(sorted(DELETE_REASONS))}.")
    return token


def _safe_segment(value: str) -> str:
    raw = _required(value, "path segment")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._-")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    if not cleaned:
        return digest
    return f"{cleaned[:48]}-{digest}" if cleaned != raw else cleaned[:64]


def _content_hash(content: Any) -> str:
    token = str(content or "")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _default_privacy(content: Any) -> Dict[str, Any]:
    text = str(content or "")
    contains_secret = any(pattern.search(text) for pattern in SECRET_PATTERNS)
    return {
        "sensitivity": "secret" if contains_secret else "normal",
        "contains_secret": contains_secret,
        "contains_personal_data": False,
        "redaction_required": contains_secret,
        "injection_eligibility": "never" if contains_secret else "eligible",
        "classifier_version": "forge.memory.privacy.v1",
        "reasons": ["secret_pattern"] if contains_secret else [],
    }


def _normalize_privacy(value: Any, *, content: Any = "") -> Dict[str, Any]:
    default = _default_privacy(content)
    payload = _json_object(value)
    if not payload:
        return default
    sensitivity = str(payload.get("sensitivity") or default["sensitivity"]).strip()
    if sensitivity not in {"normal", "personal", "confidential", "secret"}:
        sensitivity = default["sensitivity"]
    eligibility = str(
        payload.get("injection_eligibility") or default["injection_eligibility"]
    ).strip()
    if eligibility not in {"eligible", "disabled", "requires_direct_relevance", "never"}:
        eligibility = default["injection_eligibility"]
    if sensitivity == "secret":
        eligibility = "never"
    contains_secret = bool(payload.get("contains_secret", default["contains_secret"]))
    redaction_required = bool(
        payload.get("redaction_required", default["redaction_required"])
    )
    if sensitivity == "secret":
        contains_secret = True
        redaction_required = True
    return {
        "sensitivity": sensitivity,
        "contains_secret": contains_secret,
        "contains_personal_data": bool(payload.get("contains_personal_data", False)),
        "redaction_required": redaction_required,
        "injection_eligibility": eligibility,
        "classifier_version": str(
            payload.get("classifier_version") or "forge.memory.privacy.v1"
        ),
        "reasons": _string_list(payload.get("reasons")) or list(default["reasons"]),
    }


def _candidate_review_policy(
    *,
    content: str,
    confidence: float,
    privacy: Dict[str, Any],
    requested_status: str,
    requested_auto_save: bool,
    requested_review: bool,
) -> Dict[str, Any]:
    metadata: Dict[str, Any] = {}
    status = requested_status
    should_auto_save = requested_auto_save
    needs_user_review = requested_review
    if (
        bool(privacy.get("contains_secret"))
        or str(privacy.get("sensitivity") or "") == "secret"
        or has_sensitive_memory_text(content)
    ):
        return {
            "status": "rejected",
            "should_auto_save": False,
            "needs_user_review": False,
            "metadata": {"rejection_reason": "sensitive"},
        }
    if confidence < REVIEW_CONFIDENCE_THRESHOLD:
        return {
            "status": "rejected",
            "should_auto_save": False,
            "needs_user_review": False,
            "metadata": {"rejection_reason": "low_confidence"},
        }
    if requested_status == "rejected":
        should_auto_save = False
        needs_user_review = False
    elif confidence >= AUTO_SAVE_CONFIDENCE_THRESHOLD and requested_auto_save:
        should_auto_save = True
        needs_user_review = False
        status = "needs_review"
    else:
        should_auto_save = False
        needs_user_review = True
        status = "needs_review"
    return {
        "status": status,
        "should_auto_save": should_auto_save,
        "needs_user_review": needs_user_review,
        "metadata": metadata,
    }


def _normalize_source_ref(
    value: Any,
    *,
    default_kind: str,
    user_id: str,
    project_id: str | None = None,
    session_id: str | None = None,
    message_id: str | None = None,
) -> Dict[str, Any]:
    payload = _json_object(value)
    kind = str(payload.get("kind") or default_kind).strip() or default_kind
    source = {
        "kind": kind,
        "user_id": _required(payload.get("user_id") or user_id, "user_id"),
    }
    for key, fallback in (
        ("project_id", project_id),
        ("session_id", session_id),
        ("message_id", message_id),
        ("assistant_message_id", payload.get("assistant_message_id")),
        ("turn_id", payload.get("turn_id")),
        ("note_id", payload.get("note_id")),
        ("memory_id", payload.get("memory_id")),
        ("summary_id", payload.get("summary_id")),
        ("tool_call_id", payload.get("tool_call_id")),
        ("artifact_id", payload.get("artifact_id")),
        ("content_hash", payload.get("content_hash")),
    ):
        token = str(payload.get(key) or fallback or "").strip()
        if token:
            source[key] = token
    created_at = str(payload.get("created_at") or "").strip()
    if created_at:
        source["created_at"] = created_at
    return source


def _normalize_source_refs(
    value: Any,
    *,
    fallback: Dict[str, Any],
) -> List[Dict[str, Any]]:
    refs = _object_list(value)
    if not refs:
        return [deepcopy(fallback)]
    normalized: List[Dict[str, Any]] = []
    for ref in refs:
        normalized.append(
            _normalize_source_ref(
                ref,
                default_kind=str(fallback.get("kind") or "manual_manager_edit"),
                user_id=str(fallback.get("user_id") or ""),
                project_id=str(fallback.get("project_id") or "") or None,
                session_id=str(fallback.get("session_id") or "") or None,
            )
        )
    return normalized


def _source_identity_keys(ref: Any) -> set[str]:
    payload = _json_object(ref)
    keys: set[str] = set()
    for key in TOMBSTONE_SOURCE_KEYS:
        token = str(payload.get(key) or "").strip()
        if token:
            keys.add(f"{key}:{token}")
    return keys


def _source_refs_identity_keys(refs: Iterable[Any]) -> set[str]:
    keys: set[str] = set()
    for ref in refs:
        keys.update(_source_identity_keys(ref))
    return keys


def _summary_content(value: Any) -> Dict[str, Any]:
    payload = _json_object(value)
    return {
        "user_goal": str(payload.get("user_goal") or "").strip() or None,
        "current_state": str(payload.get("current_state") or "").strip() or None,
        "decisions": _string_list(payload.get("decisions")),
        "open_tasks": _string_list(payload.get("open_tasks")),
        "constraints": _string_list(payload.get("constraints")),
        "files_or_artifacts": _string_list(payload.get("files_or_artifacts")),
        "tool_results": _string_list(payload.get("tool_results")),
        "verification_status": _string_list(payload.get("verification_status")),
        "saved_context_notes": _string_list(payload.get("saved_context_notes")),
        "mistakes_or_corrections": _string_list(
            payload.get("mistakes_or_corrections")
        ),
        "unresolved_questions": _string_list(payload.get("unresolved_questions")),
        "memory_candidates": _object_list(payload.get("memory_candidates")),
    }


class MemoryStore:
    """File-backed source-of-truth store for Phase 1 memory records."""

    def __init__(self, root: Path | str | None = None) -> None:
        if root is None:
            override = str(os.getenv("JULIA_MEMORY_STATE_ROOT", "")).strip()
            if override:
                root = Path(override).expanduser().resolve()
            else:
                ensure_canonical_roots()
                root = USER_STATE_ROOT / "forge_memory" / "v1"
        self.root = Path(root).expanduser().resolve()
        self._lock = RLock()

    def locked(self) -> RLock:
        """The store lock (re-entrant), for callers that need read-then-write atomicity."""
        return self._lock

    def _user_root(self, user_id: str) -> Path:
        return self.root / "users" / _safe_segment(user_id)

    def _project_root(self, user_id: str, project_id: str) -> Path:
        return self._user_root(user_id) / "projects" / _safe_segment(project_id)

    def _session_root(self, user_id: str, project_id: str, session_id: str) -> Path:
        return (
            self._project_root(user_id, project_id)
            / "sessions"
            / _safe_segment(session_id)
        )

    def _all_projects_root(self, user_id: str) -> Path:
        return self._user_root(user_id) / "all_projects"

    def _load_map(self, path: Path) -> Dict[str, Dict[str, Any]]:
        payload = safe_json_load_file(path, {}, expected_type=dict)
        return {
            str(key): deepcopy(value)
            for key, value in payload.items()
            if isinstance(key, str) and isinstance(value, dict)
        }

    def _write_map(self, path: Path, payload: Dict[str, Dict[str, Any]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temp_path.replace(path)

    def _load_map_for_write(self, path: Path) -> Dict[str, Dict[str, Any]]:
        """Like `_load_map`, but a write never erases a file it could not read.

        `_load_map` reads a corrupt file as `{}`; writing that back kept only
        the new record and silently dropped every other memory in the file.
        The unreadable file is moved aside (`*.corrupt-<id>`) so it can be
        recovered, then the write starts a fresh map.
        """
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        except OSError as exc:
            raise RuntimeError(f"Memory store file is unreadable: {path}: {exc}") from exc
        try:
            payload = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            payload = None
        if not isinstance(payload, dict):
            quarantine = path.with_name(f"{path.name}.corrupt-{uuid.uuid4().hex[:8]}")
            path.replace(quarantine)
            log_event(
                logger,
                "memory_store_corrupt_file_quarantined",
                path=str(path),
                quarantine=str(quarantine),
            )
            return {}
        return {
            str(key): deepcopy(value)
            for key, value in payload.items()
            if isinstance(key, str) and isinstance(value, dict)
        }

    def _upsert(self, path: Path, record: Dict[str, Any]) -> Dict[str, Any]:
        token = _required(record.get("id"), "id")
        with self._lock:
            payload = self._load_map_for_write(path)
            payload[token] = deepcopy(record)
            self._write_map(path, payload)
        return deepcopy(record)

    def _read_from_files(self, files: Iterable[Path], record_id: str) -> Dict[str, Any] | None:
        token = _required(record_id, "record_id")
        with self._lock:
            for path in files:
                row = self._load_map(path).get(token)
                if isinstance(row, dict):
                    return deepcopy(row)
        return None

    def _list_from_files(self, files: Iterable[Path]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        with self._lock:
            for path in files:
                rows.extend(deepcopy(row) for row in self._load_map(path).values())
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows

    def write_saved_context_note(self, note: Dict[str, Any]) -> Dict[str, Any]:
        user_id = _required(note.get("user_id"), "user_id")
        project_id = _required(note.get("project_id"), "project_id")
        if str(note.get("scope") or "session") == "project":
            path = self._project_root(user_id, project_id) / "saved_context_notes.json"
        else:
            path = self._session_root(
                user_id,
                project_id,
                _required(note.get("session_id"), "session_id"),
            ) / "saved_context_notes.json"
        return self._upsert(path, note)

    def read_saved_context_note(
        self, user_id: str, note_id: str
    ) -> Dict[str, Any] | None:
        files = list(self._user_root(user_id).glob("projects/*/saved_context_notes.json"))
        files.extend(
            self._user_root(user_id).glob(
                "projects/*/sessions/*/saved_context_notes.json"
            )
        )
        return self._read_from_files(files, note_id)

    def list_saved_context_notes(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        if project_id and session_id:
            files = [
                self._project_root(user_id, project_id) / "saved_context_notes.json",
                self._session_root(user_id, project_id, session_id)
                / "saved_context_notes.json",
            ]
        elif project_id:
            files = [
                self._project_root(user_id, project_id) / "saved_context_notes.json"
            ]
            files.extend(
                self._project_root(user_id, project_id).glob(
                    "sessions/*/saved_context_notes.json"
                )
            )
        else:
            files = list(
                self._user_root(user_id).glob("projects/*/saved_context_notes.json")
            )
            files.extend(
                self._user_root(user_id).glob(
                    "projects/*/sessions/*/saved_context_notes.json"
                )
            )
        return self._list_from_files(files)

    def _durable_path(self, memory: Dict[str, Any]) -> Path:
        user_id = _required(memory.get("user_id"), "user_id")
        if str(memory.get("scope") or "project") == "all_projects":
            return self._all_projects_root(user_id) / "durable_memories.json"
        return self._project_root(
            user_id,
            _required(memory.get("project_id"), "project_id"),
        ) / "durable_memories.json"

    def write_durable_memory(self, memory: Dict[str, Any]) -> Dict[str, Any]:
        return self._upsert(self._durable_path(memory), memory)

    def read_durable_memory(
        self, user_id: str, memory_id: str
    ) -> Dict[str, Any] | None:
        files = list(self._user_root(user_id).glob("projects/*/durable_memories.json"))
        files.append(self._all_projects_root(user_id) / "durable_memories.json")
        return self._read_from_files(files, memory_id)

    def _update_locked(
        self,
        read: Callable[[], Dict[str, Any] | None],
        write: Callable[[Dict[str, Any]], Dict[str, Any]],
        mutate: Callable[[Dict[str, Any]], bool],
    ) -> Dict[str, Any] | None:
        """Read a record, let `mutate` change it, write it back, all under the
        store lock.

        A caller that reads, waits, then writes can overwrite a delete or an
        edit made in between. Here `mutate` sees the current record and
        returns False to leave it untouched. Returns the stored record, or
        None when the record is missing or `mutate` declined.
        """
        with self._lock:
            record = read()
            if record is None or not mutate(record):
                return None
            return write(record)

    def update_durable_memory(
        self,
        user_id: str,
        memory_id: str,
        mutate: Callable[[Dict[str, Any]], bool],
    ) -> Dict[str, Any] | None:
        return self._update_locked(
            lambda: self.read_durable_memory(user_id, memory_id),
            self.write_durable_memory,
            mutate,
        )

    def update_saved_context_note(
        self,
        user_id: str,
        note_id: str,
        mutate: Callable[[Dict[str, Any]], bool],
    ) -> Dict[str, Any] | None:
        return self._update_locked(
            lambda: self.read_saved_context_note(user_id, note_id),
            self.write_saved_context_note,
            mutate,
        )

    def update_summary(
        self,
        user_id: str,
        summary_id: str,
        mutate: Callable[[Dict[str, Any]], bool],
    ) -> Dict[str, Any] | None:
        return self._update_locked(
            lambda: self.read_summary(user_id, summary_id),
            self.write_summary,
            mutate,
        )

    def update_candidate(
        self,
        user_id: str,
        candidate_id: str,
        mutate: Callable[[Dict[str, Any]], bool],
    ) -> Dict[str, Any] | None:
        return self._update_locked(
            lambda: self.read_candidate(user_id, candidate_id),
            self.write_candidate,
            mutate,
        )

    def list_durable_memories(
        self, user_id: str, *, project_id: str | None = None
    ) -> List[Dict[str, Any]]:
        if project_id:
            files: Iterable[Path] = [
                self._project_root(user_id, project_id) / "durable_memories.json"
            ]
        else:
            files = list(self._user_root(user_id).glob("projects/*/durable_memories.json"))
            files.append(self._all_projects_root(user_id) / "durable_memories.json")
        return self._list_from_files(files)

    def write_summary(self, summary: Dict[str, Any]) -> Dict[str, Any]:
        path = self._project_root(
            _required(summary.get("user_id"), "user_id"),
            _required(summary.get("project_id"), "project_id"),
        ) / "summaries.json"
        return self._upsert(path, summary)

    def read_summary(self, user_id: str, summary_id: str) -> Dict[str, Any] | None:
        files = self._user_root(user_id).glob("projects/*/summaries.json")
        return self._read_from_files(files, summary_id)

    def list_summaries(
        self, user_id: str, *, project_id: str | None = None
    ) -> List[Dict[str, Any]]:
        if project_id:
            files: Iterable[Path] = [
                self._project_root(user_id, project_id) / "summaries.json"
            ]
        else:
            files = self._user_root(user_id).glob("projects/*/summaries.json")
        return self._list_from_files(files)

    def write_assembly_trace(self, trace: Dict[str, Any]) -> Dict[str, Any]:
        path = self._session_root(
            _required(trace.get("user_id"), "user_id"),
            _required(trace.get("project_id"), "project_id"),
            _required(trace.get("session_id"), "session_id"),
        ) / "assembly_traces.json"
        return self._upsert(path, trace)

    def list_assembly_traces(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        turn_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        if project_id and session_id:
            files: Iterable[Path] = [
                self._session_root(user_id, project_id, session_id)
                / "assembly_traces.json"
            ]
        elif project_id:
            files = self._project_root(user_id, project_id).glob(
                "sessions/*/assembly_traces.json"
            )
        else:
            files = self._user_root(user_id).glob(
                "projects/*/sessions/*/assembly_traces.json"
            )
        rows = self._list_from_files(files)
        token = str(turn_id or "").strip()
        if token:
            rows = [row for row in rows if str(row.get("turn_id") or "") == token]
        return rows

    def write_tombstone(self, tombstone: Dict[str, Any]) -> Dict[str, Any]:
        path = self._user_root(
            _required(tombstone.get("user_id"), "user_id")
        ) / "tombstones.json"
        return self._upsert(path, tombstone)

    def list_tombstones(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        rows = self._list_from_files([self._user_root(user_id) / "tombstones.json"])
        if project_id:
            rows = [
                row
                for row in rows
                if str(row.get("project_id") or "").strip() == str(project_id).strip()
            ]
        return rows

    def write_candidate(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        path = self._project_root(
            _required(candidate.get("user_id"), "user_id"),
            _required(candidate.get("project_id"), "project_id"),
        ) / "memory_candidates.json"
        return self._upsert(path, candidate)

    def read_candidate(
        self, user_id: str, candidate_id: str
    ) -> Dict[str, Any] | None:
        files = self._user_root(user_id).glob("projects/*/memory_candidates.json")
        return self._read_from_files(files, candidate_id)

    def list_candidates(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        if project_id:
            files: Iterable[Path] = [
                self._project_root(user_id, project_id) / "memory_candidates.json"
            ]
        else:
            files = self._user_root(user_id).glob("projects/*/memory_candidates.json")
        return self._list_from_files(files)

    def write_compaction_job(self, job: Dict[str, Any]) -> Dict[str, Any]:
        path = self._project_root(
            _required(job.get("user_id"), "user_id"),
            _required(job.get("project_id"), "project_id"),
        ) / "compaction_jobs.json"
        return self._upsert(path, job)

    def read_compaction_job(
        self, user_id: str, job_id: str
    ) -> Dict[str, Any] | None:
        files = self._user_root(user_id).glob("projects/*/compaction_jobs.json")
        return self._read_from_files(files, job_id)

    def list_compaction_jobs(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
    ) -> List[Dict[str, Any]]:
        if project_id:
            files: Iterable[Path] = [
                self._project_root(user_id, project_id) / "compaction_jobs.json"
            ]
        else:
            files = self._user_root(user_id).glob("projects/*/compaction_jobs.json")
        rows = self._list_from_files(files)
        token = str(session_id or "").strip()
        if token:
            rows = [row for row in rows if str(row.get("session_id") or "") == token]
        return rows


class MemoryService:
    """Backend boundary for Forge memory records and context assembly."""

    def __init__(
        self,
        *,
        store: MemoryStore | None = None,
        persistence: PersistenceService | None = None,
    ) -> None:
        self.store = store or MemoryStore()
        self.persistence = persistence or PersistenceService()
        self.context_builder = MemoryContextBuilder(
            store=self.store,
            persistence=self.persistence,
            trace_recorder=lambda payload: self.record_assembly_trace(
                str(payload.get("user_id") or ""),
                payload,
            ),
        )

        def _skill_lookup(name: str) -> Dict[str, Any] | None:
            # user/project are bound per-build via _skill_lookup_scope
            from harness.fora.backend.services.builtin_skills_registry import (
                get_builtin_skill,
            )
            scope = getattr(self, "_skill_lookup_scope", None)
            if not scope:
                return get_builtin_skill(name)
            try:
                row = self.persistence.get_skill(
                    scope["user_id"], scope["project_id"], name
                )
            except Exception:
                row = None
            if row is not None:
                return row
            return get_builtin_skill(name)

        self.context_builder.skill_lookup = _skill_lookup
        self.compaction_compiler = ForgeMemoryCompactionCompiler()
        self.extraction_engine = ConservativeMemoryExtractionEngine()

    def _ensure_project(self, user_id: str, project_id: str) -> Dict[str, Any]:
        return self.persistence.get_project(user_id, _required(project_id, "project_id"))

    def _ensure_session(
        self, user_id: str, project_id: str, session_id: str
    ) -> Dict[str, Any]:
        project = self._ensure_project(user_id, project_id)
        session_token = _required(session_id, "session_id")
        try:
            conversation = self.persistence.get_conversation(user_id, session_token)
        except KeyError:
            ensure_conversation = getattr(self.persistence, "ensure_conversation", None)
            if not callable(ensure_conversation):
                raise
            conversation = ensure_conversation(
                user_id,
                str(project.get("id") or project_id),
                session_token,
                messages=[],
            )
        if str(conversation.get("project_id") or "") != str(project.get("id") or ""):
            raise ValueError("session_id does not belong to the requested project.")
        return conversation

    def _focus_id_for_session(
        self, user_id: str, project_id: str, session_id: str | None
    ) -> str | None:
        token = str(session_id or "").strip()
        if not token:
            return None
        getter = getattr(self.persistence, "get_focus_for_session", None)
        if not callable(getter):
            conversation = None
            try:
                conversation = self.persistence.get_conversation(user_id, token)
            except Exception:
                return None
            if isinstance(conversation, dict):
                focus_token = str(conversation.get("focus_id") or "").strip()
                return focus_token or None
            return None
        try:
            focus = getter(user_id, project_id, token)
        except Exception:
            return None
        if isinstance(focus, dict):
            return str(focus.get("id") or "").strip() or None
        return None

    def _log(self, event: str, **payload: Any) -> None:
        redacted = {
            key: value
            for key, value in payload.items()
            if key not in {"content", "text", "raw"}
        }
        log_event(logger, event, **redacted)

    def _candidate_tombstones(
        self,
        user_id: str,
        *,
        project_id: str | None,
    ) -> List[Dict[str, Any]]:
        rows = self.store.list_tombstones(user_id)
        project_token = str(project_id or "").strip()
        if project_token:
            return [
                row
                for row in rows
                if not str(row.get("project_id") or "").strip()
                or str(row.get("project_id") or "").strip() == project_token
            ]
        return rows

    def _find_tombstone_blocker(
        self,
        user_id: str,
        *,
        project_id: str | None,
        content: Any,
        source_refs: Iterable[Dict[str, Any]],
    ) -> Dict[str, Any] | None:
        content_hash = _content_hash(content)
        source_keys = _source_refs_identity_keys(source_refs)
        for tombstone in self._candidate_tombstones(user_id, project_id=project_id):
            if content_hash and content_hash == str(tombstone.get("content_hash") or ""):
                return tombstone
            tombstone_keys = _source_refs_identity_keys(
                _object_list(tombstone.get("source_refs"))
            )
            for key in TOMBSTONE_SOURCE_KEYS:
                token = str(tombstone.get(key) or "").strip()
                if token:
                    tombstone_keys.add(f"{key}:{token}")
            if source_keys and tombstone_keys and source_keys & tombstone_keys:
                return tombstone
        return None

    def _ensure_not_tombstoned(
        self,
        user_id: str,
        *,
        project_id: str | None,
        content: Any,
        source_refs: Iterable[Dict[str, Any]],
        allow_restore: bool = False,
    ) -> Dict[str, Any] | None:
        blocker = self._find_tombstone_blocker(
            user_id,
            project_id=project_id,
            content=content,
            source_refs=source_refs,
        )
        if blocker and not allow_restore:
            raise ValueError(
                "Memory source or content was previously forgotten; restore it explicitly before saving it again."
            )
        return blocker

    def create_saved_context_note(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        session_id = _required(data.get("session_id"), "session_id")
        self._ensure_session(user_id, project_id, session_id)
        content = _required(data.get("content"), "content")
        assistant_message_id = _required(
            data.get("assistant_message_id"), "assistant_message_id"
        )
        source = _normalize_source_ref(
            data.get("source"),
            default_kind="user_saved_context",
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            message_id=assistant_message_id,
        )
        now = _utc_now()
        note_scope = str(data.get("scope") or "project").strip().lower()
        if note_scope not in {"project", "session"}:
            note_scope = "project"
        note = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": SAVED_CONTEXT_NOTE_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "focus_id": str(data.get("focus_id") or "").strip()
            or self._focus_id_for_session(user_id, project_id, session_id),
            "scope": note_scope,
            "assistant_message_id": assistant_message_id,
            "content": content,
            "order_index": max(0, int(data.get("order_index") or 0)),
            "status": "active",
            "source": source,
            "privacy": _normalize_privacy(data.get("privacy"), content=content),
            "created_at": now,
            "updated_at": now,
        }
        self._log("memory.note.created", user_id=user_id, project_id=project_id)
        return self.store.write_saved_context_note(note)

    def update_saved_context_note(
        self, user_id: str, note_id: str, patch: Dict[str, Any]
    ) -> Dict[str, Any]:
        note = self.store.read_saved_context_note(user_id, note_id)
        if note is None or note.get("status") == "deleted":
            raise KeyError(f"Unknown saved context note '{note_id}'")
        self._ensure_session(user_id, note["project_id"], note["session_id"])
        data = _json_object(patch)

        def apply(current: Dict[str, Any]) -> bool:
            if current.get("status") == "deleted":
                return False
            if "content" in data:
                current["content"] = _required(data.get("content"), "content")
                current["privacy"] = _normalize_privacy(
                    data.get("privacy") or current.get("privacy"),
                    content=current["content"],
                )
            if "order_index" in data:
                current["order_index"] = max(0, int(data.get("order_index") or 0))
            current["updated_at"] = _utc_now()
            return True

        stored = self.store.update_saved_context_note(user_id, note_id, apply)
        if stored is None:
            raise KeyError(f"Unknown saved context note '{note_id}'")
        self._log(
            "memory.note.updated",
            user_id=user_id,
            project_id=stored.get("project_id"),
            note_id=stored.get("id"),
        )
        return stored

    def delete_saved_context_note(
        self, user_id: str, note_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]:
        note = self.store.read_saved_context_note(user_id, note_id)
        if note is None or note.get("status") == "deleted":
            raise KeyError(f"Unknown saved context note '{note_id}'")
        self._ensure_session(user_id, note["project_id"], note["session_id"])
        now = _utc_now()

        def mark_deleted(current: Dict[str, Any]) -> bool:
            if current.get("status") == "deleted":
                return False
            current["status"] = "deleted"
            current["deleted_at"] = now
            current["updated_at"] = now
            return True

        note = self.store.update_saved_context_note(user_id, note_id, mark_deleted)
        if note is None:
            raise KeyError(f"Unknown saved context note '{note_id}'")
        tombstone = self.create_tombstone(
            user_id,
            {
                "project_id": note.get("project_id"),
                "note_id": note.get("id"),
                "reason": reason,
                "content_hash": _content_hash(note.get("content")),
                "source_refs": [note.get("source")],
            },
        )
        self._log(
            "memory.note.deleted",
            user_id=user_id,
            project_id=note.get("project_id"),
            note_id=note.get("id"),
            tombstone_id=tombstone.get("id"),
        )
        return {"note": deepcopy(note), "tombstone": tombstone}

    def list_saved_context_notes(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]:
        if project_id and session_id:
            project = self._ensure_project(user_id, project_id)
            try:
                conversation = self.persistence.get_conversation(
                    user_id,
                    _required(session_id, "session_id"),
                )
            except KeyError:
                return {"count": 0, "records": []}
            if str(conversation.get("project_id") or "") != str(project.get("id") or ""):
                raise ValueError("session_id does not belong to the requested project.")
        elif project_id:
            self._ensure_project(user_id, project_id)
        rows = self.store.list_saved_context_notes(
            user_id,
            project_id=project_id,
            session_id=session_id,
        )
        if status:
            rows = [row for row in rows if str(row.get("status") or "") == status]
        return {"count": len(rows), "records": rows}

    def remember_explicit_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        self._ensure_project(user_id, project_id)
        session_id = str(data.get("session_id") or "").strip() or None
        if session_id:
            self._ensure_session(user_id, project_id, session_id)
        message_id = (
            str(data.get("message_id") or "").strip()
            or str(data.get("assistant_message_id") or "").strip()
            or None
        )
        source = _normalize_source_ref(
            data.get("source"),
            default_kind="explicit_user_remember",
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            message_id=message_id,
        )
        source_refs = _normalize_source_refs(data.get("source_refs"), fallback=source)
        confidence = max(0.85, _clamped_float(data.get("confidence"), 1.0))
        scope = _normalize_write_scope(data.get("scope") or "project")
        memory = self.create_durable_memory(
            user_id,
            {
                "project_id": project_id,
                "session_id": session_id,
                "scope": scope,
                "kind": str(data.get("kind") or "project_fact").strip(),
                "content": data.get("content"),
                "normalized_subject": data.get("normalized_subject"),
                "tags": data.get("tags"),
                "confidence": confidence,
                "importance": data.get("importance", 0.8),
                "status": "active",
                "pinned": bool(data.get("pinned", False)),
                "injection_disabled": bool(data.get("injection_disabled", False)),
                "source": source,
                "source_refs": source_refs,
                "privacy": data.get("privacy"),
                "valid_from": data.get("valid_from"),
                "valid_until": data.get("valid_until"),
                "allow_tombstone_restore": bool(
                    data.get("allow_tombstone_restore")
                    or data.get("restore_tombstoned_source")
                ),
            },
        )
        result = {
            "status": "remembered",
            "memory_id": memory["id"],
            "scope": memory["scope"],
            "project_id": project_id,
            "message": (
                "Saved to all-project memory."
                if memory["scope"] == "all_projects"
                else "Saved to this project memory."
            ),
        }
        self._log(
            "memory.explicit_remember.completed",
            user_id=user_id,
            project_id=project_id,
            memory_id=memory.get("id"),
            scope=memory.get("scope"),
        )
        return {"result": result, "memory": memory}

    def forget_explicit_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        reason = _normalize_delete_reason(
            data.get("reason") or ("incorrect" if data.get("incorrect") else "user_forget")
        )
        deleted_records: List[Dict[str, Any]] = []
        tombstones: List[Dict[str, Any]] = []

        memory_id = str(data.get("memory_id") or "").strip()
        if memory_id:
            deleted = self.delete_durable_memory(user_id, memory_id, reason=reason)
            deleted_records.append(
                {"record_type": "durable_memory", "record": deleted["memory"]}
            )
            tombstones.append(deleted["tombstone"])

        note_id = str(data.get("note_id") or "").strip()
        if note_id:
            deleted = self.delete_saved_context_note(user_id, note_id, reason=reason)
            deleted_records.append(
                {"record_type": "saved_context_note", "record": deleted["note"]}
            )
            tombstones.append(deleted["tombstone"])

        if not deleted_records and str(data.get("content") or "").strip():
            content_hash = _content_hash(data.get("content"))
            project_id = str(data.get("project_id") or "").strip() or None
            if project_id:
                self._ensure_project(user_id, project_id)
            candidates = self.list_durable_memories(
                user_id,
                project_id=project_id,
                status="active",
            )["records"]
            for memory in candidates:
                if _content_hash(memory.get("content")) != content_hash:
                    continue
                deleted = self.delete_durable_memory(
                    user_id,
                    str(memory.get("id") or ""),
                    reason=reason,
                )
                deleted_records.append(
                    {"record_type": "durable_memory", "record": deleted["memory"]}
                )
                tombstones.append(deleted["tombstone"])

        if not deleted_records:
            raise KeyError("No active memory matched the forget request.")

        result = {
            "status": "forgotten",
            "reason": reason,
            "forgotten_count": len(deleted_records),
            "tombstone_ids": [str(row.get("id") or "") for row in tombstones],
            "message": "Forgotten memory is tombstoned and will not be injected.",
        }
        self._log(
            "memory.explicit_forget.completed",
            user_id=user_id,
            reason=reason,
            forgotten_count=len(deleted_records),
        )
        return {"result": result, "records": deleted_records, "tombstones": tombstones}

    def create_durable_memory(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        scope = _normalize_write_scope(data.get("scope"))
        project_id = str(data.get("project_id") or "").strip() or None
        if scope == "project":
            project = self._ensure_project(user_id, _required(project_id, "project_id"))
            project_id = str(project["id"])
        else:
            project_id = None
        content = _required(data.get("content"), "content")
        kind = str(data.get("kind") or "project_fact").strip()
        if kind not in DURABLE_KINDS:
            raise ValueError(f"kind must be one of: {', '.join(sorted(DURABLE_KINDS))}.")
        source = _normalize_source_ref(
            data.get("source"),
            default_kind="manual_manager_edit",
            user_id=user_id,
            project_id=project_id,
            session_id=str(data.get("session_id") or "").strip() or None,
        )
        source_refs = _normalize_source_refs(data.get("source_refs"), fallback=source)
        self._ensure_not_tombstoned(
            user_id,
            project_id=project_id,
            content=content,
            source_refs=source_refs,
            allow_restore=bool(
                data.get("allow_tombstone_restore")
                or data.get("restore_tombstoned_source")
            ),
        )
        now = _utc_now()
        metadata = _json_object(data.get("metadata"))
        session_id = str(data.get("session_id") or "").strip() or None
        memory = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": DURABLE_MEMORY_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "focus_id": str(data.get("focus_id") or "").strip()
            or self._focus_id_for_session(user_id, project_id, session_id),
            "scope": scope,
            "kind": kind,
            "content": content,
            "normalized_subject": str(data.get("normalized_subject") or "").strip()
            or None,
            "tags": _string_list(data.get("tags")),
            "confidence": _clamped_float(data.get("confidence"), 1.0),
            "importance": _clamped_float(data.get("importance"), 0.5),
            "status": _normalize_status(data.get("status"), ACTIVE_STATUSES),
            "pinned": bool(data.get("pinned", False)),
            "deprioritized": bool(
                data.get("deprioritized", metadata.get("deprioritized", False))
            ),
            "injection_disabled": bool(data.get("injection_disabled", False)),
            "privacy": _normalize_privacy(data.get("privacy"), content=content),
            "source": source,
            "source_refs": source_refs,
            "metadata": metadata,
            "valid_from": str(data.get("valid_from") or "").strip() or None,
            "valid_until": str(data.get("valid_until") or "").strip() or None,
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
            "last_used_at": None,
            "use_count": 0,
            "version": 1,
            "supersedes_memory_id": str(data.get("supersedes_memory_id") or "").strip()
            or None,
            "superseded_by_memory_id": str(
                data.get("superseded_by_memory_id") or ""
            ).strip()
            or None,
        }
        self._log(
            "memory.durable.created",
            user_id=user_id,
            project_id=project_id,
            scope=scope,
            kind=kind,
        )
        return self.store.write_durable_memory(memory)

    def update_durable_memory(
        self, user_id: str, memory_id: str, patch: Dict[str, Any]
    ) -> Dict[str, Any]:
        memory = self.store.read_durable_memory(user_id, memory_id)
        if memory is None or memory.get("status") == "deleted":
            raise KeyError(f"Unknown durable memory '{memory_id}'")
        if memory.get("scope") == "project":
            self._ensure_project(user_id, _required(memory.get("project_id"), "project_id"))
        data = _json_object(patch)

        def apply(memory: Dict[str, Any]) -> bool:
            if memory.get("status") == "deleted":
                return False
            content_changed = False
            if "content" in data:
                new_content = _required(data.get("content"), "content")
                content_changed = new_content != memory.get("content")
                memory["content"] = new_content
                memory["privacy"] = _normalize_privacy(
                    data.get("privacy") or memory.get("privacy"),
                    content=new_content,
                )
            for key in ("normalized_subject", "valid_from", "valid_until"):
                if key in data:
                    memory[key] = str(data.get(key) or "").strip() or None
            if "kind" in data:
                kind = str(data.get("kind") or "").strip()
                if kind not in DURABLE_KINDS:
                    raise ValueError(f"kind must be one of: {', '.join(sorted(DURABLE_KINDS))}.")
                memory["kind"] = kind
            if "tags" in data:
                memory["tags"] = _string_list(data.get("tags"))
            if "confidence" in data:
                memory["confidence"] = _clamped_float(data.get("confidence"), 1.0)
            if "importance" in data:
                memory["importance"] = _clamped_float(data.get("importance"), 0.5)
            if "status" in data:
                memory["status"] = _normalize_status(data.get("status"), ACTIVE_STATUSES)
            if "metadata" in data:
                metadata = _json_object(memory.get("metadata"))
                metadata.update(_json_object(data.get("metadata")))
                memory["metadata"] = metadata
            for key in ("pinned", "deprioritized", "injection_disabled"):
                if key in data:
                    memory[key] = bool(data.get(key))
            if content_changed:
                memory["version"] = int(memory.get("version") or 1) + 1
            memory["updated_at"] = _utc_now()
            return True

        stored = self.store.update_durable_memory(user_id, memory_id, apply)
        if stored is None:
            raise KeyError(f"Unknown durable memory '{memory_id}'")
        self._log(
            "memory.durable.updated",
            user_id=user_id,
            project_id=stored.get("project_id"),
            memory_id=stored.get("id"),
        )
        return stored

    def delete_durable_memory(
        self, user_id: str, memory_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]:
        memory = self.store.read_durable_memory(user_id, memory_id)
        if memory is None or memory.get("status") == "deleted":
            raise KeyError(f"Unknown durable memory '{memory_id}'")
        if memory.get("scope") == "project":
            self._ensure_project(user_id, _required(memory.get("project_id"), "project_id"))
        now = _utc_now()

        def mark_deleted(current: Dict[str, Any]) -> bool:
            if current.get("status") == "deleted":
                return False
            current["status"] = "deleted"
            current["deleted_at"] = now
            current["updated_at"] = now
            return True

        memory = self.store.update_durable_memory(user_id, memory_id, mark_deleted)
        if memory is None:
            raise KeyError(f"Unknown durable memory '{memory_id}'")
        tombstone = self.create_tombstone(
            user_id,
            {
                "project_id": memory.get("project_id"),
                "memory_id": memory.get("id"),
                "reason": reason,
                "content_hash": _content_hash(memory.get("content")),
                "source_refs": memory.get("source_refs") or [memory.get("source")],
            },
        )
        self._log(
            "memory.durable.deleted",
            user_id=user_id,
            project_id=memory.get("project_id"),
            memory_id=memory.get("id"),
            tombstone_id=tombstone.get("id"),
        )
        return {"memory": deepcopy(memory), "tombstone": tombstone}

    def list_durable_memories(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        scope: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]:
        project_token = str(project_id or "").strip() or None
        if project_token:
            self._ensure_project(user_id, project_token)
        rows = self.store.list_durable_memories(user_id, project_id=project_token)
        scope_token = str(scope or "").strip()
        if scope_token:
            rows = [row for row in rows if str(row.get("scope") or "") == scope_token]
        if status:
            rows = [row for row in rows if str(row.get("status") or "") == status]
        return {"count": len(rows), "records": rows}

    def create_summary(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        self._ensure_project(user_id, project_id)
        scope = _normalize_summary_scope(data.get("scope"))
        session_id = str(data.get("session_id") or "").strip() or None
        if scope == "session":
            session_id = _required(session_id, "session_id")
            self._ensure_session(user_id, project_id, session_id)
        summary_kind = str(data.get("summary_kind") or "compaction").strip()
        if summary_kind not in SUMMARY_KINDS:
            raise ValueError(
                f"summary_kind must be one of: {', '.join(sorted(SUMMARY_KINDS))}."
            )
        content = _summary_content(data.get("content"))
        source = _normalize_source_ref(
            data.get("source"),
            default_kind="forge_compaction",
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
        )
        now = _utc_now()
        summary = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": SUMMARY_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "focus_id": str(data.get("focus_id") or "").strip()
            or self._focus_id_for_session(user_id, project_id, session_id),
            "scope": scope,
            "summary_kind": summary_kind,
            "covered_turn_ids": _string_list(data.get("covered_turn_ids")),
            "covered_message_ids": _string_list(data.get("covered_message_ids")),
            "covered_note_ids": _string_list(data.get("covered_note_ids")),
            "content": content,
            "token_count_estimate": max(0, int(data.get("token_count_estimate") or 0)),
            "source": source,
            "privacy": _normalize_privacy(data.get("privacy"), content=json.dumps(content)),
            "status": _normalize_status(data.get("status"), {"active", "archived", "deleted"}),
            "created_at": now,
            "updated_at": now,
            "deleted_at": None,
            "version": 1,
            "metadata": _json_object(data.get("metadata")),
            "supersedes_summary_id": str(
                data.get("supersedes_summary_id") or ""
            ).strip()
            or None,
            "superseded_by_summary_id": str(
                data.get("superseded_by_summary_id") or ""
            ).strip()
            or None,
        }
        self._log("memory.summary.created", user_id=user_id, project_id=project_id)
        return self.store.write_summary(summary)

    def delete_summary(
        self, user_id: str, summary_id: str, *, reason: str = "user_forget"
    ) -> Dict[str, Any]:
        summary = self.store.read_summary(user_id, summary_id)
        if summary is None or summary.get("status") == "deleted":
            raise KeyError(f"Unknown memory summary '{summary_id}'")
        self._ensure_project(user_id, _required(summary.get("project_id"), "project_id"))
        now = _utc_now()

        def mark_deleted(current: Dict[str, Any]) -> bool:
            if current.get("status") == "deleted":
                return False
            current["status"] = "deleted"
            current["deleted_at"] = now
            current["updated_at"] = now
            return True

        summary = self.store.update_summary(user_id, summary_id, mark_deleted)
        if summary is None:
            raise KeyError(f"Unknown memory summary '{summary_id}'")
        tombstone = self.create_tombstone(
            user_id,
            {
                "project_id": summary.get("project_id"),
                "summary_id": summary.get("id"),
                "reason": reason,
                "content_hash": _content_hash(json.dumps(summary.get("content", {}))),
                "source_refs": [summary.get("source")],
            },
        )
        self._log(
            "memory.summary.deleted",
            user_id=user_id,
            project_id=summary.get("project_id"),
            summary_id=summary.get("id"),
            tombstone_id=tombstone.get("id"),
        )
        return {"summary": deepcopy(summary), "tombstone": tombstone}

    def list_summaries(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        scope: str | None = None,
        status: str = "active",
    ) -> Dict[str, Any]:
        project_token = str(project_id or "").strip() or None
        if project_token:
            self._ensure_project(user_id, project_token)
        rows = self.store.list_summaries(user_id, project_id=project_token)
        if session_id:
            rows = [row for row in rows if str(row.get("session_id") or "") == session_id]
        if scope:
            rows = [row for row in rows if str(row.get("scope") or "") == scope]
        if status:
            rows = [row for row in rows if str(row.get("status") or "") == status]
        return {"count": len(rows), "records": rows}

    def record_assembly_trace(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        session_id = _required(data.get("session_id"), "session_id")
        self._ensure_session(user_id, project_id, session_id)
        now = _utc_now()
        trace = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": ASSEMBLY_TRACE_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "turn_id": _required(data.get("turn_id"), "turn_id"),
            "selected_memory_scope": normalize_memory_read_scope(
                data.get("selected_memory_scope")
            ),
            "included_recent_message_ids": _string_list(
                data.get("included_recent_message_ids")
            ),
            "included_summary_ids": _string_list(data.get("included_summary_ids")),
            "included_note_ids": _string_list(data.get("included_note_ids")),
            "included_durable_memory_ids": _string_list(
                data.get("included_durable_memory_ids")
            ),
            "excluded_candidates": _object_list(data.get("excluded_candidates")),
            "conflicts": _object_list(data.get("conflicts")),
            "token_budget": _json_object(data.get("token_budget")),
            "prompt_block_order": _string_list(data.get("prompt_block_order")),
            "created_at": str(data.get("created_at") or now).strip() or now,
        }
        self._log(
            "memory.resolve.completed",
            user_id=user_id,
            project_id=project_id,
            trace_id=trace["id"],
        )
        return self.store.write_assembly_trace(trace)

    def list_assembly_traces(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        session_id: str | None = None,
        turn_id: str | None = None,
    ) -> Dict[str, Any]:
        if project_id and session_id:
            self._ensure_session(user_id, project_id, session_id)
        elif project_id:
            self._ensure_project(user_id, project_id)
        rows = self.store.list_assembly_traces(
            user_id,
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
        )
        return {"count": len(rows), "records": rows}

    def create_tombstone(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = str(data.get("project_id") or "").strip() or None
        if project_id:
            self._ensure_project(user_id, project_id)
        reason = _normalize_delete_reason(data.get("reason"))
        source_refs = _object_list(data.get("source_refs"))
        if not source_refs:
            source_refs = [
                _normalize_source_ref(
                    {},
                    default_kind="memory_delete",
                    user_id=user_id,
                    project_id=project_id,
                )
            ]
        tombstone = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": TOMBSTONE_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "memory_id": str(data.get("memory_id") or "").strip() or None,
            "note_id": str(data.get("note_id") or "").strip() or None,
            "summary_id": str(data.get("summary_id") or "").strip() or None,
            "source_refs": source_refs,
            "content_hash": str(data.get("content_hash") or "").strip() or None,
            "reason": reason,
            "created_at": str(data.get("created_at") or _utc_now()).strip(),
            "retention_until": str(data.get("retention_until") or "").strip() or None,
        }
        self._log(
            "memory.tombstone.created",
            user_id=user_id,
            project_id=project_id,
            reason=reason,
        )
        return self.store.write_tombstone(tombstone)

    def list_tombstones(
        self, user_id: str, *, project_id: str | None = None
    ) -> Dict[str, Any]:
        if project_id:
            self._ensure_project(user_id, project_id)
        rows = self.store.list_tombstones(user_id, project_id=project_id)
        return {"count": len(rows), "records": rows}

    def _active_compaction_summaries(
        self,
        user_id: str,
        *,
        project_id: str,
        session_id: str | None = None,
        scope: str | None = None,
    ) -> List[Dict[str, Any]]:
        rows = self.store.list_summaries(user_id, project_id=project_id)
        summaries: List[Dict[str, Any]] = []
        for row in rows:
            if str(row.get("status") or "") != "active":
                continue
            if str(row.get("summary_kind") or "") not in {
                "compaction",
                "rolling_project_state",
            }:
                continue
            if scope and str(row.get("scope") or "") != scope:
                continue
            if session_id and str(row.get("scope") or "") == "session":
                if str(row.get("session_id") or "") != str(session_id):
                    continue
            summaries.append(row)
        return summaries

    def _covered_summary_message_ids(
        self,
        summaries: Iterable[Dict[str, Any]],
    ) -> set[str]:
        covered: set[str] = set()
        for summary in summaries:
            covered.update(_string_list(summary.get("covered_message_ids")))
        return covered

    def _coerce_positive_int(self, value: Any, default: int) -> int:
        try:
            number = int(value or default)
        except (TypeError, ValueError):
            number = default
        return max(1, number)

    def _archive_summaries(
        self,
        summaries: Iterable[Dict[str, Any]],
        *,
        superseded_by_summary_id: str,
    ) -> List[Dict[str, Any]]:
        archived: List[Dict[str, Any]] = []
        now = _utc_now()
        for summary in summaries:
            summary_id = str(summary.get("id") or "").strip()
            if not summary_id or summary_id == superseded_by_summary_id:
                continue
            row = deepcopy(summary)
            row["status"] = "archived"
            row["updated_at"] = now
            row["superseded_by_summary_id"] = superseded_by_summary_id
            archived.append(self.store.write_summary(row))
        return archived

    def _write_compaction_job(
        self,
        user_id: str,
        payload: Dict[str, Any],
        *,
        status: str = "running",
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        session_id = _required(data.get("session_id"), "session_id")
        now = _utc_now()
        job = {
            "id": str(data.get("job_id") or data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": COMPACTION_JOB_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "status": _normalize_status(
                status,
                COMPACTION_JOB_STATUSES,
                default="running",
            ),
            "trigger": str(data.get("trigger") or "manual").strip() or "manual",
            "recent_turns_to_keep": self._coerce_positive_int(
                data.get("recent_turns_to_keep"),
                DEFAULT_RECENT_TURNS_TO_KEEP,
            ),
            "include_project_summary": bool(
                data.get("include_project_summary", True)
            ),
            "regenerate": bool(data.get("regenerate", False)),
            "covered_message_ids": [],
            "retained_message_ids": [],
            "summary_ids": [],
            "candidate_ids": [],
            "input_hash": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
            "started_at": now if status == "running" else None,
            "completed_at": None,
        }
        return self.store.write_compaction_job(job)

    def _finish_compaction_job(
        self,
        job: Dict[str, Any],
        *,
        status: str,
        summary_ids: Iterable[str] = (),
        candidate_ids: Iterable[str] = (),
        covered_message_ids: Iterable[str] = (),
        retained_message_ids: Iterable[str] = (),
        input_hash: str | None = None,
        error: str | None = None,
    ) -> Dict[str, Any]:
        row = deepcopy(job)
        row["status"] = _normalize_status(
            status,
            COMPACTION_JOB_STATUSES,
            default="succeeded",
        )
        row["summary_ids"] = _string_list(list(summary_ids))
        row["candidate_ids"] = _string_list(list(candidate_ids))
        row["covered_message_ids"] = _string_list(list(covered_message_ids))
        row["retained_message_ids"] = _string_list(list(retained_message_ids))
        row["input_hash"] = str(input_hash or row.get("input_hash") or "").strip() or None
        row["error"] = str(error or "").strip() or None
        row["updated_at"] = _utc_now()
        row["completed_at"] = row["updated_at"]
        return self.store.write_compaction_job(row)

    def _attach_compaction_candidates(
        self,
        user_id: str,
        *,
        summary: Dict[str, Any],
        candidate_payloads: Iterable[Dict[str, Any]],
    ) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
        records: List[Dict[str, Any]] = []
        project_id = _required(summary.get("project_id"), "project_id")
        session_id = str(summary.get("session_id") or "").strip() or None
        summary_id = _required(summary.get("id"), "summary_id")
        summary_source = {
            "kind": "forge_compaction",
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "summary_id": summary_id,
        }
        for payload in candidate_payloads:
            data = _json_object(payload)
            source_refs = _object_list(data.get("source_refs"))
            source_refs.append(summary_source)
            candidate = self.create_candidate(
                user_id,
                {
                    **data,
                    "project_id": project_id,
                    "source": summary_source,
                    "source_refs": source_refs,
                    "should_auto_save": False,
                    "needs_user_review": True,
                },
            )
            records.append(candidate)
        if not records:
            return summary, records
        updated = deepcopy(summary)
        content = _summary_content(updated.get("content"))
        content["memory_candidates"] = records
        updated["content"] = content
        updated["updated_at"] = _utc_now()
        return self.store.write_summary(updated), records

    def compact(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        session_id = _required(data.get("session_id"), "session_id")
        conversation = self._ensure_session(user_id, project_id, session_id)
        project_id = str(conversation.get("project_id") or project_id)
        recent_turns_to_keep = self._coerce_positive_int(
            data.get("recent_turns_to_keep"),
            DEFAULT_RECENT_TURNS_TO_KEEP,
        )
        include_project_summary = bool(data.get("include_project_summary", True))
        regenerate = bool(data.get("regenerate", False))
        trigger = str(data.get("trigger") or "manual").strip() or "manual"
        job = self._write_compaction_job(
            user_id,
            {
                **data,
                "project_id": project_id,
                "session_id": session_id,
                "trigger": trigger,
                "recent_turns_to_keep": recent_turns_to_keep,
                "include_project_summary": include_project_summary,
                "regenerate": regenerate,
            },
        )
        self._log(
            "memory.compaction.started",
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            trigger=trigger,
            job_id=job.get("id"),
        )
        try:
            session_summaries = self._active_compaction_summaries(
                user_id,
                project_id=project_id,
                session_id=session_id,
                scope="session",
            )
            covered_ids = set() if regenerate else self._covered_summary_message_ids(
                session_summaries
            )
            notes = self.store.list_saved_context_notes(
                user_id,
                project_id=project_id,
                session_id=session_id,
            )
            compiled = self.compaction_compiler.compile(
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                messages=list(conversation.get("messages") or []),
                saved_context_notes=notes,
                existing_covered_message_ids=covered_ids,
                recent_turns_to_keep=recent_turns_to_keep,
                trigger=trigger,
                include_project_summary=include_project_summary,
                regenerate=regenerate,
            )
            if compiled.status == "noop":
                existing_ids = [
                    str(summary.get("id") or "")
                    for summary in session_summaries
                    if str(summary.get("id") or "")
                ]
                job = self._finish_compaction_job(
                    job,
                    status="noop",
                    summary_ids=existing_ids,
                    retained_message_ids=compiled.retained_message_ids,
                    input_hash=compiled.input_hash,
                )
                self._log(
                    "memory.compaction.completed",
                    user_id=user_id,
                    project_id=project_id,
                    session_id=session_id,
                    status="noop",
                    job_id=job.get("id"),
                )
                return {
                    "result": {
                        "status": "noop",
                        "message": "No older turns were available for Forge compaction.",
                        "compacted": False,
                    },
                    "job": job,
                    "summaries": session_summaries,
                    "candidates": [],
                    "covered_message_ids": [],
                    "retained_message_ids": compiled.retained_message_ids,
                }

            selected_ids = set(compiled.covered_message_ids)
            superseded_session = [
                summary
                for summary in session_summaries
                if regenerate
                or bool(
                    selected_ids
                    & set(_string_list(summary.get("covered_message_ids")))
                )
            ]
            session_payload = dict(compiled.session_summary_payload or {})
            if superseded_session:
                session_payload["supersedes_summary_id"] = str(
                    superseded_session[0].get("id") or ""
                )
            session_summary = self.create_summary(user_id, session_payload)
            session_summary, candidates = self._attach_compaction_candidates(
                user_id,
                summary=session_summary,
                candidate_payloads=compiled.candidate_payloads,
            )
            archived = self._archive_summaries(
                superseded_session,
                superseded_by_summary_id=str(session_summary.get("id") or ""),
            )

            summaries = [session_summary]
            if compiled.project_summary_payload:
                project_summaries = self._active_compaction_summaries(
                    user_id,
                    project_id=project_id,
                    scope="project",
                )
                project_payload = dict(compiled.project_summary_payload)
                if project_summaries:
                    project_payload["supersedes_summary_id"] = str(
                        project_summaries[0].get("id") or ""
                    )
                project_summary = self.create_summary(user_id, project_payload)
                project_summary, _project_candidates = self._attach_compaction_candidates(
                    user_id,
                    summary=project_summary,
                    candidate_payloads=[],
                )
                self._archive_summaries(
                    project_summaries,
                    superseded_by_summary_id=str(project_summary.get("id") or ""),
                )
                summaries.append(project_summary)

            summary_ids = [str(summary.get("id") or "") for summary in summaries]
            candidate_ids = [str(candidate.get("id") or "") for candidate in candidates]
            job = self._finish_compaction_job(
                job,
                status="succeeded",
                summary_ids=summary_ids,
                candidate_ids=candidate_ids,
                covered_message_ids=compiled.covered_message_ids,
                retained_message_ids=compiled.retained_message_ids,
                input_hash=compiled.input_hash,
            )
            self._log(
                "memory.compaction.completed",
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                status="succeeded",
                job_id=job.get("id"),
                summary_ids=summary_ids,
            )
            return {
                "result": {
                    "status": "compacted",
                    "message": (
                        "Compacted current session. Recent turns stay raw; "
                        "older work is now a structured summary."
                    ),
                    "detail": (
                        "Saved context notes stayed as notes. Failed tools were "
                        "not rewritten as successful results."
                    ),
                    "compacted": True,
                    "superseded_summary_ids": [
                        str(row.get("id") or "") for row in archived
                    ],
                },
                "job": job,
                "summaries": summaries,
                "candidates": candidates,
                "covered_message_ids": compiled.covered_message_ids,
                "retained_message_ids": compiled.retained_message_ids,
                "covered_note_ids": compiled.covered_note_ids,
            }
        except Exception as exc:
            job = self._finish_compaction_job(job, status="failed", error=str(exc))
            self._log(
                "memory.compaction.failed",
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                job_id=job.get("id"),
                error_type=type(exc).__name__,
            )
            raise

    def _auto_compact_if_needed(
        self,
        user_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any] | None:
        data = _json_object(payload)
        if data.get("auto_compact") is False or data.get("skip_auto_compact"):
            return None
        project_id = str(data.get("project_id") or "").strip()
        session_id = str(data.get("session_id") or "").strip()
        if not project_id or not session_id:
            return None
        threshold = self._coerce_positive_int(
            data.get("auto_compact_message_threshold"),
            DEFAULT_AUTO_COMPACT_MESSAGE_THRESHOLD,
        )
        recent_turns_to_keep = self._coerce_positive_int(
            data.get("recent_turns_to_keep"),
            DEFAULT_RECENT_TURNS_TO_KEEP,
        )
        conversation = self._ensure_session(user_id, project_id, session_id)
        messages = [
            dict(message)
            for message in list(conversation.get("messages") or [])
            if isinstance(message, dict) and str(message.get("content") or "").strip()
        ]
        if len(messages) <= threshold:
            return None
        existing = self._active_compaction_summaries(
            user_id,
            project_id=project_id,
            session_id=session_id,
            scope="session",
        )
        selection = self.compaction_compiler.select_messages(
            messages=messages,
            covered_message_ids=self._covered_summary_message_ids(existing),
            recent_turns_to_keep=recent_turns_to_keep,
        )
        if not selection.covered_message_ids:
            return None
        return self.compact(
            user_id,
            {
                "project_id": project_id,
                "session_id": session_id,
                "trigger": "auto",
                "recent_turns_to_keep": recent_turns_to_keep,
                "include_project_summary": True,
            },
        )

    def extract_candidates(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        self._ensure_project(user_id, project_id)
        session_id = str(data.get("session_id") or "").strip() or None
        messages = _object_list(data.get("messages"))
        if session_id:
            conversation = self._ensure_session(user_id, project_id, session_id)
            if not messages:
                messages = [
                    dict(message)
                    for message in list(conversation.get("messages") or [])
                    if isinstance(message, dict)
                ]
        current_user_message = str(data.get("current_user_message") or "").strip()
        if current_user_message:
            messages.append(
                {
                    "id": str(data.get("current_user_message_id") or "current-user"),
                    "role": "user",
                    "content": current_user_message,
                    "turn_id": str(data.get("turn_id") or "").strip(),
                }
            )
        assistant_message = str(data.get("assistant_message") or "").strip()
        if assistant_message or _object_list(data.get("tool_results")):
            assistant_payload = {
                "id": str(data.get("assistant_message_id") or "current-assistant"),
                "role": "assistant",
                "content": assistant_message,
                "turn_id": str(data.get("turn_id") or "").strip(),
            }
            tool_results = _object_list(data.get("tool_results"))
            if tool_results:
                assistant_payload["tool_results"] = tool_results
            messages.append(assistant_payload)
        trigger = str(data.get("trigger") or "turn_finalized").strip() or "turn_finalized"
        extracted = self.extraction_engine.generate(
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            messages=messages,
            trigger=trigger,
        )
        auto_accept = bool(data.get("auto_accept", True))
        candidates: List[Dict[str, Any]] = []
        memories: List[Dict[str, Any]] = []
        for extracted_candidate in extracted:
            candidate = self.create_candidate(
                user_id,
                extracted_candidate.to_payload(project_id),
            )
            if (
                auto_accept
                and candidate.get("status") != "rejected"
                and bool(candidate.get("should_auto_save"))
            ):
                accepted = self.accept_candidate(user_id, str(candidate.get("id") or ""))
                candidate = accepted["candidate"]
                memory = accepted.get("memory")
                if isinstance(memory, dict):
                    memories.append(memory)
            candidates.append(candidate)
        result = {
            "status": "extracted",
            "project_id": project_id,
            "session_id": session_id,
            "candidate_count": len(candidates),
            "auto_saved_count": len(memories),
            "ignored_count": max(0, len(messages) - len(extracted)),
            "message": "Memory extraction completed with conservative validation.",
        }
        self._log(
            "memory.extraction.completed",
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            candidate_count=len(candidates),
            auto_saved_count=len(memories),
        )
        return {"result": result, "candidates": candidates, "memories": memories}

    def create_candidate(
        self, user_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        data = _json_object(payload)
        project_id = _required(data.get("project_id"), "project_id")
        self._ensure_project(user_id, project_id)
        raw_content = _required(data.get("content"), "content")
        content = redact_sensitive_memory_text(raw_content)
        kind = str(data.get("kind") or "project_fact").strip()
        if kind not in DURABLE_KINDS:
            raise ValueError(f"kind must be one of: {', '.join(sorted(DURABLE_KINDS))}.")
        proposed_scope = _normalize_write_scope(data.get("proposed_scope"))
        source = _normalize_source_ref(
            data.get("source"),
            default_kind="automatic_extraction",
            user_id=user_id,
            project_id=project_id,
        )
        source_refs = _normalize_source_refs(data.get("source_refs"), fallback=source)
        privacy_payload = _json_object(data.get("privacy"))
        if not privacy_payload:
            privacy_payload = classify_memory_privacy(raw_content)
        privacy = _normalize_privacy(privacy_payload, content=raw_content)
        confidence = _clamped_float(data.get("confidence"), 0.5)
        requested_status = _normalize_status(
            data.get("status"),
            CANDIDATE_STATUSES,
            default="needs_review",
        )
        review_policy = _candidate_review_policy(
            content=raw_content,
            confidence=confidence,
            privacy=privacy,
            requested_status=requested_status,
            requested_auto_save=bool(data.get("should_auto_save", False)),
            requested_review=bool(data.get("needs_user_review", True)),
        )
        status = str(review_policy["status"])
        metadata = _json_object(data.get("metadata"))
        metadata.update(_json_object(review_policy.get("metadata")))
        tombstone = self._find_tombstone_blocker(
            user_id,
            project_id=project_id,
            content=content,
            source_refs=source_refs,
        )
        if tombstone:
            status = "rejected"
            metadata["rejection_reason"] = "tombstoned_source"
            metadata["tombstone_id"] = str(tombstone.get("id") or "")
        now = _utc_now()
        candidate = {
            "id": str(data.get("id") or uuid.uuid4().hex).strip(),
            "schema_version": CANDIDATE_SCHEMA,
            "user_id": user_id,
            "project_id": project_id,
            "content": content,
            "kind": kind,
            "proposed_scope": proposed_scope,
            "normalized_subject": str(data.get("normalized_subject") or "").strip()
            or None,
            "tags": _string_list(data.get("tags")),
            "confidence": confidence,
            "importance": _clamped_float(data.get("importance"), 0.5),
            "reason": str(data.get("reason") or "").strip(),
            "source_refs": source_refs,
            "should_auto_save": bool(review_policy["should_auto_save"])
            and not tombstone,
            "needs_user_review": bool(review_policy["needs_user_review"]),
            "privacy": privacy,
            "status": status,
            "metadata": metadata,
            "created_at": now,
            "updated_at": now,
            "reviewed_at": now if tombstone else None,
            "reviewed_by_user_id": None,
            "resulting_memory_id": None,
        }
        self._log("memory.candidate.created", user_id=user_id, project_id=project_id)
        return self.store.write_candidate(candidate)

    def list_candidates(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        status: str | None = None,
    ) -> Dict[str, Any]:
        if project_id:
            self._ensure_project(user_id, project_id)
        rows = self.store.list_candidates(user_id, project_id=project_id)
        if status:
            rows = [row for row in rows if str(row.get("status") or "") == status]
        return {"count": len(rows), "records": rows}

    def accept_candidate(self, user_id: str, candidate_id: str) -> Dict[str, Any]:
        # Hold the store lock from the "already accepted?" check to the write
        # that marks it accepted, so a double click (two threads) makes one
        # memory: the second call sees the accepted candidate and returns it.
        with self.store.locked():
            return self._accept_candidate_locked(user_id, candidate_id)

    def _accept_candidate_locked(self, user_id: str, candidate_id: str) -> Dict[str, Any]:
        candidate = self.store.read_candidate(user_id, candidate_id)
        if candidate is None or candidate.get("status") == "deleted":
            raise KeyError(f"Unknown memory candidate '{candidate_id}'")
        self._ensure_project(user_id, _required(candidate.get("project_id"), "project_id"))
        if candidate.get("status") == "rejected":
            raise ValueError("Rejected memory candidate cannot be accepted.")
        if candidate.get("status") == "accepted" and candidate.get("resulting_memory_id"):
            memory = self.store.read_durable_memory(
                user_id,
                str(candidate.get("resulting_memory_id")),
            )
            return {"candidate": candidate, "memory": memory}
        privacy = _normalize_privacy(
            candidate.get("privacy"),
            content=candidate.get("content"),
        )
        policy = _candidate_review_policy(
            content=str(candidate.get("content") or ""),
            confidence=_clamped_float(candidate.get("confidence"), 0.5),
            privacy=privacy,
            requested_status=str(candidate.get("status") or "needs_review"),
            requested_auto_save=bool(candidate.get("should_auto_save", False)),
            requested_review=bool(candidate.get("needs_user_review", True)),
        )
        if str(policy["status"]) == "rejected":
            metadata = _json_object(candidate.get("metadata"))
            metadata.update(_json_object(policy.get("metadata")))
            candidate["metadata"] = metadata
            candidate["status"] = "rejected"
            candidate["reviewed_at"] = _utc_now()
            candidate["reviewed_by_user_id"] = user_id
            candidate["updated_at"] = _utc_now()
            self.store.write_candidate(candidate)
            raise ValueError("Rejected memory candidate cannot be accepted.")
        self._ensure_not_tombstoned(
            user_id,
            project_id=str(candidate.get("project_id") or ""),
            content=candidate.get("content"),
            source_refs=_object_list(candidate.get("source_refs")),
        )
        memory = self.create_durable_memory(
            user_id,
            {
                "project_id": candidate.get("project_id"),
                "scope": candidate.get("proposed_scope"),
                "kind": candidate.get("kind"),
                "content": candidate.get("content"),
                "normalized_subject": candidate.get("normalized_subject"),
                "tags": candidate.get("tags"),
                "confidence": candidate.get("confidence"),
                "importance": candidate.get("importance"),
                "source": {
                    "kind": "automatic_extraction",
                    "user_id": user_id,
                    "project_id": candidate.get("project_id"),
                },
                "source_refs": candidate.get("source_refs"),
                "privacy": candidate.get("privacy"),
                "status": "active",
            },
        )
        candidate["status"] = "accepted"
        candidate["reviewed_at"] = _utc_now()
        candidate["reviewed_by_user_id"] = user_id
        candidate["resulting_memory_id"] = memory["id"]
        candidate["updated_at"] = _utc_now()
        self.store.write_candidate(candidate)
        self._log(
            "memory.candidate.accepted",
            user_id=user_id,
            project_id=candidate.get("project_id"),
            candidate_id=candidate_id,
            memory_id=memory.get("id"),
        )
        return {"candidate": candidate, "memory": memory}

    def reject_candidate(
        self, user_id: str, candidate_id: str, *, reason: str = ""
    ) -> Dict[str, Any]:
        candidate = self.store.read_candidate(user_id, candidate_id)
        if candidate is None or candidate.get("status") == "deleted":
            raise KeyError(f"Unknown memory candidate '{candidate_id}'")
        self._ensure_project(user_id, _required(candidate.get("project_id"), "project_id"))

        def mark_rejected(current: Dict[str, Any]) -> bool:
            if current.get("status") == "deleted":
                return False
            current["status"] = "rejected"
            current["reviewed_at"] = _utc_now()
            current["reviewed_by_user_id"] = user_id
            metadata = _json_object(current.get("metadata"))
            metadata["rejection_reason"] = str(reason or "").strip()
            current["metadata"] = metadata
            current["updated_at"] = _utc_now()
            return True

        rejected = self.store.update_candidate(user_id, candidate_id, mark_rejected)
        if rejected is None:
            raise KeyError(f"Unknown memory candidate '{candidate_id}'")
        candidate = rejected
        self._log(
            "memory.candidate.rejected",
            user_id=user_id,
            project_id=candidate.get("project_id"),
            candidate_id=candidate_id,
        )
        return {"candidate": candidate}

    def _memory_is_injectable(self, memory: Dict[str, Any]) -> bool:
        if str(memory.get("status") or "") != "active":
            return False
        if bool(memory.get("injection_disabled")):
            return False
        valid_until = _parse_time(memory.get("valid_until"))
        if valid_until and valid_until <= datetime.now(timezone.utc):
            return False
        privacy = _normalize_privacy(memory.get("privacy"), content=memory.get("content"))
        return str(privacy.get("injection_eligibility") or "") == "eligible"

    def _record_durable_usage(
        self,
        user_id: str,
        memory_ids: Iterable[Any],
    ) -> Dict[str, Dict[str, Any]]:
        now = _utc_now()
        updated: Dict[str, Dict[str, Any]] = {}
        seen: set[str] = set()
        for raw_id in memory_ids:
            memory_id = str(raw_id or "").strip()
            if not memory_id or memory_id in seen:
                continue
            seen.add(memory_id)
            memory = self.store.read_durable_memory(user_id, memory_id)
            if memory is None or not self._memory_is_injectable(memory):
                continue
            if memory.get("scope") == "project":
                self._ensure_project(
                    user_id,
                    _required(memory.get("project_id"), "project_id"),
                )

            def bump(current: Dict[str, Any]) -> bool:
                # Re-checked on the freshly read record under the store lock:
                # a memory deleted or disabled since the read above must not
                # be written back as active.
                if not self._memory_is_injectable(current):
                    return False
                try:
                    use_count = int(current.get("use_count") or 0)
                except (TypeError, ValueError):
                    use_count = 0
                current["use_count"] = use_count + 1
                current["last_used_at"] = now
                current["updated_at"] = now
                return True

            stored = self.store.update_durable_memory(user_id, memory_id, bump)
            if stored is not None:
                updated[memory_id] = stored
        if updated:
            self._log(
                "memory.durable.used",
                user_id=user_id,
                memory_ids=list(updated.keys()),
            )
        return updated

    def _active_summaries(
        self,
        user_id: str,
        *,
        project_id: str,
        session_id: str,
        include_project: bool,
    ) -> List[Dict[str, Any]]:
        rows = self.store.list_summaries(user_id, project_id=project_id)
        allowed: List[Dict[str, Any]] = []
        for row in rows:
            if str(row.get("status") or "") != "active":
                continue
            if str(row.get("scope") or "") == "session":
                if str(row.get("session_id") or "") == session_id:
                    allowed.append(row)
            elif include_project and str(row.get("scope") or "") == "project":
                allowed.append(row)
        return allowed

    def resolve(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        data = _json_object(payload)
        self._skill_lookup_scope = {
            "user_id": str(user_id or ""),
            "project_id": str(data.get("project_id") or ""),
        }
        auto_result = self._auto_compact_if_needed(user_id, data)
        bundle = self.context_builder.build(user_id, data)
        trace = _json_object(bundle.get("memory_trace"))
        updated_memories = self._record_durable_usage(
            user_id,
            _string_list(trace.get("included_durable_memory_ids")),
        )
        if updated_memories:
            merged_memories: List[Dict[str, Any]] = []
            for memory in _object_list(bundle.get("durable_memories")):
                memory_id = str(memory.get("id") or "")
                updated = updated_memories.get(memory_id)
                if updated:
                    merged = deepcopy(memory)
                    for key in ("use_count", "last_used_at", "updated_at"):
                        merged[key] = updated.get(key)
                    stored_metadata = _json_object(updated.get("metadata"))
                    stored_metadata.update(_json_object(memory.get("metadata")))
                    merged["metadata"] = stored_metadata
                    merged_memories.append(merged)
                else:
                    merged_memories.append(memory)
            bundle["durable_memories"] = merged_memories
        if auto_result:
            bundle["auto_compaction"] = auto_result
        return bundle


__all__ = [
    "MemoryService",
    "MemoryStore",
    "normalize_memory_read_scope",
]
