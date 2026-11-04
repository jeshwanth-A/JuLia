"""Forge-owned structured memory compaction compiler."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import re
from typing import Any, Dict, Iterable, List


DEFAULT_RECENT_TURNS_TO_KEEP = 4
DEFAULT_AUTO_COMPACT_MESSAGE_THRESHOLD = 24

SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE),
    re.compile(r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?cookie|password)\b\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?cookie|password)\b", re.IGNORECASE),
    re.compile(r"\b(?:sk|pk|ghp|gho|github_pat)_[A-Za-z0-9_\-]{16,}\b"),
)

PATH_PATTERN = re.compile(
    r"(?<![\w])(?:[A-Za-z]:)?[A-Za-z0-9_.\-\\/]+"
    r"\.(?:py|ts|tsx|js|jsx|json|md|yml|yaml|toml|txt|html|css|sql|sh|ps1|png|jpg|jpeg|webp|pdf|docx|xlsx)(?![\w])"
)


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


def _message_id(message: Dict[str, Any], index: int) -> str:
    token = str(
        message.get("id")
        or message.get("message_id")
        or message.get("turn_id")
        or message.get("created_at")
        or ""
    ).strip()
    return token or f"message-{index}"


def _message_text(message: Dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, list):
        parts: List[str] = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
            else:
                parts.append(str(item))
        return " ".join(part.strip() for part in parts if part.strip())
    return str(content or message.get("text") or "").strip()


def _estimate_tokens(payload: Any) -> int:
    text = json.dumps(payload, ensure_ascii=True, sort_keys=True) if isinstance(payload, dict) else str(payload or "")
    cleaned = " ".join(text.split())
    if not cleaned:
        return 0
    return max(1, len(cleaned) // 4)


def _shorten(text: Any, *, limit: int = 260) -> str:
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 3)].rstrip() + "..."


def _has_secret(text: Any) -> bool:
    return any(pattern.search(str(text or "")) for pattern in SECRET_PATTERNS)


def _redact(text: Any) -> str:
    value = str(text or "")
    for pattern in SECRET_PATTERNS:
        value = pattern.sub("[redacted secret]", value)
    return value


def _append_unique(target: List[str], value: Any, *, limit: int = 24) -> None:
    token = _shorten(_redact(value))
    if not token or token in target or len(target) >= limit:
        return
    target.append(token)


def _contains_any(text: str, tokens: Iterable[str]) -> bool:
    lowered = text.lower()
    return any(token in lowered for token in tokens)


def _line_items(text: str) -> List[str]:
    lines = [line.strip(" -\t") for line in str(text or "").splitlines()]
    if len(lines) <= 1:
        return [_shorten(text)] if str(text or "").strip() else []
    return [_shorten(line) for line in lines if line]


def _source_ref(
    *,
    user_id: str,
    project_id: str,
    session_id: str,
    message_id: str | None = None,
    turn_id: str | None = None,
) -> Dict[str, Any]:
    ref = {
        "kind": "forge_compaction",
        "user_id": user_id,
        "project_id": project_id,
        "session_id": session_id,
    }
    if message_id:
        ref["message_id"] = message_id
    if turn_id:
        ref["turn_id"] = turn_id
    return ref


@dataclass(frozen=True)
class CompactionSelection:
    covered_messages: List[Dict[str, Any]]
    retained_messages: List[Dict[str, Any]]
    covered_message_ids: List[str]
    retained_message_ids: List[str]
    covered_turn_ids: List[str]
    input_hash: str


@dataclass
class CompactionResult:
    status: str
    reason: str = ""
    session_summary_payload: Dict[str, Any] | None = None
    project_summary_payload: Dict[str, Any] | None = None
    candidate_payloads: List[Dict[str, Any]] = field(default_factory=list)
    covered_message_ids: List[str] = field(default_factory=list)
    retained_message_ids: List[str] = field(default_factory=list)
    covered_note_ids: List[str] = field(default_factory=list)
    input_hash: str = ""


class ForgeMemoryCompactionCompiler:
    """Compile old Forge session turns into structured MemorySummary payloads."""

    def select_messages(
        self,
        *,
        messages: List[Dict[str, Any]],
        covered_message_ids: Iterable[str],
        recent_turns_to_keep: int = DEFAULT_RECENT_TURNS_TO_KEEP,
        regenerate: bool = False,
    ) -> CompactionSelection:
        normalized = [
            {"index": index, "id": _message_id(message, index), "message": dict(message)}
            for index, message in enumerate(messages)
            if _message_text(message)
        ]
        retain_count = max(1, int(recent_turns_to_keep or DEFAULT_RECENT_TURNS_TO_KEEP)) * 2
        retained = normalized[-retain_count:] if normalized else []
        candidates = normalized[: max(0, len(normalized) - retain_count)]
        already_covered = {str(item).strip() for item in covered_message_ids if str(item).strip()}
        if not regenerate:
            candidates = [row for row in candidates if row["id"] not in already_covered]

        covered_messages = [dict(row["message"]) for row in candidates]
        retained_messages = [dict(row["message"]) for row in retained]
        covered_ids = [str(row["id"]) for row in candidates]
        retained_ids = [str(row["id"]) for row in retained]
        turn_ids = []
        for row in candidates:
            turn_id = str(row["message"].get("turn_id") or "").strip()
            if turn_id and turn_id not in turn_ids:
                turn_ids.append(turn_id)

        hash_payload = {
            "covered_message_ids": covered_ids,
            "retained_message_ids": retained_ids,
            "message_hashes": [
                hashlib.sha256(_message_text(row["message"]).encode("utf-8")).hexdigest()
                for row in candidates
            ],
        }
        input_hash = hashlib.sha256(
            json.dumps(hash_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return CompactionSelection(
            covered_messages=covered_messages,
            retained_messages=retained_messages,
            covered_message_ids=covered_ids,
            retained_message_ids=retained_ids,
            covered_turn_ids=turn_ids,
            input_hash=input_hash,
        )

    def compile(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str,
        messages: List[Dict[str, Any]],
        saved_context_notes: List[Dict[str, Any]],
        existing_covered_message_ids: Iterable[str],
        recent_turns_to_keep: int = DEFAULT_RECENT_TURNS_TO_KEEP,
        trigger: str = "manual",
        include_project_summary: bool = True,
        regenerate: bool = False,
    ) -> CompactionResult:
        selection = self.select_messages(
            messages=messages,
            covered_message_ids=existing_covered_message_ids,
            recent_turns_to_keep=recent_turns_to_keep,
            regenerate=regenerate,
        )
        if not selection.covered_messages:
            return CompactionResult(
                status="noop",
                reason="no_old_turns_to_compact",
                retained_message_ids=selection.retained_message_ids,
                input_hash=selection.input_hash,
            )

        covered_ids = set(selection.covered_message_ids)
        notes = [
            note
            for note in saved_context_notes
            if str(note.get("assistant_message_id") or "").strip() in covered_ids
            and str(note.get("status") or "active") == "active"
        ]
        content, candidates = self._summary_content(
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            messages=selection.covered_messages,
            saved_context_notes=notes,
        )
        raw_has_secret = any(_has_secret(_message_text(message)) for message in selection.covered_messages) or any(
            _has_secret(note.get("content")) for note in notes
        )
        source = {
            "kind": "forge_compaction",
            "user_id": user_id,
            "project_id": project_id,
            "session_id": session_id,
            "content_hash": selection.input_hash,
        }
        base_payload = {
            "project_id": project_id,
            "session_id": session_id,
            "scope": "session",
            "summary_kind": "compaction",
            "covered_turn_ids": selection.covered_turn_ids,
            "covered_message_ids": selection.covered_message_ids,
            "covered_note_ids": [str(note.get("id") or "") for note in notes if str(note.get("id") or "")],
            "content": content,
            "token_count_estimate": _estimate_tokens(content),
            "source": source,
            "privacy": self._privacy_for_content(content, raw_has_secret=raw_has_secret),
            "status": "active",
            "metadata": {
                "trigger": trigger,
                "input_hash": selection.input_hash,
                "retained_message_ids": selection.retained_message_ids,
                "recent_turns_to_keep": max(1, int(recent_turns_to_keep or DEFAULT_RECENT_TURNS_TO_KEEP)),
            },
        }
        project_payload = None
        if include_project_summary:
            project_content = deepcopy(content)
            current_state = _shorten(
                "Latest compacted session state: "
                + (str(content.get("current_state") or content.get("user_goal") or "").strip())
            )
            if current_state:
                project_content["current_state"] = current_state
            project_payload = {
                **deepcopy(base_payload),
                "session_id": None,
                "scope": "project",
                "summary_kind": "rolling_project_state",
                "content": project_content,
                "source": {**source, "session_id": session_id},
                "token_count_estimate": _estimate_tokens(project_content),
            }
        return CompactionResult(
            status="compiled",
            session_summary_payload=base_payload,
            project_summary_payload=project_payload,
            candidate_payloads=candidates,
            covered_message_ids=selection.covered_message_ids,
            retained_message_ids=selection.retained_message_ids,
            covered_note_ids=base_payload["covered_note_ids"],
            input_hash=selection.input_hash,
        )

    def _summary_content(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str,
        messages: List[Dict[str, Any]],
        saved_context_notes: List[Dict[str, Any]],
    ) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
        content = {
            "user_goal": None,
            "current_state": None,
            "decisions": [],
            "open_tasks": [],
            "constraints": [],
            "files_or_artifacts": [],
            "tool_results": [],
            "verification_status": [],
            "saved_context_notes": [],
            "mistakes_or_corrections": [],
            "unresolved_questions": [],
            "memory_candidates": [],
        }
        candidates: List[Dict[str, Any]] = []

        for index, message in enumerate(messages):
            message_id = _message_id(message, index)
            role = str(message.get("role") or "").strip().lower()
            text = _redact(_message_text(message))
            if not content["user_goal"] and role == "user":
                content["user_goal"] = _shorten(text)
            if role == "assistant" and text:
                content["current_state"] = _shorten(text)

            for line in _line_items(text):
                line_lower = line.lower()
                if _contains_any(line_lower, ("decision:", "decided", "we will", "use ", "chosen")):
                    _append_unique(content["decisions"], line)
                if _contains_any(line_lower, ("todo", "next:", "open task", "remaining", "follow up")):
                    _append_unique(content["open_tasks"], line)
                if _contains_any(line_lower, ("constraint", "must ", "must not", "do not", "don't", "never ", "required")):
                    _append_unique(content["constraints"], line)
                if _contains_any(line_lower, ("wrong", "correction", "mistake", "actually", "instead")):
                    _append_unique(content["mistakes_or_corrections"], line)
                if "?" in line or _contains_any(line_lower, ("unresolved", "unknown", "blocked")):
                    _append_unique(content["unresolved_questions"], line)

            for artifact in self._artifact_refs(message, text):
                _append_unique(content["files_or_artifacts"], artifact, limit=32)
            for result in self._tool_results(message):
                _append_unique(content["tool_results"], result, limit=32)
                if _contains_any(result.lower(), ("test", "pytest", "verify", "verification", "typecheck", "lint")):
                    _append_unique(content["verification_status"], result, limit=18)
            for candidate in self._memory_candidates(
                user_id=user_id,
                project_id=project_id,
                session_id=session_id,
                message_id=message_id,
                message=message,
                text=text,
            ):
                candidates.append(candidate)

        for note in sorted(
            saved_context_notes,
            key=lambda row: (
                str(row.get("assistant_message_id") or ""),
                int(row.get("order_index") or 0),
                str(row.get("created_at") or ""),
                str(row.get("id") or ""),
            ),
        ):
            note_text = _redact(note.get("content"))
            _append_unique(content["saved_context_notes"], note_text, limit=64)

        if not content["current_state"]:
            for message in reversed(messages):
                text = _redact(_message_text(message))
                if text:
                    content["current_state"] = _shorten(text)
                    break
        return content, candidates

    def _tool_results(self, message: Dict[str, Any]) -> List[str]:
        records: List[Dict[str, Any]] = []
        metadata = _json_object(message.get("metadata"))
        for key in ("tool_results", "tool_calls", "observations", "steps"):
            records.extend(_object_list(message.get(key)))
            records.extend(_object_list(metadata.get(key)))
        parts = message.get("parts")
        if isinstance(parts, list):
            records.extend(item for item in parts if isinstance(item, dict) and str(item.get("type") or "").lower() in {"tool", "tool_result"})

        results: List[str] = []
        for record in records:
            name = str(
                record.get("tool_name")
                or record.get("name")
                or record.get("id")
                or record.get("tool")
                or "tool"
            ).strip()
            status = self._tool_status(record)
            summary = (
                record.get("summary")
                or record.get("message")
                or record.get("error")
                or record.get("output")
                or record.get("content")
                or record.get("result")
                or ""
            )
            if isinstance(summary, dict):
                summary = summary.get("summary") or summary.get("error") or json.dumps(summary, sort_keys=True)
            results.append(f"{name}: {status}" + (f" - {_shorten(_redact(summary), limit=180)}" if summary else ""))
        return results

    def _tool_status(self, record: Dict[str, Any]) -> str:
        raw = str(record.get("status") or record.get("outcome") or record.get("state") or "").strip().lower()
        if record.get("success") is False or record.get("ok") is False or record.get("error"):
            return "failed"
        if raw in {"failed", "failure", "error", "errored", "cancelled", "canceled", "timeout"}:
            return "failed"
        if record.get("success") is True or record.get("ok") is True or raw in {"ok", "success", "succeeded", "passed", "complete", "completed"}:
            return "succeeded"
        return "unknown"

    def _artifact_refs(self, message: Dict[str, Any], text: str) -> List[str]:
        refs: List[str] = []
        refs.extend(PATH_PATTERN.findall(text))
        metadata = _json_object(message.get("metadata"))
        for source in (message, metadata):
            for key in ("file_id", "artifact_id", "path", "file_path", "storage_ref", "record_ref"):
                value = source.get(key)
                if isinstance(value, str) and value.strip():
                    refs.append(value.strip())
            for key in ("files", "artifacts", "record_refs"):
                for item in source.get(key) if isinstance(source.get(key), list) else []:
                    if isinstance(item, str):
                        refs.append(item)
                    elif isinstance(item, dict):
                        refs.append(str(item.get("id") or item.get("path") or item.get("storage_ref") or "").strip())
        return [ref for ref in refs if ref]

    def _memory_candidates(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str,
        message_id: str,
        message: Dict[str, Any],
        text: str,
    ) -> List[Dict[str, Any]]:
        if _has_secret(text):
            return []
        matches = re.findall(
            r"(?:remember this|remember that|please remember|save this as memory)\s*[:\-]?\s*(.{12,220})",
            text,
            flags=re.IGNORECASE,
        )
        candidates: List[Dict[str, Any]] = []
        for match in matches[:3]:
            content = _shorten(match, limit=220)
            if not content:
                continue
            candidates.append(
                {
                    "project_id": project_id,
                    "content": content,
                    "kind": "project_fact",
                    "proposed_scope": "project",
                    "confidence": 0.65,
                    "importance": 0.5,
                    "reason": "Compaction found an explicit remember-like statement; review before durable save.",
                    "source_refs": [
                        _source_ref(
                            user_id=user_id,
                            project_id=project_id,
                            session_id=session_id,
                            message_id=message_id,
                            turn_id=str(message.get("turn_id") or "").strip() or None,
                        )
                    ],
                    "should_auto_save": False,
                    "needs_user_review": True,
                    "status": "needs_review",
                }
            )
        return candidates

    def _privacy_for_content(self, content: Dict[str, Any], *, raw_has_secret: bool = False) -> Dict[str, Any]:
        text = json.dumps(content, ensure_ascii=True, sort_keys=True)
        contains_secret = raw_has_secret or _has_secret(text)
        return {
            "sensitivity": "secret" if contains_secret else "normal",
            "contains_secret": contains_secret,
            "contains_personal_data": False,
            "redaction_required": contains_secret,
            "injection_eligibility": "never" if contains_secret else "eligible",
            "classifier_version": "forge.memory.compaction.privacy.v1",
            "reasons": ["secret_pattern"] if contains_secret else [],
        }
