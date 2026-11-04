"""Marketplace listings, submissions, and reviews persistence store."""

from __future__ import annotations

# ruff: noqa: F405 - split store intentionally imports shared helper surface.

from harness.fora.backend.services.stores._base import *  # noqa: F401,F403


class MarketplaceListingsStore(StoreBase):
    def list_plugin_marketplace(self) -> List[Dict[str, Any]]:
        if self._client is None:
            with _LOCAL_LOCK:
                rows = list(_LOCAL_PLUGIN_MARKETPLACE.values())
                return [deepcopy(_normalize_marketplace_item(row)) for row in rows]

        try:
            response = self._client.table("plugin_marketplace").select("*").execute()
        except Exception as exc:
            raise RuntimeError(
                f"Failed to list plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        return [_normalize_marketplace_item(row) for row in rows]

    def get_plugin_marketplace_item(self, plugin_id: str) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PLUGIN_MARKETPLACE.get(token)
                if isinstance(row, dict):
                    return deepcopy(_normalize_marketplace_item(row))
                return _normalize_marketplace_item({"plugin_id": token})

        try:
            response = (
                self._client.table("plugin_marketplace")
                .select("*")
                .eq("plugin_id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to fetch plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _normalize_marketplace_item(rows[0])
        return _normalize_marketplace_item({"plugin_id": token})

    def upsert_plugin_marketplace_item(
        self, plugin_id: str, metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        token = str(plugin_id).strip()
        if not token:
            raise ValueError("plugin_id is required.")

        payload = _normalize_marketplace_item(
            {"plugin_id": token, **(metadata if isinstance(metadata, dict) else {})}
        )

        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PLUGIN_MARKETPLACE[token] = payload
                _persist_local_state()
                return deepcopy(payload)

        try:
            response = (
                self._client.table("plugin_marketplace")
                .upsert(payload, on_conflict="plugin_id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to upsert plugin marketplace metadata: {exc}"
            ) from exc

        rows = response.data or []
        if rows:
            return _normalize_marketplace_item(rows[0])
        return payload

    def upsert_package_submission(
        self,
        plugin_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        plugin_token = str(plugin_id).strip()
        if not plugin_token:
            raise ValueError("plugin_id is required.")
        existing = None
        requested_id = str(payload.get("id", "")).strip()
        if self._client is None:
            with _LOCAL_LOCK:
                if requested_id:
                    existing = _LOCAL_PACKAGE_SUBMISSIONS.get(requested_id)
                if existing is None and not requested_id:
                    existing = next(
                        (
                            row
                            for row in _LOCAL_PACKAGE_SUBMISSIONS.values()
                            if str(row.get("plugin_id", "")).strip() == plugin_token
                            and str(row.get("status", "")).strip().lower()
                            in {
                                "draft",
                                "submitted",
                                "under_review",
                                "needs_changes",
                                "rejected",
                                "published",
                            }
                        ),
                        None,
                    )
        record = {
            "id": requested_id
            or str((existing or {}).get("id", "")).strip()
            or f"submission-{uuid.uuid4().hex[:12]}",
            "plugin_id": plugin_token,
            "seller_user_id": str(
                payload.get(
                    "seller_user_id", (existing or {}).get("seller_user_id", "")
                )
            ).strip(),
            "status": str(
                payload.get("status", (existing or {}).get("status", "draft"))
            )
            .strip()
            .lower()
            or "draft",
            "appeal_state": str(
                payload.get("appeal_state", (existing or {}).get("appeal_state", ""))
            )
            .strip()
            .lower(),
            "submitted_at": str(
                payload.get("submitted_at", (existing or {}).get("submitted_at", ""))
            ).strip(),
            "reviewed_at": str(
                payload.get("reviewed_at", (existing or {}).get("reviewed_at", ""))
            ).strip(),
            "reason": str(
                payload.get("reason", (existing or {}).get("reason", ""))
            ).strip(),
            "decisions": [
                _json_object(item)
                for item in (
                    payload.get("decisions")
                    if isinstance(payload.get("decisions"), list)
                    else (existing or {}).get("decisions", [])
                )
            ],
            "created_at": str(
                payload.get("created_at", (existing or {}).get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_PACKAGE_SUBMISSIONS[record["id"]] = deepcopy(record)
                _persist_local_state()
                return deepcopy(record)
        try:
            response = (
                self._client.table("package_submissions")
                .upsert(record, on_conflict="id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to upsert package submission: {exc}"
            ) from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return record

    def get_package_submission(self, submission_id: str) -> Dict[str, Any]:
        token = str(submission_id).strip()
        if not token:
            raise ValueError("submission_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_PACKAGE_SUBMISSIONS.get(token)
                if row is None:
                    raise KeyError(f"Unknown submission '{token}'")
                return deepcopy(row)
        try:
            response = (
                self._client.table("package_submissions")
                .select("*")
                .eq("id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(
                f"Failed to fetch package submission: {exc}"
            ) from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        raise KeyError(f"Unknown submission '{token}'")

    def list_package_submissions(
        self,
        *,
        limit: int = 50,
        plugin_id: str | None = None,
        seller_user_id: str | None = None,
        status: str | None = None,
    ) -> List[Dict[str, Any]]:
        expected_plugin = str(plugin_id or "").strip()
        expected_seller = str(seller_user_id or "").strip()
        expected_status = str(status or "").strip().lower()
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [deepcopy(row) for row in _LOCAL_PACKAGE_SUBMISSIONS.values()]
        else:
            try:
                response = self._client.table("package_submissions").select("*").execute()
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to list package submissions: {exc}"
                ) from exc
            rows = [_json_object(row) for row in (response.data or [])]
        if expected_plugin:
            rows = [
                row
                for row in rows
                if str(row.get("plugin_id", "")).strip() == expected_plugin
            ]
        if expected_seller:
            rows = [
                row
                for row in rows
                if str(row.get("seller_user_id", "")).strip() == expected_seller
            ]
        if expected_status:
            rows = [
                row
                for row in rows
                if str(row.get("status", "")).strip().lower() == expected_status
            ]
        rows.sort(key=lambda row: str(row.get("updated_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def list_marketplace_reviews(
        self,
        plugin_id: str,
        *,
        include_hidden: bool = False,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        plugin_token = str(plugin_id).strip()
        if not plugin_token:
            raise ValueError("plugin_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                rows = [
                    deepcopy(row)
                    for row in _LOCAL_MARKETPLACE_REVIEWS.values()
                    if str(row.get("plugin_id", "")).strip() == plugin_token
                ]
        else:
            try:
                response = (
                    self._client.table("marketplace_reviews")
                    .select("*")
                    .eq("plugin_id", plugin_token)
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(
                    f"Failed to list marketplace reviews: {exc}"
                ) from exc
            rows = [_json_object(row) for row in (response.data or [])]
        if not include_hidden:
            rows = [
                row
                for row in rows
                if str(row.get("moderation_state", "")).strip().lower() != "hidden"
            ]
        rows.sort(key=lambda row: str(row.get("created_at", "")), reverse=True)
        return rows[: max(1, int(limit or 50))]

    def get_marketplace_review(self, review_id: str) -> Dict[str, Any]:
        token = str(review_id).strip()
        if not token:
            raise ValueError("review_id is required.")
        if self._client is None:
            with _LOCAL_LOCK:
                row = _LOCAL_MARKETPLACE_REVIEWS.get(token)
                if row is None:
                    raise KeyError(f"Unknown review '{token}'")
                return deepcopy(row)
        try:
            response = (
                self._client.table("marketplace_reviews")
                .select("*")
                .eq("id", token)
                .limit(1)
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch marketplace review: {exc}") from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        raise KeyError(f"Unknown review '{token}'")

    def upsert_marketplace_review(
        self,
        review_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        token = str(review_id).strip()
        if not token:
            raise ValueError("review_id is required.")
        existing = {}
        if self._client is None:
            with _LOCAL_LOCK:
                existing = deepcopy(_LOCAL_MARKETPLACE_REVIEWS.get(token, {}))
        else:
            try:
                found = (
                    self._client.table("marketplace_reviews")
                    .select("*")
                    .eq("id", token)
                    .limit(1)
                    .execute()
                )
            except Exception as exc:
                raise RuntimeError(f"Failed to fetch marketplace review: {exc}") from exc
            found_rows = found.data or []
            if found_rows:
                existing = _json_object(found_rows[0])
        payload = {
            "id": token,
            "plugin_id": str(
                changes.get("plugin_id", existing.get("plugin_id", ""))
            ).strip(),
            "order_id": str(
                changes.get("order_id", existing.get("order_id", ""))
            ).strip(),
            "buyer_user_id": str(
                changes.get("buyer_user_id", existing.get("buyer_user_id", ""))
            ).strip(),
            "rating": max(
                1, min(5, int(changes.get("rating", existing.get("rating", 5)) or 5))
            ),
            "title": str(changes.get("title", existing.get("title", ""))).strip(),
            "body": str(changes.get("body", existing.get("body", ""))).strip(),
            "moderation_state": str(
                changes.get(
                    "moderation_state", existing.get("moderation_state", "visible")
                )
            )
            .strip()
            .lower()
            or "visible",
            "created_at": str(
                changes.get("created_at", existing.get("created_at", ""))
            ).strip()
            or _utc_now(),
            "updated_at": _utc_now(),
        }
        if self._client is None:
            with _LOCAL_LOCK:
                _LOCAL_MARKETPLACE_REVIEWS[token] = deepcopy(payload)
                _persist_local_state()
                return deepcopy(payload)
        try:
            response = (
                self._client.table("marketplace_reviews")
                .upsert(payload, on_conflict="id")
                .execute()
            )
        except Exception as exc:
            raise RuntimeError(f"Failed to upsert marketplace review: {exc}") from exc
        rows = response.data or []
        if rows:
            return _json_object(rows[0])
        return payload
