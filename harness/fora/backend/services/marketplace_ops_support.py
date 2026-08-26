"""Shared audit and notification helpers for marketplace operations."""

from __future__ import annotations

from typing import Any, Dict

from harness.fora.backend.services.persistence_service import PersistenceService


class MarketplaceOperationsRecorder:
    def __init__(self) -> None:
        self.persistence = PersistenceService()

    def audit_action(
        self,
        *,
        actor_user_id: str,
        actor_role: str,
        action_type: str,
        target_type: str,
        target_id: str,
        reason: str = "",
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self.persistence.append_marketplace_audit_event(
            {
                "actor_user_id": str(actor_user_id).strip(),
                "actor_role": str(actor_role).strip().lower() or "system",
                "action_type": str(action_type).strip().lower(),
                "target_type": str(target_type).strip().lower(),
                "target_id": str(target_id).strip(),
                "reason": str(reason).strip(),
                "metadata": dict(metadata or {}),
            }
        )

    def notify(
        self,
        *,
        audience_type: str,
        audience_id: str = "",
        event_type: str,
        title: str,
        body: str,
        severity: str = "info",
        related_type: str = "",
        related_id: str = "",
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self.persistence.append_marketplace_notification_event(
            {
                "audience_type": str(audience_type).strip().lower() or "user",
                "audience_id": str(audience_id).strip(),
                "event_type": str(event_type).strip().lower(),
                "title": str(title).strip(),
                "body": str(body).strip(),
                "severity": str(severity).strip().lower() or "info",
                "related_type": str(related_type).strip().lower(),
                "related_id": str(related_id).strip(),
                "metadata": dict(metadata or {}),
            }
        )

    def notify_admins(
        self,
        *,
        event_type: str,
        title: str,
        body: str,
        severity: str = "info",
        related_type: str = "",
        related_id: str = "",
        metadata: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        return self.notify(
            audience_type="admin",
            event_type=event_type,
            title=title,
            body=body,
            severity=severity,
            related_type=related_type,
            related_id=related_id,
            metadata=metadata,
        )
