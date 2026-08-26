"""Seller console and admin backoffice operational services."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from harness.fora.backend.services.billing_service import BillingService
from harness.fora.backend.services.marketplace_account_service import MarketplaceAccountService
from harness.fora.backend.services.marketplace_ops_support import MarketplaceOperationsRecorder
from harness.fora.backend.services.persistence_service import PersistenceService, _shadow_listing_id
from harness.fora.backend.services.plugin_service import PackageService


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _paginate(items: List[Dict[str, Any]], *, page: int, per_page: int) -> Dict[str, Any]:
    page_value = max(1, int(page or 1))
    per_page_value = max(1, min(100, int(per_page or 20)))
    start = (page_value - 1) * per_page_value
    end = start + per_page_value
    return {
        "page": page_value,
        "per_page": per_page_value,
        "total": len(items),
        "items": items[start:end],
    }


class SellerConsoleService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()
        self.package_service = PackageService()
        self.billing_service = BillingService()
        self.account_service = MarketplaceAccountService()

    def _seller_profile(self, user_id: str) -> Dict[str, Any]:
        account_profile = self.account_service.get_profile(user_id)
        return self.persistence.upsert_seller_profile(
            user_id,
            {
                "display_name": str(account_profile.get("display_name", "")).strip()
                or str(user_id).strip(),
            },
        )

    def _seller_id(self, user_id: str) -> str:
        seller = self._seller_profile(user_id)
        seller_id = str(seller.get("id", "")).strip()
        if not seller_id:
            raise ValueError("Seller profile is not ready.")
        return seller_id

    def _seller_orders(self, user_id: str) -> List[Dict[str, Any]]:
        return [
            row
            for row in self.persistence.list_marketplace_orders(limit=500)
            if str(row.get("seller_user_id", "")).strip() == str(user_id).strip()
        ]

    def get_seller_profile(self, user_id: str) -> Dict[str, Any]:
        seller = self._seller_profile(user_id)
        onboarding = self.billing_service.get_seller_onboarding(user_id)
        notifications = self.persistence.list_marketplace_notification_events(
            audience_type="seller",
            audience_id=user_id,
            limit=20,
        )
        stripe_account = (
            dict(onboarding.get("stripe_account", {}))
            if isinstance(onboarding.get("stripe_account", {}), dict)
            else {}
        )
        return {
            "seller_profile": seller,
            "onboarding": onboarding,
            "notifications": notifications,
            "stripe_account_id": str(
                stripe_account.get("stripe_account_id", "")
            ).strip(),
            "onboarding_status": str(
                stripe_account.get("onboarding_status", "")
            ).strip(),
            "can_receive_payouts": bool(onboarding.get("can_receive_payouts")),
        }

    def update_seller_profile(
        self,
        user_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        previous = self._seller_profile(user_id)
        sanitized: Dict[str, Any] = {}
        for key in ("display_name", "bio", "website"):
            if key in changes:
                sanitized[key] = str(changes.get(key, "")).strip()
        updated = self.persistence.upsert_seller_profile(user_id, sanitized)
        return {"seller_profile": updated, "previous": previous}

    def create_listing(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        package = self.package_service.upload_plugin(user_id, payload)
        return {"package": package}

    def update_listing(
        self,
        user_id: str,
        listing_id: str,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self.package_service.update_plugin_listing(
            listing_id,
            user_id=user_id,
            changes=changes,
        )

    def create_version(
        self,
        user_id: str,
        listing_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self.package_service.create_plugin_version(
            listing_id,
            user_id=user_id,
            payload=payload,
        )

    def submit_for_review(self, user_id: str, listing_id: str) -> Dict[str, Any]:
        return self.package_service.submit_plugin_for_review(listing_id, user_id=user_id)

    def list_seller_listings(
        self,
        user_id: str,
        *,
        status: str | None = None,
    ) -> Dict[str, Any]:
        return self.package_service.list_seller_plugins(user_id=user_id, status=status)

    def get_seller_finance_summary(self, user_id: str) -> Dict[str, Any]:
        seller_id = self._seller_id(user_id)
        payouts = self.persistence.list_payout_ledger_entries(
            seller_id=seller_id,
            limit=500,
        )
        orders = self._seller_orders(user_id)
        gross_cents = sum(int(item.get("gross_cents", 0) or 0) for item in payouts)
        fee_cents = sum(
            int(item.get("platform_fee_cents", 0) or 0) for item in payouts
        )
        net_cents = sum(int(item.get("net_cents", 0) or 0) for item in payouts)
        refunded_cents = sum(
            int(item.get("refund_amount_cents", 0) or 0) for item in payouts
        )
        available_payout_cents = sum(
            int(item.get("net_cents", 0) or 0)
            for item in payouts
            if str(item.get("payout_status", "")).strip().lower() == "pending"
        )
        return {
            "seller_id": seller_id,
            "order_count": len(orders),
            "gross_cents": gross_cents,
            "platform_fee_cents": fee_cents,
            "net_cents": net_cents,
            "refunded_cents": refunded_cents,
            "total_sales_cents": gross_cents,
            "total_earnings_cents": net_cents,
            "available_payout_cents": available_payout_cents,
            "pending_payout_count": len(
                [
                    row
                    for row in payouts
                    if str(row.get("payout_status", "")).strip() == "pending"
                ]
            ),
            "failed_payout_count": len(
                [
                    row
                    for row in payouts
                    if str(row.get("payout_status", "")).strip() == "failed"
                ]
            ),
            "payouts": payouts[:20],
        }

    def get_payout_status(
        self,
        user_id: str,
        *,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        seller_id = self._seller_id(user_id)
        stripe_account = self.persistence.get_seller_stripe_account(seller_id)
        payouts = self.persistence.list_payout_ledger_entries(
            seller_id=seller_id,
            limit=500,
        )
        payload = _paginate(payouts, page=page, per_page=per_page)
        payload["stripe_account"] = stripe_account
        payload["can_receive_payouts"] = (
            str(stripe_account.get("onboarding_status", "")).strip().lower() == "active"
        )
        return payload

    def get_moderation_feedback(self, user_id: str, listing_id: str) -> Dict[str, Any]:
        return self.package_service.get_plugin_moderation_feedback(
            listing_id,
            user_id=user_id,
        )

    def get_seller_analytics(self, user_id: str) -> Dict[str, Any]:
        listings = self.package_service.list_seller_plugins(user_id=user_id).get(
            "items", []
        )
        orders = self._seller_orders(user_id)
        completed = [
            row for row in orders if str(row.get("status", "")).strip() == "completed"
        ]
        refunded = [
            row for row in orders if str(row.get("status", "")).strip() == "refunded"
        ]
        disputed = [
            row for row in orders if str(row.get("status", "")).strip() == "disputed"
        ]
        reviews: List[Dict[str, Any]] = []
        active_entitlements = 0
        for listing in listings:
            plugin_id = str(listing.get("id", "")).strip()
            if not plugin_id:
                continue
            reviews.extend(
                self.persistence.list_marketplace_reviews(
                    plugin_id,
                    include_hidden=True,
                    limit=200,
                )
            )
            active_entitlements += len(
                self.persistence.list_entitlements_for_listing(
                    plugin_id,
                    status="active",
                    limit=500,
                )
            )
        visible_reviews = [
            row
            for row in reviews
            if str(row.get("moderation_state", "")).strip() == "visible"
        ]
        average_rating = None
        if visible_reviews:
            average_rating = round(
                sum(int(row.get("rating", 0) or 0) for row in visible_reviews)
                / len(visible_reviews),
                2,
            )
        pending_submission_count = len(
            [
                row
                for row in listings
                if str(
                    row.get("trust_signals", {}).get("latest_submission_status", "")
                ).strip().lower()
                in {"submitted", "under_review"}
                or str(row.get("approval_state", "")).strip().lower()
                in {"submitted", "under_review"}
            ]
        )
        return {
            "listing_count": len(listings),
            "active_listings_count": len(listings),
            "pending_submission_count": pending_submission_count,
            "pending_reviews_count": pending_submission_count,
            "completed_order_count": len(completed),
            "refunded_order_count": len(refunded),
            "disputed_order_count": len(disputed),
            "gross_sales_cents": sum(
                int(row.get("total_cents", 0) or 0) for row in completed
            ),
            "review_count": len(visible_reviews),
            "average_rating": average_rating,
            "active_entitlements": active_entitlements,
        }

    def get_tax_readiness(self, user_id: str) -> Dict[str, Any]:
        seller_id = self._seller_id(user_id)
        stripe_account = self.persistence.get_seller_stripe_account(seller_id)
        unsupported_tax_orders = 0
        supported_tax_orders = 0
        for order in self._seller_orders(user_id):
            snapshot = self.persistence.get_tax_snapshot(str(order.get("id", "")).strip())
            if str(snapshot.get("tax_coverage", "")).strip() == "unsupported":
                unsupported_tax_orders += 1
            elif str(snapshot.get("tax_coverage", "")).strip():
                supported_tax_orders += 1
        onboarding_status = (
            str(stripe_account.get("onboarding_status", "")).strip().lower()
        )
        return {
            "seller_id": seller_id,
            "onboarding_status": onboarding_status,
            "charges_enabled": bool(stripe_account.get("charges_enabled")),
            "payouts_enabled": bool(stripe_account.get("payouts_enabled")),
            "details_submitted": bool(stripe_account.get("details_submitted")),
            "supported_tax_order_count": supported_tax_orders,
            "unsupported_tax_order_count": unsupported_tax_orders,
            "ready": onboarding_status == "active" and unsupported_tax_orders == 0,
        }

    def list_notifications(self, user_id: str, *, limit: int = 50) -> Dict[str, Any]:
        raw_items = self.persistence.list_marketplace_notification_events(
            audience_type="seller",
            audience_id=user_id,
            limit=limit,
        )
        items = [{**row, "message": str(row.get("body", "")).strip()} for row in raw_items]
        return {"count": len(items), "items": items}


class AdminBackofficeService:
    def __init__(self) -> None:
        self.persistence = PersistenceService()
        self.package_service = PackageService()
        self.billing_service = BillingService()
        self.account_service = MarketplaceAccountService()
        self.ops_recorder = MarketplaceOperationsRecorder()

    def _ensure_admin(self, is_admin: bool, user_id: str) -> None:
        if not is_admin:
            raise PermissionError(
                f"User '{str(user_id).strip()}' is not allowed to access admin operations."
            )

    def _resolve_refund_case(self, refund_case_id: str) -> Dict[str, Any]:
        token = str(refund_case_id).strip()
        if not token:
            raise ValueError("refund_case_id is required.")
        for row in self.persistence.list_refund_cases(limit=500):
            if (
                str(row.get("id", "")).strip() == token
                or str(row.get("order_id", "")).strip() == token
            ):
                return row
        raise KeyError(f"Unknown refund case '{token}'")

    def _resolve_dispute_case(self, dispute_case_id: str) -> Dict[str, Any]:
        token = str(dispute_case_id).strip()
        if not token:
            raise ValueError("dispute_case_id is required.")
        for row in self.persistence.list_dispute_cases(limit=500):
            if (
                str(row.get("id", "")).strip() == token
                or str(row.get("order_id", "")).strip() == token
                or str(row.get("stripe_dispute_id", "")).strip() == token
            ):
                return row
        raise KeyError(f"Unknown dispute case '{token}'")

    def _flow_observability_snapshot(self) -> Dict[str, Any]:
        orders = self.persistence.list_marketplace_orders(limit=500)
        payouts = self.persistence.list_payout_ledger_entries(limit=500)
        submissions = self.persistence.list_package_submissions(limit=500)
        reviews = self.persistence.list_review_reports(limit=500)
        sellers = self.persistence.list_seller_profiles(limit=500)
        onboarding_states = []
        for seller in sellers:
            seller_id = str(seller.get("id", "")).strip()
            if not seller_id:
                continue
            onboarding_states.append(
                str(
                    self.persistence.get_seller_stripe_account(seller_id).get(
                        "onboarding_status", ""
                    )
                )
                .strip()
                .lower()
            )
        entitlements_active = 0
        entitlements_revoked = 0
        listing_ids = {
            str(order.get("primary_listing_plugin_id", "")).strip()
            for order in orders
            if str(order.get("primary_listing_plugin_id", "")).strip()
        }
        for listing_id in listing_ids:
            entitlements_active += len(
                self.persistence.list_entitlements_for_listing(
                    listing_id,
                    status="active",
                    limit=500,
                )
            )
            entitlements_revoked += len(
                self.persistence.list_entitlements_for_listing(
                    listing_id,
                    status="revoked",
                    limit=500,
                )
            )
        return {
            "buyer_checkout": {
                "pending_orders": len(
                    [
                        row
                        for row in orders
                        if str(row.get("status", "")).strip().lower() == "pending"
                    ]
                ),
                "completed_orders": len(
                    [
                        row
                        for row in orders
                        if str(row.get("status", "")).strip().lower() == "completed"
                    ]
                ),
                "refunded_orders": len(
                    [
                        row
                        for row in orders
                        if str(row.get("status", "")).strip().lower() == "refunded"
                    ]
                ),
                "disputed_orders": len(
                    [
                        row
                        for row in orders
                        if str(row.get("status", "")).strip().lower() == "disputed"
                    ]
                ),
            },
            "seller_onboarding": {
                "pending_accounts": onboarding_states.count("pending"),
                "restricted_accounts": onboarding_states.count("restricted"),
                "active_accounts": onboarding_states.count("active"),
                "disabled_accounts": onboarding_states.count("disabled"),
            },
            "moderation": {
                "submitted_items": len(
                    [
                        row
                        for row in submissions
                        if str(row.get("status", "")).strip().lower()
                        in {"submitted", "under_review"}
                    ]
                ),
                "appeals_requested": len(
                    [
                        row
                        for row in submissions
                        if str(row.get("appeal_state", "")).strip().lower()
                        == "requested"
                    ]
                ),
                "open_review_reports": len(
                    [
                        row
                        for row in reviews
                        if str(row.get("status", "")).strip().lower() == "open"
                    ]
                ),
            },
            "payout": {
                "pending_transfers": len(
                    [
                        row
                        for row in payouts
                        if str(row.get("payout_status", "")).strip().lower()
                        == "pending"
                    ]
                ),
                "paid_transfers": len(
                    [
                        row
                        for row in payouts
                        if str(row.get("payout_status", "")).strip().lower() == "paid"
                    ]
                ),
                "failed_transfers": len(
                    [
                        row
                        for row in payouts
                        if str(row.get("payout_status", "")).strip().lower()
                        == "failed"
                    ]
                ),
            },
            "entitlement": {
                "active_entitlements": entitlements_active,
                "revoked_entitlements": entitlements_revoked,
            },
        }

    def list_pending_submissions(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.list_pending_submissions(
            user_id=user_id,
            is_admin=is_admin,
            page=page,
            per_page=per_page,
        )

    def review_submission(
        self,
        submission_id: str,
        decision: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.review_package_submission(
            submission_id,
            decision,
            user_id=user_id,
            is_admin=is_admin,
            reason=reason,
        )

    def manage_seller(
        self,
        seller_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.manage_seller(
            seller_id,
            action,
            user_id=user_id,
            is_admin=is_admin,
            reason=reason,
        )

    def process_refund(
        self,
        refund_case_id: str,
        decision: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        decision_token = str(decision).strip().lower()
        if decision_token not in {"approve", "deny"}:
            raise ValueError("decision must be approve or deny.")
        refund_case = self._resolve_refund_case(refund_case_id)
        order_id = str(refund_case.get("order_id", "")).strip()
        order = self.persistence.get_marketplace_order(order_id)
        amount_cents = int(refund_case.get("refund_amount_cents", 0) or 0) or int(
            order.get("total_cents", 0) or 0
        )
        if decision_token == "approve":
            updated_order = self.persistence.update_marketplace_order(
                order_id,
                {"status": "refunded", "refunded_cents": amount_cents},
            )
            updated_case = self.persistence.upsert_refund_case(
                order_id,
                {
                    "status": "processed",
                    "reason": str(reason).strip()
                    or str(refund_case.get("reason", "")).strip(),
                    "refund_amount_cents": amount_cents,
                    "resolved_at": _utc_now(),
                },
            )
            self.billing_service._revoke_order_entitlement(
                updated_order,
                reason="admin_refund_approved",
            )
            try:
                payout = self.persistence.get_payout_ledger_entry_by_order(order_id)
            except KeyError:
                payout = {}
            if payout:
                self.persistence.upsert_payout_ledger_entry(
                    order_id,
                    str(payout.get("seller_id", "")).strip(),
                    {
                        "seller_user_id": str(
                            updated_order.get("seller_user_id", "")
                        ).strip(),
                        "gross_cents": int(payout.get("gross_cents", 0) or 0),
                        "platform_fee_cents": int(
                            payout.get("platform_fee_cents", 0) or 0
                        ),
                        "refund_amount_cents": amount_cents,
                        "net_cents": max(
                            0,
                            int(payout.get("gross_cents", 0) or 0)
                            - int(payout.get("platform_fee_cents", 0) or 0)
                            - amount_cents,
                        ),
                        "payout_status": "failed",
                    },
                )
        else:
            updated_order = order
            updated_case = self.persistence.upsert_refund_case(
                order_id,
                {
                    "status": "denied",
                    "reason": str(reason).strip()
                    or str(refund_case.get("reason", "")).strip(),
                    "refund_amount_cents": amount_cents,
                    "resolved_at": _utc_now(),
                },
            )
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="refund_processed",
            target_type="refund_case",
            target_id=str(updated_case.get("id", "")).strip(),
            reason=str(reason).strip(),
            metadata={"decision": decision_token, "order_id": order_id},
        )
        self.ops_recorder.notify(
            audience_type="seller",
            audience_id=str(order.get("seller_user_id", "")).strip(),
            event_type="refund_processed",
            title="Refund decision recorded",
            body=f"Order '{order_id}' refund was {decision_token}.",
            severity="warning" if decision_token == "approve" else "info",
            related_type="refund_case",
            related_id=str(updated_case.get("id", "")).strip(),
            metadata={"order_id": order_id, "decision": decision_token},
        )
        return {"refund_case": updated_case, "order": updated_order}

    def manage_dispute(
        self,
        dispute_case_id: str,
        *,
        user_id: str,
        is_admin: bool,
        action: str,
        evidence: Dict[str, Any] | None = None,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        action_token = str(action).strip().lower()
        if action_token not in {"submit_evidence", "resolve_won", "resolve_lost"}:
            raise ValueError(
                "action must be submit_evidence, resolve_won, or resolve_lost."
            )
        dispute = self._resolve_dispute_case(dispute_case_id)
        order_id = str(dispute.get("order_id", "")).strip()
        order = self.persistence.get_marketplace_order(order_id)
        updates: Dict[str, Any] = {
            "reason": str(reason).strip() or str(dispute.get("reason", "")).strip(),
        }
        if action_token == "submit_evidence":
            updates["status"] = "open"
            updates["evidence"] = dict(evidence or {})
        else:
            updates["status"] = "won" if action_token == "resolve_won" else "lost"
            updates["resolved_at"] = _utc_now()
        updated_dispute = self.persistence.upsert_dispute_case(order_id, updates)
        updated_order = order
        if action_token == "resolve_won":
            updated_order = self.persistence.update_marketplace_order(
                order_id,
                {"status": "completed"},
            )
        elif action_token == "resolve_lost":
            updated_order = self.persistence.update_marketplace_order(
                order_id,
                {"status": "disputed"},
            )
            self.billing_service._revoke_order_entitlement(
                updated_order,
                reason="admin_dispute_lost",
            )
            try:
                payout = self.persistence.get_payout_ledger_entry_by_order(order_id)
            except KeyError:
                payout = {}
            if payout:
                self.persistence.upsert_payout_ledger_entry(
                    order_id,
                    str(payout.get("seller_id", "")).strip(),
                    {
                        "seller_user_id": str(
                            updated_order.get("seller_user_id", "")
                        ).strip(),
                        "gross_cents": int(payout.get("gross_cents", 0) or 0),
                        "platform_fee_cents": int(
                            payout.get("platform_fee_cents", 0) or 0
                        ),
                        "refund_amount_cents": int(
                            updated_order.get("total_cents", 0) or 0
                        ),
                        "net_cents": 0,
                        "payout_status": "failed",
                    },
                )
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="dispute_managed",
            target_type="dispute_case",
            target_id=str(updated_dispute.get("id", "")).strip(),
            reason=str(reason).strip(),
            metadata={"action": action_token, "order_id": order_id},
        )
        return {"dispute_case": updated_dispute, "order": updated_order}

    def list_review_reports(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.list_review_reports(
            user_id=user_id,
            is_admin=is_admin,
            page=page,
            per_page=per_page,
            status=status,
        )

    def moderate_review(
        self,
        review_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.moderate_plugin_review(
            review_id,
            action,
            user_id=user_id,
            is_admin=is_admin,
            reason=reason,
        )

    def get_finance_reconciliation(
        self,
        *,
        user_id: str,
        is_admin: bool,
        run_id: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        runs = self.persistence.list_finance_reconciliation_runs(limit=50)
        run_token = str(run_id or "").strip()
        if run_token:
            selected = next(
                (row for row in runs if str(row.get("id", "")).strip() == run_token),
                None,
            )
            if selected is None:
                raise KeyError(f"Unknown finance reconciliation run '{run_token}'")
            return {"run": selected}
        return {"latest_run": runs[0] if runs else None, "runs": runs}

    def run_finance_reconciliation(
        self,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        run = self.billing_service.run_finance_reconciliation()
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="finance_reconciliation_run",
            target_type="finance_reconciliation_run",
            target_id=str(run.get("id", "")).strip(),
            metadata={"status": str(run.get("status", "")).strip()},
        )
        return {"run": run}

    def repair_entitlement(
        self,
        buyer_user_id: str,
        listing_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        action_token = str(action).strip().lower()
        if action_token not in {"grant", "revoke", "replay"}:
            raise ValueError("action must be grant, revoke, or replay.")
        order_id = ""
        if action_token == "replay":
            matching_orders = [
                row
                for row in self.persistence.list_marketplace_orders(limit=500)
                if str(row.get("buyer_user_id", "")).strip() == str(buyer_user_id).strip()
                and str(row.get("primary_listing_plugin_id", "")).strip()
                == str(listing_id).strip()
                and str(row.get("status", "")).strip() == "completed"
            ]
            if not matching_orders:
                raise KeyError("No completed order exists for entitlement replay.")
            latest_order = sorted(
                matching_orders,
                key=lambda row: str(row.get("created_at", "")),
                reverse=True,
            )[0]
            order_id = str(latest_order.get("id", "")).strip()
            entitlement = self.persistence.upsert_entitlement(
                buyer_user_id,
                listing_id,
                {
                    "listing_ref": _shadow_listing_id(listing_id),
                    "order_id": order_id,
                    "status": "active",
                    "granted_at": _utc_now(),
                    "revoked_at": None,
                    "revoke_reason": "",
                },
            )
        elif action_token == "grant":
            entitlement = self.persistence.upsert_entitlement(
                buyer_user_id,
                listing_id,
                {
                    "listing_ref": _shadow_listing_id(listing_id),
                    "order_id": "",
                    "status": "active",
                    "granted_at": _utc_now(),
                    "revoked_at": None,
                    "revoke_reason": "",
                },
            )
        else:
            entitlement = self.persistence.upsert_entitlement(
                buyer_user_id,
                listing_id,
                {
                    "listing_ref": _shadow_listing_id(listing_id),
                    "status": "revoked",
                    "revoked_at": _utc_now(),
                    "revoke_reason": str(reason).strip() or "admin_revoked",
                },
            )
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="entitlement_repaired",
            target_type="entitlement",
            target_id=str(entitlement.get("id", "")).strip(),
            reason=str(reason).strip(),
            metadata={
                "buyer_user_id": buyer_user_id,
                "listing_id": listing_id,
                "action": action_token,
                "order_id": order_id,
            },
        )
        return {"entitlement": entitlement}

    def lookup_order(
        self,
        order_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        receipt = self.persistence.get_marketplace_receipt(order_id)
        refund_case = next(
            (
                row
                for row in self.persistence.list_refund_cases(limit=500)
                if str(row.get("order_id", "")).strip() == str(order_id).strip()
            ),
            {},
        )
        dispute_case = next(
            (
                row
                for row in self.persistence.list_dispute_cases(limit=500)
                if str(row.get("order_id", "")).strip() == str(order_id).strip()
            ),
            {},
        )
        buyer_profile = self.persistence.get_marketplace_user_profile(
            str(receipt.get("buyer_user_id", "")).strip()
        )
        seller_profile = self.persistence.upsert_seller_profile(
            str(receipt.get("seller_user_id", "")).strip(),
            {
                "display_name": str(receipt.get("seller_display_name", "")).strip(),
            },
        )
        return {
            "order": {
                **receipt,
                "refund_case": refund_case,
                "dispute_case": dispute_case,
            },
            "buyer_profile": buyer_profile,
            "seller_profile": seller_profile,
            "payment_events": self.persistence.list_payment_events(order_id),
        }

    def get_platform_health(
        self,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        submission_queue = self.package_service.list_pending_submissions(
            user_id=user_id,
            is_admin=True,
            page=1,
            per_page=500,
        )
        review_reports = self.package_service.list_review_reports(
            user_id=user_id,
            is_admin=True,
            page=1,
            per_page=500,
            status="open",
        )
        payouts = self.persistence.list_payout_ledger_entries(limit=500)
        refunds = self.persistence.list_refund_cases(status="requested", limit=500)
        disputes = self.persistence.list_dispute_cases(status="open", limit=500)
        abuse_states = [
            row
            for row in self.persistence.list_abuse_enforcement_states(limit=500)
            if str(row.get("state", "")).strip() not in {"", "normal"}
        ]
        reconciliation = self.persistence.list_finance_reconciliation_runs(limit=1)
        payout_failures = len(
            [
                row
                for row in payouts
                if str(row.get("payout_status", "")).strip() == "failed"
            ]
        )
        submission_backlog = int(submission_queue.get("total", 0) or 0)
        open_review_reports = int(review_reports.get("total", 0) or 0)
        pending_refunds = len(refunds)
        open_disputes = len(disputes)
        abuse_cases = len(abuse_states)
        return {
            "submission_backlog": submission_backlog,
            "pending_submissions_count": submission_backlog,
            "open_review_reports": open_review_reports,
            "review_abuse_reports_count": open_review_reports,
            "pending_refunds": pending_refunds,
            "pending_refunds_count": pending_refunds,
            "open_disputes": open_disputes,
            "open_disputes_count": open_disputes,
            "payout_failures": payout_failures,
            "payout_failures_count": payout_failures,
            "abuse_cases": abuse_cases,
            "fraud_alert_count": abuse_cases,
            "latest_reconciliation": reconciliation[0] if reconciliation else None,
            "flow_observability": self._flow_observability_snapshot(),
        }

    def export_audit(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 100,
        actor_id: str | None = None,
        action_type: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        items = self.persistence.list_marketplace_audit_events(
            limit=max(
                100,
                int(page or 1) * max(1, min(int(per_page or 100), 100)),
            ),
            actor_user_id=actor_id,
            action_type=action_type,
        )
        return _paginate(items, page=page, per_page=per_page)

    def list_refunds(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        items = []
        for refund_case in self.persistence.list_refund_cases(status=status, limit=500):
            order = self.persistence.get_marketplace_order(
                str(refund_case.get("order_id", "")).strip()
            )
            items.append(
                {
                    "refund_case": refund_case,
                    "order": order,
                    "id": str(refund_case.get("id", "")).strip(),
                    "order_id": str(order.get("id", refund_case.get("order_id", ""))).strip(),
                    "amount_cents": int(
                        refund_case.get(
                            "refund_amount_cents",
                            order.get("refunded_cents", 0),
                        )
                        or 0
                    ),
                    "reason": str(refund_case.get("reason", "")).strip(),
                    "status": str(refund_case.get("status", "")).strip(),
                }
            )
        return _paginate(items, page=page, per_page=per_page)

    def list_disputes(
        self,
        *,
        user_id: str,
        is_admin: bool,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        items = []
        for dispute_case in self.persistence.list_dispute_cases(status=status, limit=500):
            order = self.persistence.get_marketplace_order(
                str(dispute_case.get("order_id", "")).strip()
            )
            items.append(
                {
                    "dispute_case": dispute_case,
                    "order": order,
                    "id": str(dispute_case.get("id", "")).strip(),
                    "order_id": str(order.get("id", dispute_case.get("order_id", ""))).strip(),
                    "reason": str(dispute_case.get("reason", "")).strip(),
                    "status": str(dispute_case.get("status", "")).strip(),
                }
            )
        return _paginate(items, page=page, per_page=per_page)

    def list_notifications(
        self,
        *,
        user_id: str,
        is_admin: bool,
        limit: int = 50,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        raw_items = self.persistence.list_marketplace_notification_events(
            audience_type="admin",
            limit=limit,
        )
        items = [{**row, "message": str(row.get("body", "")).strip()} for row in raw_items]
        return {"count": len(items), "items": items}

    def get_account_operations(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return {
            "account_plan": self.persistence.get_account_plan(target_user_id),
            "billing_state": self.persistence.get_plan_billing_state(target_user_id),
            "quota_snapshot": self.account_service.refresh_quota_snapshot(target_user_id),
            "limits": self.account_service.get_limits(target_user_id),
            "abuse_state": self.persistence.get_abuse_enforcement_state(target_user_id),
        }

    def update_account_operations(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        plan_changes: Dict[str, Any] = {}
        if "plan_tier" in changes:
            plan_changes["plan_tier"] = str(changes.get("plan_tier", "")).strip().lower()
        if "quota_overrides" in changes and isinstance(changes.get("quota_overrides"), dict):
            plan_changes["quota_overrides"] = dict(changes.get("quota_overrides", {}))
        if "upload_policy_overrides" in changes and isinstance(
            changes.get("upload_policy_overrides"), dict
        ):
            plan_changes["upload_policy_overrides"] = dict(
                changes.get("upload_policy_overrides", {})
            )
        account_plan = self.persistence.upsert_account_plan(target_user_id, plan_changes)
        billing_state = self.persistence.get_plan_billing_state(target_user_id)
        if "billing_status" in changes:
            billing_state = self.persistence.upsert_plan_billing_state(
                target_user_id,
                {"status": str(changes.get("billing_status", "")).strip().lower()},
            )
        abuse_state = self.persistence.get_abuse_enforcement_state(target_user_id)
        if "abuse_state" in changes:
            abuse_state = self.persistence.upsert_abuse_enforcement_state(
                target_user_id,
                {
                    "state": str(changes.get("abuse_state", "")).strip().lower(),
                    "reason": str(changes.get("abuse_reason", "")).strip(),
                    "review_by": str(user_id).strip(),
                },
            )
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="account_operations_updated",
            target_type="account_plan",
            target_id=target_user_id,
            metadata={"changes": dict(changes)},
        )
        return {
            "account_plan": account_plan,
            "billing_state": billing_state,
            "abuse_state": abuse_state,
            "limits": self.account_service.get_limits(target_user_id),
        }

    def list_abuse_queue(
        self,
        *,
        user_id: str,
        is_admin: bool,
        state: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        items = self.persistence.list_abuse_enforcement_states(state=state, limit=500)
        return _paginate(items, page=page, per_page=per_page)

    def cleanup_storage(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        snapshot = self.account_service.record_storage_refresh(target_user_id)
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="storage_cleanup_requested",
            target_type="quota_snapshot",
            target_id=target_user_id,
        )
        return {"quota_snapshot": snapshot, "cleaned": True}

    def repair_usage(
        self,
        target_user_id: str,
        *,
        user_id: str,
        is_admin: bool,
        changes: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        patch: Dict[str, Any] = {}
        for key in ("storage_used_bytes", "active_project_count", "daily_upload_bytes"):
            if key in changes:
                patch[key] = max(0, int(changes.get(key, 0) or 0))
        if not patch or bool(changes.get("recompute")):
            snapshot = self.account_service.refresh_quota_snapshot(target_user_id)
        else:
            snapshot = self.persistence.upsert_quota_snapshot(target_user_id, patch)
        self.ops_recorder.audit_action(
            actor_user_id=user_id,
            actor_role="admin",
            action_type="usage_repaired",
            target_type="quota_snapshot",
            target_id=target_user_id,
            metadata={"changes": dict(changes)},
        )
        return {"quota_snapshot": snapshot}

    def emergency_listing_action(
        self,
        plugin_id: str,
        action: str,
        *,
        user_id: str,
        is_admin: bool,
        reason: str = "",
    ) -> Dict[str, Any]:
        self._ensure_admin(is_admin, user_id)
        return self.package_service.moderate_plugin_listing(
            plugin_id,
            action,
            user_id=user_id,
            is_admin=is_admin,
            reason=reason,
        )
