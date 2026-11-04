"""Conservative Forge memory extraction for Phase 6."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
import re
from typing import Any, Dict, Iterable, List


SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----", re.IGNORECASE),
    re.compile(
        r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?cookie|password)\b\s*[:=]\s*[^\s,;]+",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:sk|pk|ghp|gho|github_pat)_[A-Za-z0-9_\-]{16,}\b"),
)

TEMPORARY_MARKERS = (
    "for this answer only",
    "for this turn only",
    "just this once",
    "temporarily",
    "for now",
    "only in this response",
)

MOOD_MARKERS = (
    "i feel ",
    "i'm feeling ",
    "i am feeling ",
    "i'm sad",
    "i am sad",
    "i'm happy",
    "i am happy",
    "today i feel",
)

EXPLICIT_REMEMBER_RE = re.compile(
    r"(?:remember this|remember that|please remember|save this as memory)\s*[:\-]?\s*(?P<content>.+)",
    re.IGNORECASE,
)
CORRECTION_PREFIX_RE = re.compile(
    r"^(?:correction|correction to remember|wrong|that(?:'s| is) wrong)\s*[:\-]\s*(?P<content>.+)",
    re.IGNORECASE,
)
CORRECTION_NOT_RE = re.compile(
    r"\b(?:actually|correction)\b.+\bnot\b.+\b(?:instead|it(?:'s| is)|should be)\b",
    re.IGNORECASE,
)
FACT_PREFIX_RE = re.compile(
    r"^(?P<label>decision|project fact|constraint|project rule|workflow rule|tooling fact)\s*[:\-]\s*(?P<content>.+)",
    re.IGNORECASE,
)
USER_NAME_RE = re.compile(
    r"\b(?:my name is|call me|i am|i'm)\s+(?P<name>[A-Za-z][A-Za-z .'-]{0,60})",
    re.IGNORECASE,
)
NON_NAME_STARTS = {
    "a",
    "an",
    "also",
    "doing",
    "fine",
    "glad",
    "good",
    "great",
    "happy",
    "here",
    "not",
    "okay",
    "ok",
    "ready",
    "sure",
    "well",
    "back",
    "busy",
    "confused",
    "curious",
    "done",
    "going",
    "hungry",
    "later",
    "looking",
    "new",
    "planning",
    "really",
    "sick",
    "so",
    "sorry",
    "stuck",
    "thinking",
    "tired",
    "trying",
    "very",
    "wondering",
    "working",
}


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


def _message_id(message: Dict[str, Any], index: int) -> str:
    token = str(
        message.get("id")
        or message.get("message_id")
        or message.get("turn_id")
        or message.get("created_at")
        or ""
    ).strip()
    return token or f"message-{index}"


def _shorten(text: Any, *, limit: int = 280) -> str:
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(0, limit - 3)].rstrip() + "..."


def _clean_name_candidate(value: Any) -> str:
    token = re.split(
        r"[,.!?;]|\s+(?:and|but|because|for|when|if)\b",
        str(value or "").strip(),
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return " ".join(token.split()).strip(" .,-'")


def _looks_like_name_candidate(value: Any) -> bool:
    token = str(value or "").strip()
    if not token:
        return False
    words = [word.strip().lower() for word in token.split() if word.strip()]
    if not words or len(words) > 4:
        return False
    if words[0] in NON_NAME_STARTS:
        return False
    return any(char.isalpha() for char in token)


def has_sensitive_memory_text(text: Any) -> bool:
    return any(pattern.search(str(text or "")) for pattern in SECRET_PATTERNS)


def redact_sensitive_memory_text(text: Any) -> str:
    value = str(text or "")
    for pattern in SECRET_PATTERNS:
        value = pattern.sub("[redacted secret]", value)
    return value


def classify_memory_privacy(text: Any) -> Dict[str, Any]:
    contains_secret = has_sensitive_memory_text(text)
    return {
        "sensitivity": "secret" if contains_secret else "normal",
        "contains_secret": contains_secret,
        "contains_personal_data": False,
        "redaction_required": contains_secret,
        "injection_eligibility": "never" if contains_secret else "eligible",
        "classifier_version": "forge.memory.extraction.privacy.v1",
        "reasons": ["secret_pattern"] if contains_secret else [],
    }


def _transient_or_mood(text: str) -> bool:
    lowered = text.lower()
    if any(marker in lowered for marker in TEMPORARY_MARKERS):
        return True
    if any(marker in lowered for marker in MOOD_MARKERS):
        durable_terms = ("project", "workspace", "preference", "always", "remember")
        return not any(term in lowered for term in durable_terms)
    return False


def _source_ref(
    *,
    user_id: str,
    project_id: str,
    session_id: str | None,
    message_id: str | None = None,
    turn_id: str | None = None,
    kind: str = "automatic_extraction",
) -> Dict[str, Any]:
    ref = {
        "kind": kind,
        "user_id": user_id,
        "project_id": project_id,
    }
    if session_id:
        ref["session_id"] = session_id
    if message_id:
        ref["message_id"] = message_id
    if turn_id:
        ref["turn_id"] = turn_id
    return ref


def _kind_for_fact_label(label: str) -> str:
    normalized = label.lower().strip()
    if normalized == "decision":
        return "decision"
    if normalized == "constraint":
        return "constraint"
    if normalized == "project rule":
        return "project_rule"
    if normalized == "workflow rule":
        return "workflow_rule"
    if normalized == "tooling fact":
        return "tooling_fact"
    return "project_fact"


def _tool_status(record: Dict[str, Any]) -> str:
    raw = str(record.get("status") or record.get("outcome") or record.get("state") or "")
    raw = raw.strip().lower()
    if record.get("success") is False or record.get("ok") is False or record.get("error"):
        return "failed"
    if raw in {"failed", "failure", "error", "errored", "cancelled", "canceled", "timeout"}:
        return "failed"
    if record.get("success") is True or record.get("ok") is True:
        return "succeeded"
    if raw in {"ok", "success", "succeeded", "passed", "complete", "completed"}:
        return "succeeded"
    return "unknown"


def _tool_records(message: Dict[str, Any]) -> List[Dict[str, Any]]:
    metadata = _json_object(message.get("metadata"))
    records: List[Dict[str, Any]] = []
    for source in (message, metadata):
        for key in ("tool_results", "tool_calls", "observations", "steps"):
            records.extend(_object_list(source.get(key)))
    parts = message.get("parts")
    if isinstance(parts, list):
        records.extend(
            item
            for item in parts
            if isinstance(item, dict)
            and str(item.get("type") or "").strip().lower() in {"tool", "tool_result"}
        )
    return records


@dataclass(frozen=True)
class ExtractedMemoryCandidate:
    content: str
    kind: str
    confidence: float
    importance: float
    reason: str
    source_refs: List[Dict[str, Any]]
    proposed_scope: str = "project"
    should_auto_save: bool = False
    needs_user_review: bool = True
    privacy: Dict[str, Any] = field(default_factory=dict)
    status: str = "needs_review"
    normalized_subject: str | None = None
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_payload(self, project_id: str) -> Dict[str, Any]:
        return {
            "project_id": project_id,
            "content": self.content,
            "kind": self.kind,
            "proposed_scope": self.proposed_scope,
            "confidence": self.confidence,
            "importance": self.importance,
            "reason": self.reason,
            "source_refs": deepcopy(self.source_refs),
            "should_auto_save": self.should_auto_save,
            "needs_user_review": self.needs_user_review,
            "privacy": deepcopy(self.privacy),
            "status": self.status,
            "normalized_subject": self.normalized_subject,
            "tags": list(self.tags),
            "metadata": deepcopy(self.metadata),
        }


class ConservativeMemoryExtractionEngine:
    """Generate only high-signal memory candidates from completed turn data."""

    def generate(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str | None,
        messages: Iterable[Dict[str, Any]],
        trigger: str = "turn_finalized",
    ) -> List[ExtractedMemoryCandidate]:
        candidates: List[ExtractedMemoryCandidate] = []
        for index, message in enumerate(messages):
            if not isinstance(message, dict):
                continue
            message_id = _message_id(message, index)
            turn_id = str(message.get("turn_id") or "").strip() or None
            role = str(message.get("role") or "").strip().lower()
            text = _message_text(message)
            if role == "user":
                candidates.extend(
                    self._from_user_text(
                        user_id=user_id,
                        project_id=project_id,
                        session_id=session_id,
                        message_id=message_id,
                        turn_id=turn_id,
                        text=text,
                        trigger=trigger,
                    )
                )
            candidates.extend(
                self._from_tool_results(
                    user_id=user_id,
                    project_id=project_id,
                    session_id=session_id,
                    message_id=message_id,
                    turn_id=turn_id,
                    message=message,
                    trigger=trigger,
                )
            )
        return candidates

    def _from_user_text(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str | None,
        message_id: str,
        turn_id: str | None,
        text: str,
        trigger: str,
    ) -> List[ExtractedMemoryCandidate]:
        if not text.strip():
            return []
        source = _source_ref(
            user_id=user_id,
            project_id=project_id,
            session_id=session_id,
            message_id=message_id,
            turn_id=turn_id,
        )
        candidates: List[ExtractedMemoryCandidate] = []
        for line in [item.strip() for item in text.splitlines() if item.strip()] or [text]:
            if _transient_or_mood(line):
                continue
            name_match = USER_NAME_RE.search(line)
            if name_match:
                name = _clean_name_candidate(name_match.group("name"))
                if name and _looks_like_name_candidate(name):
                    candidates.append(
                        self._candidate(
                            content=f"User's name is {name}.",
                            kind="user_preference",
                            confidence=0.92,
                            importance=0.9,
                            reason="User explicitly provided their name.",
                            source_refs=[
                                {
                                    **source,
                                    "kind": "automatic_identity_extraction",
                                }
                            ],
                            should_auto_save=True,
                            needs_user_review=False,
                            trigger=trigger,
                            extraction_rule="explicit_user_name",
                            metadata={},
                            proposed_scope="all_projects",
                            normalized_subject="user.identity.name",
                            tags=["identity", "name"],
                        )
                    )
                    continue
            explicit = EXPLICIT_REMEMBER_RE.search(line)
            if explicit:
                content = _shorten(explicit.group("content"))
                candidates.append(
                    self._candidate(
                        content=content,
                        kind="project_fact",
                        confidence=0.9,
                        importance=0.75,
                        reason="Explicit remember phrase in user text.",
                        source_refs=[source],
                        should_auto_save=True,
                        needs_user_review=False,
                        trigger=trigger,
                        extraction_rule="explicit_remember",
                    )
                )
                continue
            correction = self._correction_content(line)
            if correction:
                candidates.append(
                    self._candidate(
                        content=correction,
                        kind="correction",
                        confidence=0.9,
                        importance=0.8,
                        reason="Explicit user correction.",
                        source_refs=[
                            {
                                **source,
                                "kind": "automatic_correction_extraction",
                            }
                        ],
                        should_auto_save=True,
                        needs_user_review=False,
                        trigger=trigger,
                        extraction_rule="explicit_correction",
                    )
                )
                continue
            fact = FACT_PREFIX_RE.match(line)
            if fact:
                content = _shorten(fact.group("content"))
                label = fact.group("label")
                candidates.append(
                    self._candidate(
                        content=content,
                        kind=_kind_for_fact_label(label),
                        confidence=0.72,
                        importance=0.6,
                        reason=f"Conservative project fact label: {label}.",
                        source_refs=[source],
                        should_auto_save=False,
                        needs_user_review=True,
                        trigger=trigger,
                        extraction_rule="labeled_project_fact",
                    )
                )
        return candidates

    def _from_tool_results(
        self,
        *,
        user_id: str,
        project_id: str,
        session_id: str | None,
        message_id: str,
        turn_id: str | None,
        message: Dict[str, Any],
        trigger: str,
    ) -> List[ExtractedMemoryCandidate]:
        candidates: List[ExtractedMemoryCandidate] = []
        for record in _tool_records(message):
            if _tool_status(record) != "succeeded":
                continue
            summary = (
                record.get("summary")
                or record.get("message")
                or record.get("output")
                or record.get("content")
                or record.get("result")
                or ""
            )
            if isinstance(summary, dict):
                summary = summary.get("summary") or summary.get("path") or ""
            summary_text = _shorten(summary, limit=180)
            if not summary_text:
                continue
            artifact_refs = _string_list(record.get("artifact_refs"))
            artifact_refs.extend(
                str(record.get(key) or "").strip()
                for key in ("file_id", "artifact_id", "path", "storage_ref")
                if str(record.get(key) or "").strip()
            )
            if not artifact_refs:
                continue
            name = str(record.get("tool_name") or record.get("name") or "tool").strip()
            content = f"{name} succeeded: {summary_text}"
            candidates.append(
                self._candidate(
                    content=content,
                    kind="tooling_fact",
                    confidence=0.68,
                    importance=0.55,
                    reason="Successful tool result with durable artifact reference.",
                    source_refs=[
                        _source_ref(
                            user_id=user_id,
                            project_id=project_id,
                            session_id=session_id,
                            message_id=message_id,
                            turn_id=turn_id,
                            kind="tool_result_extraction",
                        )
                    ],
                    should_auto_save=False,
                    needs_user_review=True,
                    trigger=trigger,
                    extraction_rule="successful_tool_artifact",
                    metadata={"artifact_refs": artifact_refs[:8], "tool_name": name},
                )
            )
        return candidates

    def _correction_content(self, line: str) -> str:
        prefixed = CORRECTION_PREFIX_RE.match(line)
        if prefixed:
            return _shorten(prefixed.group("content"))
        if CORRECTION_NOT_RE.search(line):
            return _shorten(line)
        return ""

    def _candidate(
        self,
        *,
        content: str,
        kind: str,
        confidence: float,
        importance: float,
        reason: str,
        source_refs: List[Dict[str, Any]],
        should_auto_save: bool,
        needs_user_review: bool,
        trigger: str,
        extraction_rule: str,
        metadata: Dict[str, Any] | None = None,
        proposed_scope: str = "project",
        normalized_subject: str | None = None,
        tags: List[str] | None = None,
    ) -> ExtractedMemoryCandidate:
        privacy = classify_memory_privacy(content)
        safe_content = redact_sensitive_memory_text(content)
        status = "needs_review"
        if bool(privacy.get("contains_secret")):
            status = "rejected"
            should_auto_save = False
            needs_user_review = False
        return ExtractedMemoryCandidate(
            content=safe_content,
            kind=kind,
            confidence=confidence,
            importance=importance,
            reason=reason,
            source_refs=source_refs,
            proposed_scope=proposed_scope,
            should_auto_save=should_auto_save,
            needs_user_review=needs_user_review,
            privacy=privacy,
            status=status,
            normalized_subject=normalized_subject,
            tags=list(tags or []),
            metadata={
                "trigger": trigger,
                "extraction_rule": extraction_rule,
                **_json_object(metadata),
            },
        )


__all__ = [
    "ConservativeMemoryExtractionEngine",
    "classify_memory_privacy",
    "has_sensitive_memory_text",
    "redact_sensitive_memory_text",
]
