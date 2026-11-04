"""Marketplace moderation, audit, and operations persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


def _normalized_created_at(value: Any) -> str:
    token = str(value or "").strip()
    if not token:
        return _utc_now()
    try:
        parsed = datetime.fromisoformat(token.replace("Z", "+00:00"))
    except ValueError:
        return _utc_now()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


class MarketplaceOpsStore(StoreBase):
    def append_marketplace_audit_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        row = {
            **_json_object(payload),
            "id": f"audit-{uuid.uuid4().hex[:12]}",
            "created_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_AUDIT_EVENTS[row["id"]] = deepcopy(row)
                _persist_local_state()
                return deepcopy(row)
        return deepcopy(row)

    def list_marketplace_audit_events(
        self,
        *,
        limit: int = 50,
        actor_user_id: str | None = None,
        action_type: str | None = None,
    ) -> List[Dict[str, Any]]:
        count = max(1, int(limit or 50))
        rows: List[Dict[str, Any]] = []
        expected_actor = str(actor_user_id or "").strip()
        expected_action = str(action_type or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(item) for item in _LOCAL_MARKETPLACE_AUDIT_EVENTS.values()
                ]
        if expected_actor:
            rows = [
                row
                for row in rows
                if str(row.get("actor_user_id", "")).strip() == expected_actor
            ]
        if expected_action:
            rows = [
                row
                for row in rows
                if str(row.get("action_type", "")).strip().lower() == expected_action
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[:count]

    def append_marketplace_notification_event(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        row = {
            **_json_object(payload),
            "id": f"notif-{uuid.uuid4().hex[:12]}",
            "created_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS[row["id"]] = deepcopy(row)
                _persist_local_state()
                return deepcopy(row)
        return deepcopy(row)

    def list_marketplace_notification_events(
        self,
        *,
        audience_type: str = "",
        audience_id: str = "",
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        count = max(1, int(limit or 50))
        rows: List[Dict[str, Any]] = []
        expected_audience_type = str(audience_type).strip().lower()
        expected_audience_id = str(audience_id).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(item)
                    for item in _LOCAL_MARKETPLACE_NOTIFICATION_EVENTS.values()
                ]
        if expected_audience_type:
            rows = [
                row
                for row in rows
                if str(row.get("audience_type", "")).strip().lower()
                == expected_audience_type
            ]
        if expected_audience_id:
            rows = [
                row
                for row in rows
                if str(row.get("audience_id", "")).strip() == expected_audience_id
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[:count]

    def upsert_refund_case(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        with _LOCAL_LOCK:
            case_id = str(changes.get("id", "")).strip()
            if case_id:
                existing = deepcopy(_LOCAL_REFUND_CASES.get(case_id, {}))
            else:
                existing = next(
                    (
                        row
                        for row in _LOCAL_REFUND_CASES.values()
                        if str(row.get("order_id", "")).strip() == order_token
                    ),
                    {},
                )
            amount_value = changes.get(
                "refund_amount_cents", existing.get("refund_amount_cents", 0)
            ) or 0
            try:
                amount_cents = int(amount_value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("refund_amount_cents must be a non-negative integer") from exc
            if amount_cents < 0 or (
                isinstance(amount_value, float) and not amount_value.is_integer()
            ):
                raise ValueError("refund_amount_cents must be a non-negative integer")
            payload = {
                "id": str(changes.get("id", existing.get("id", ""))).strip()
                or f"refund-{uuid.uuid4().hex[:12]}",
                "order_id": order_token,
                "status": str(changes.get("status", existing.get("status", "requested")))
                .strip()
                .lower()
                or "requested",
                "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
                "refund_amount_cents": amount_cents,
                "resolved_at": str(
                    changes.get("resolved_at", existing.get("resolved_at", ""))
                ).strip(),
                "created_at": _normalized_created_at(
                    changes.get("created_at", existing.get("created_at", ""))
                ),
                "updated_at": _utc_now(),
            }
            if self._client is None:
                _LOCAL_REFUND_CASES[payload["id"]] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def list_refund_cases(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_REFUND_CASES.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def upsert_dispute_case(
        self,
        order_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        order_token = str(order_id).strip()
        with _LOCAL_LOCK:
            case_id = str(changes.get("id", "")).strip()
            stripe_dispute_id = str(changes.get("stripe_dispute_id", "")).strip()
            if case_id or stripe_dispute_id:
                existing = next(
                    (
                        row
                        for row in _LOCAL_DISPUTE_CASES.values()
                        if (case_id and str(row.get("id", "")).strip() == case_id)
                        or (
                            stripe_dispute_id
                            and str(row.get("stripe_dispute_id", "")).strip()
                            == stripe_dispute_id
                        )
                    ),
                    {},
                )
            else:
                existing = next(
                    (
                        row
                        for row in _LOCAL_DISPUTE_CASES.values()
                        if str(row.get("order_id", "")).strip() == order_token
                    ),
                    {},
                )
            payload = {
                "id": str(changes.get("id", existing.get("id", ""))).strip()
                or f"dispute-{uuid.uuid4().hex[:12]}",
                "order_id": order_token,
                "stripe_dispute_id": str(
                    changes.get("stripe_dispute_id", existing.get("stripe_dispute_id", ""))
                ).strip(),
                "status": str(changes.get("status", existing.get("status", "open")))
                .strip()
                .lower()
                or "open",
                "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
                "evidence": _json_object(
                    changes.get("evidence", existing.get("evidence", {}))
                ),
                "resolved_at": str(
                    changes.get("resolved_at", existing.get("resolved_at", ""))
                ).strip(),
                "created_at": _normalized_created_at(
                    changes.get("created_at", existing.get("created_at", ""))
                ),
                "updated_at": _utc_now(),
            }
            if self._client is None:
                _LOCAL_DISPUTE_CASES[payload["id"]] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def list_dispute_cases(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_DISPUTE_CASES.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def list_review_reports(
        self,
        *,
        status: str | None = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_REVIEW_REPORTS.values()]
        else:
            rows = []
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def upsert_review_report(
        self,
        report_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(report_id).strip()
        if not token:
            raise ValueError("report_id is required.")
        with _LOCAL_LOCK:
            existing = deepcopy(_LOCAL_REVIEW_REPORTS.get(token, {}))
            payload = {
                "id": token,
                "review_id": str(
                    changes.get("review_id", existing.get("review_id", ""))
                ).strip(),
                "reporter_user_id": str(
                    changes.get("reporter_user_id", existing.get("reporter_user_id", ""))
                ).strip(),
                "reason": str(changes.get("reason", existing.get("reason", ""))).strip(),
                "status": str(changes.get("status", existing.get("status", "open")))
                .strip()
                .lower()
                or "open",
                "resolution_reason": str(
                    changes.get("resolution_reason", existing.get("resolution_reason", ""))
                ).strip(),
                "created_at": _normalized_created_at(
                    changes.get("created_at", existing.get("created_at", ""))
                ),
                "updated_at": _utc_now(),
            }
            if self._client is None:
                _LOCAL_REVIEW_REPORTS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        return payload

    def upsert_finance_reconciliation_run(
        self,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        record = {
            "id": str(payload.get("id", "")).strip()
            or f"recon-{uuid.uuid4().hex[:12]}",
            "status": str(payload.get("status", "passed")).strip().lower() or "passed",
            "summary": _json_object(payload.get("summary")),
            "created_at": str(payload.get("created_at", "")).strip() or _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_FINANCE_RECONCILIATION_RUNS[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)
        return record

    def list_finance_reconciliation_runs(
        self,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row) for row in _LOCAL_FINANCE_RECONCILIATION_RUNS.values()
                ]
        else:
            rows = []
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]
