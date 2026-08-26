"""Map letter ask_human items to a forge_irb_v2 canvas."""

from __future__ import annotations

from typing import Any, Dict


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
        return {
            "schema": "forge_irb_v2",
            "irb_id": item.get("irb_id") or f"irb.letter.{sequence:02d}",
            "project_id": project_id,
            "session_id": session_id,
            "sequence": sequence,
            "session_index": sequence,
            "mode": "i_choose" if item.get("mode") == "i_choose" else "forge_chooses",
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
                    "options": item.get("options")
                    or [{"option_id": "continue", "label": "Continue", "value": "continue"}],
                },
            ],
            "actions": item.get("actions")
            or [{"action_id": "continue", "action_type": "continue", "label": "Continue"}],
            "state": item.get("state") or {},
            "recommended_state": {},
            "resources": item.get("resources") or [],
        }
    return None
