"""Deterministic turn-intent classification for the sovereign turn loop."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Dict, Iterable, List

from system.contracts import RouteCandidateRecord
from system.kernel.intent_normalizer import IntentNormalizer


class TurnClass:
    META = "meta"
    RETRIEVAL = "retrieval"
    OPERATIONAL = "operational"
    CREATIVE = "creative"
    DESTRUCTIVE = "destructive"
    EXTERNAL = "external"


_META_PATTERNS = (
    re.compile(r"\bwho\s+are\s+you\b", re.IGNORECASE),
    re.compile(r"\bwhat\s+can\s+you\s+do\b", re.IGNORECASE),
    re.compile(
        r"\bdo\s+you\s+know\s+(?:me|my name|anything about me)\b", re.IGNORECASE
    ),
    re.compile(r"\bwhat\s+do\s+you\s+know\s+about\s+me\b", re.IGNORECASE),
    re.compile(r"\bwhat\s+do\s+you\s+remember\b", re.IGNORECASE),
    re.compile(r"^(?:hi|hello|hey|yo|sup|hola|namaste)[!. ]*$", re.IGNORECASE),
    re.compile(
        r"^(?:good\s+morning|good\s+afternoon|good\s+evening)[!. ]*$", re.IGNORECASE
    ),
)

_CREATIVE_PATTERNS = (
    re.compile(
        r"\b(generate|design|draft|sketch|mock(?:-| )?up|illustrate)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(make|create|build)\s+(?:an?|the)?\s*(image|logo|model|draft|concept|vision)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(make|create|design|draft|generate)\s+something\b", re.IGNORECASE),
    re.compile(r"\bmake\s+this\s+look\s+better\b", re.IGNORECASE),
)

_DESTRUCTIVE_PATTERNS = (
    re.compile(r"\b(delete|remove|erase|wipe|reset|destroy)\b", re.IGNORECASE),
    re.compile(r"\boverwrite\b", re.IGNORECASE),
)

# External = network / third-party systems — NOT local "make a website" work.
_EXTERNAL_PATTERNS = (
    re.compile(
        r"\b(fetch|sync|upload|download|email|slack)\b", re.IGNORECASE
    ),
    re.compile(r"\bhttps?://", re.IGNORECASE),
    re.compile(r"\bwww\.", re.IGNORECASE),
    re.compile(
        r"\b(call|hit|invoke|request)\s+(?:an?\s+)?api\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(publish|deploy|host|scrape|crawl|browse)\b", re.IGNORECASE
    ),
    re.compile(
        r"\b(send|post)\s+(?:an?\s+)?(?:email|message|request|http)\b",
        re.IGNORECASE,
    ),
)

_REVERSIBLE_CREATE_PATTERNS = (
    re.compile(
        r"\b(create|draft|write|add|implement|fix|update|refactor|improve)\b",
        re.IGNORECASE,
    ),
)

_PRONOUN_AMBIGUITY_PATTERN = re.compile(
    r"\b(this|that|it|them|those|these)\b", re.IGNORECASE
)
_FILELIKE_PATTERN = re.compile(
    r"([A-Za-z]:\\|/|\.py\b|\.ts\b|\.tsx\b|\.js\b|\.jsx\b|\.json\b|\.md\b)",
    re.IGNORECASE,
)
_DURABLE_DESTRUCTIVE_HINTS = (
    "file",
    "files",
    "folder",
    "directory",
    "project",
    "config",
    "setting",
    "history",
    "vision",
    "item",
    "agent",
    "record",
    "artifact",
    "saved",
    "archived",
)
_SCRATCH_VIEW_HINTS = ("scratch", "temporary", "temp", "ephemeral", "throwaway")
_SCRATCH_VIEW_TARGET_HINTS = ("saved view", "saved-view", "view")
_CREATE_VERBS = ("create", "make", "draft", "add")
_CLEANUP_VERBS = ("delete", "remove", "clean up", "cleanup")


def _normalize_query(query: str) -> str:
    return " ".join(str(query or "").split())


def _coerce_route_candidates(value: Any) -> List[Dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rows: List[Dict[str, Any]] = []
    for item in value:
        if isinstance(item, RouteCandidateRecord):
            rows.append(item.to_dict())
            continue
        if isinstance(item, dict):
            rows.append(dict(item))
    return rows


def _dedupe_strings(values: Iterable[Any]) -> List[str]:
    seen: set[str] = set()
    rows: List[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        rows.append(token)
    return rows


@dataclass(frozen=True)
class TurnIntent:
    raw_query: str
    normalized_query: str
    primary_class: str = TurnClass.OPERATIONAL
    matched_classes: tuple[str, ...] = field(default_factory=tuple)
    has_ambiguity: bool = False
    missing_user_facts: tuple[str, ...] = field(default_factory=tuple)
    is_reversible: bool = True
    needs_confirmation: bool = False
    wants_artifact: bool = False
    action_summary: str = ""
    first_move_hint: str = ""
    wording_tags: tuple[str, ...] = field(default_factory=tuple)
    route_candidates: tuple[Dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": "turn_intent_v1",
            "raw_query": self.raw_query,
            "normalized_query": self.normalized_query,
            "primary_class": self.primary_class,
            "matched_classes": list(self.matched_classes),
            "has_ambiguity": bool(self.has_ambiguity),
            "missing_user_facts": list(self.missing_user_facts),
            "is_reversible": bool(self.is_reversible),
            "needs_confirmation": bool(self.needs_confirmation),
            "wants_artifact": bool(self.wants_artifact),
            "action_summary": self.action_summary,
            "first_move_hint": self.first_move_hint,
            "wording_tags": list(self.wording_tags),
            "route_candidates": [dict(item) for item in self.route_candidates],
        }


class TurnIntentResolver:
    """Classify turns before the model plans a route."""

    def __init__(
        self,
        *,
        tool_manager: Any | None = None,
        intent_normalizer: IntentNormalizer | None = None,
    ) -> None:
        self.tool_manager = tool_manager
        self.intent_normalizer = intent_normalizer or IntentNormalizer()

    def bind_runtime(self, *, tool_manager: Any | None = None) -> None:
        if tool_manager is not None:
            self.tool_manager = tool_manager

    def resolve(self, query: str, *, context: Any = None) -> TurnIntent:
        cleaned = _normalize_query(query)
        lowered = cleaned.lower()

        matched_classes: List[str] = []
        wording_tags: List[str] = []

        inventory_intent = self.intent_normalizer.normalize_inventory_intent(cleaned)
        inventory_batch = self.intent_normalizer.normalize_inventory_batch(cleaned)
        if inventory_intent is not None or inventory_batch is not None:
            matched_classes.append(TurnClass.RETRIEVAL)
            wording_tags.append("inventory")

        if any(pattern.search(cleaned) for pattern in _META_PATTERNS):
            matched_classes.append(TurnClass.META)
            wording_tags.append("meta")
        if self._looks_destructive(cleaned, lowered):
            matched_classes.append(TurnClass.DESTRUCTIVE)
            wording_tags.append("destructive")
        if any(pattern.search(cleaned) for pattern in _EXTERNAL_PATTERNS):
            matched_classes.append(TurnClass.EXTERNAL)
            wording_tags.append("external")
        if any(pattern.search(cleaned) for pattern in _CREATIVE_PATTERNS):
            matched_classes.append(TurnClass.CREATIVE)
            wording_tags.append("creative")
        if not matched_classes or any(
            pattern.search(cleaned) for pattern in _REVERSIBLE_CREATE_PATTERNS
        ):
            matched_classes.append(TurnClass.OPERATIONAL)

        matched_classes = _dedupe_strings(matched_classes)
        primary_class = self._pick_primary_class(matched_classes)
        missing_user_facts = self._missing_user_facts(
            cleaned,
            primary_class=primary_class,
            context=context,
        )
        has_ambiguity = self._has_ambiguity(
            cleaned,
            primary_class=primary_class,
            context=context,
            missing_user_facts=missing_user_facts,
        )
        is_reversible = primary_class not in {
            TurnClass.DESTRUCTIVE,
            TurnClass.EXTERNAL,
        }
        needs_confirmation = primary_class in {
            TurnClass.DESTRUCTIVE,
            TurnClass.EXTERNAL,
        }
        wants_artifact = primary_class in {
            TurnClass.CREATIVE,
            TurnClass.OPERATIONAL,
        } and any(
            token in lowered
            for token in (
                "create",
                "make",
                "design",
                "draft",
                "write",
                "generate",
                "fix",
                "implement",
                "update",
            )
        )
        first_move_hint = self._first_move_hint(primary_class)
        route_candidates = tuple(
            _coerce_route_candidates(
                self._route_candidates(
                    primary_class,
                    query=cleaned,
                    context=context,
                )
            )
        )
        wording_tags.append(f"class:{primary_class}")
        if has_ambiguity:
            wording_tags.append("ambiguous")
        if missing_user_facts:
            wording_tags.append("missing_user_fact")
        if needs_confirmation:
            wording_tags.append("confirm")

        return TurnIntent(
            raw_query=str(query or ""),
            normalized_query=cleaned,
            primary_class=primary_class,
            matched_classes=tuple(matched_classes),
            has_ambiguity=bool(has_ambiguity),
            missing_user_facts=tuple(missing_user_facts),
            is_reversible=bool(is_reversible),
            needs_confirmation=bool(needs_confirmation),
            wants_artifact=bool(wants_artifact),
            action_summary=self._action_summary(cleaned, primary_class),
            first_move_hint=first_move_hint,
            wording_tags=tuple(_dedupe_strings(wording_tags)),
            route_candidates=route_candidates,
        )

    def resolve_turn_intent(self, query: str, *, context: Any = None) -> TurnIntent:
        return self.resolve(query, context=context)

    def _pick_primary_class(self, matched_classes: List[str]) -> str:
        precedence = (
            TurnClass.META,
            TurnClass.RETRIEVAL,
            TurnClass.DESTRUCTIVE,
            TurnClass.EXTERNAL,
            TurnClass.CREATIVE,
            TurnClass.OPERATIONAL,
        )
        for turn_class in precedence:
            if turn_class in matched_classes:
                return turn_class
        return TurnClass.OPERATIONAL

    def _looks_destructive(self, query: str, lowered: str) -> bool:
        if self._looks_like_reversible_saved_view_cleanup(lowered):
            return False
        if "delete" in lowered or "erase" in lowered or "wipe" in lowered:
            return True
        if "overwrite" in lowered or "destroy" in lowered:
            return True
        if "reset" in lowered and any(
            hint in lowered for hint in ("project", "workspace", "config", "settings")
        ):
            return True
        if "remove" in lowered:
            if _FILELIKE_PATTERN.search(query):
                return True
            if any(hint in lowered for hint in _DURABLE_DESTRUCTIVE_HINTS):
                return True
        return False

    def _looks_like_reversible_saved_view_cleanup(self, lowered: str) -> bool:
        return (
            any(token in lowered for token in _CREATE_VERBS)
            and any(token in lowered for token in _CLEANUP_VERBS)
            and any(token in lowered for token in _SCRATCH_VIEW_HINTS)
            and any(token in lowered for token in _SCRATCH_VIEW_TARGET_HINTS)
        )

    def _missing_user_facts(
        self,
        query: str,
        *,
        primary_class: str,
        context: Any = None,
    ) -> List[str]:
        lowered = query.lower()
        missing: List[str] = []
        attachment_paths = (
            getattr(context, "attachment_paths", []) if context is not None else []
        )
        has_attachment_anchor = bool(attachment_paths) or bool(
            _FILELIKE_PATTERN.search(query)
        )

        if primary_class == TurnClass.DESTRUCTIVE:
            if _PRONOUN_AMBIGUITY_PATTERN.search(query) and not has_attachment_anchor:
                missing.append("exact target to change")
            if (
                "delete" in lowered
                and "all" not in lowered
                and not has_attachment_anchor
                and "file" in lowered
            ):
                missing.append("which file or files")
            if "overwrite" in lowered and not has_attachment_anchor:
                missing.append("target resource to overwrite")

        if primary_class == TurnClass.EXTERNAL:
            if any(
                token in lowered for token in ("send", "post", "email", "slack")
            ) and not any(
                token in lowered for token in ("to ", "@", "http", "api", "url")
            ):
                missing.append("destination or recipient")

        if "rename" in lowered:
            if " to " not in lowered:
                missing.append("new name")
            if not has_attachment_anchor and _PRONOUN_AMBIGUITY_PATTERN.search(query):
                missing.append("target item to rename")

        return _dedupe_strings(missing)

    def _has_ambiguity(
        self,
        query: str,
        *,
        primary_class: str,
        context: Any = None,
        missing_user_facts: Iterable[str] = (),
    ) -> bool:
        lowered = query.lower()
        if list(missing_user_facts):
            return True
        if len(query.split()) <= 2 and primary_class in {
            TurnClass.OPERATIONAL,
            TurnClass.CREATIVE,
        }:
            return True
        if _PRONOUN_AMBIGUITY_PATTERN.search(query):
            attachment_paths = (
                getattr(context, "attachment_paths", []) if context is not None else []
            )
            if not attachment_paths and not _FILELIKE_PATTERN.search(query):
                return True
        return any(
            phrase in lowered
            for phrase in (
                "make it better",
                "fix it",
                "improve it",
                "handle it",
                "do it",
                "something cool",
                "something nice",
            )
        )

    def _action_summary(self, query: str, primary_class: str) -> str:
        if primary_class == TurnClass.META:
            return "Answer the human-facing question from known, inferred, and unknown context."
        if primary_class == TurnClass.RETRIEVAL:
            return "Inspect existing workspace state and answer from recorded facts."
        if primary_class == TurnClass.CREATIVE:
            return "Create a first pass artifact inside the allowed workspace envelope."
        if primary_class == TurnClass.DESTRUCTIVE:
            return "Confirm the exact destructive target before execution."
        if primary_class == TurnClass.EXTERNAL:
            return (
                "Use an external path only if it remains within the allowed boundary."
            )
        return (
            "Take the first useful reversible local step toward the requested outcome."
        )

    def _first_move_hint(self, primary_class: str) -> str:
        if primary_class == TurnClass.META:
            return "Answer directly instead of listing policy or capability menus."
        if primary_class == TurnClass.RETRIEVAL:
            return (
                "Use deterministic inventory or state tools before free-form reasoning."
            )
        if primary_class == TurnClass.CREATIVE:
            return "Produce a first pass before asking taste or style follow-ups."
        if primary_class == TurnClass.DESTRUCTIVE:
            return "Ask one focused confirmation question before any destructive step."
        if primary_class == TurnClass.EXTERNAL:
            return "Prefer a local route when it can satisfy the request without losing the outcome."
        return "Infer reasonable defaults for reversible work and continue."

    def _route_candidates(
        self,
        primary_class: str,
        *,
        query: str,
        context: Any = None,
    ) -> List[Dict[str, Any]]:
        getter = getattr(self.tool_manager, "get_route_candidates", None)
        if callable(getter):
            try:
                selected_tool_ids = getattr(context, "selected_tool_ids", None)
                capability_selection = getattr(context, "capability_selection", None)
                execution_mode = getattr(context, "execution_mode", None)
                if not execution_mode:
                    session_overrides = getattr(context, "session_overrides", None)
                    if isinstance(session_overrides, dict):
                        execution_mode = session_overrides.get("execution_mode")
                        if capability_selection is None:
                            capability_selection = session_overrides.get(
                                "capability_selection"
                            )
                return list(
                    getter(
                        turn_class=primary_class,
                        query=query,
                        selected_tool_ids=selected_tool_ids,
                        execution_mode=execution_mode,
                        capability_selection=capability_selection,
                    )
                )
            except TypeError:
                return list(getter(primary_class, query=query))
            except Exception:
                return []
        return []


__all__ = ["TurnClass", "TurnIntent", "TurnIntentResolver"]
