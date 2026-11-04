"""Map letter ask_human items to a forge_irb_v2 canvas, and its answer back to words."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Mapping


def _slug(value: str, index: int) -> str:
    token = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")[:40]
    return token or f"option-{index + 1}"


def irb_options(raw: Any) -> List[Dict[str, Any]]:
    """Agent options (strings or objects) as the option rows the IRB renders.

    The UI drops anything that is not an object, so a model's plain
    ``["Python", "Rust"]`` used to arrive as a form with no choices.
    """
    rows: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw if isinstance(raw, list) else []):
        if isinstance(item, Mapping):
            label = str(item.get("label") or item.get("text") or item.get("title") or "").strip()
            value = str(item.get("value") or item.get("option_id") or item.get("id") or label).strip()
            label = label or value
            row = {k: v for k, v in item.items() if k not in {"text", "title", "id"}}
        elif isinstance(item, (str, int, float)) and not isinstance(item, bool):
            label = value = str(item).strip()
            row = {}
        else:
            continue
        if not label:
            continue
        option_id = str(row.get("option_id") or _slug(value, index))
        while option_id in seen:
            option_id = f"{option_id}-{index + 1}"
        seen.add(option_id)
        row.update({"option_id": option_id, "label": label, "value": value or label})
        rows.append(row)
    return rows


def canvas_from_letter_ask(
    ask: Dict[str, Any] | None,
    *,
    session_id: str,
    project_id: str,
    sequence: int,
) -> Dict[str, Any] | None:
    payload = dict(ask or {})
    for item in list(payload.get("asks") or []):
        if not isinstance(item, dict):
            continue
        if str(item.get("kind") or "") != "ask_human":
            continue
        embedded = item.get("irb")
        if isinstance(embedded, dict) and str(embedded.get("schema") or "") == "forge_irb_v2":
            canvas = dict(embedded)
            canvas["session_id"] = session_id
            canvas["project_id"] = project_id
            canvas["sequence"] = sequence
            canvas["session_index"] = sequence
            canvas.setdefault("status", "waiting")
            return canvas
        prompt = str(item.get("prompt") or item.get("text") or "")
        options = irb_options(item.get("options")) or [
            {"option_id": "continue", "label": "Continue", "value": "continue"}
        ]
        return {
            "schema": "forge_irb_v2",
            "irb_id": item.get("irb_id") or f"irb.letter.{sequence:02d}",
            "project_id": project_id,
            "session_id": session_id,
            "sequence": sequence,
            "session_index": sequence,
            # The agent asked the human: the human decides.
            "mode": "forge_chooses" if item.get("mode") == "forge_chooses" else "i_choose",
            "status": "waiting",
            "title": item.get("title") or "Question",
            "summary": prompt,
            "blocks": item.get("blocks")
            or [
                {"block_id": "prompt", "block_type": "text", "text": prompt},
                {
                    "block_id": "choice",
                    "block_type": "choose",
                    "prompt": prompt,
                    "options": options,
                },
            ],
            "actions": item.get("actions")
            or [{"action_id": "continue", "action_type": "continue", "label": "Continue"}],
            "state": item.get("state") or {},
            "recommended_state": {},
            "resources": item.get("resources") or [],
        }
    return None


def options_as_text(raw: Any) -> str:
    """Simple surface (IRB off): the choices as a short list under the question."""
    return "\n".join(f"- {row['label']}" for row in irb_options(raw))


_BARE_ANSWERS = {"", "answered", "continue", "submit", "submit edit", "ok"}


def answer_text_from_irb(
    canvas: Mapping[str, Any] | None,
    state: Mapping[str, Any] | None,
    text: str = "",
) -> str:
    """What the human answered, in words the top node can read.

    The UI sends the button label ("Continue") as the text and the real pick
    only in ``state.choices``; Forge reads the text, so the pick was lost.
    """
    said = str(text or "").strip()
    board = dict(canvas or {})
    picked = dict((state or {}).get("choices") or {}) if isinstance(state, Mapping) else {}
    labels: Dict[str, Dict[str, str]] = {}
    for block in list(board.get("blocks") or []):
        if not isinstance(block, Mapping):
            continue
        key = str(block.get("state_key") or block.get("block_id") or "")
        leaf = key.split(".", 1)[1] if key.startswith("choices.") else key
        names = {str(row["value"]): str(row["label"]) for row in irb_options(block.get("options"))}
        for token in {key, leaf, str(block.get("block_id") or "")} - {""}:
            labels[token] = names
    lines: List[str] = []
    for key, value in picked.items():
        values = value if isinstance(value, list) else [value]
        names = labels.get(str(key), {})
        shown = [names.get(str(item), str(item)) for item in values if str(item).strip()]
        if shown:
            lines.append(", ".join(shown))
    configuration = dict((state or {}).get("configuration") or {}) if isinstance(state, Mapping) else {}
    for key, value in configuration.items():
        if str(value).strip():
            lines.append(f"{key}: {value if isinstance(value, str) else json.dumps(value)}")
    picks = "; ".join(lines)
    if not picks:
        return said or "answered"
    if said.lower() in _BARE_ANSWERS or said == picks:
        return picks
    if picks in said:
        return said
    return f"{said}\n\n(Picked: {picks})"
