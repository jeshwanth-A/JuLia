"""Cost and resource accounting for tool and compute actions."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, Generator, Iterable, Optional


@dataclass
class CostConfig:
    """Runtime budget and approval thresholds."""

    session_budget_usd: float = 10.0
    auto_approve_under_usd: float = 0.10
    ask_user_over_usd: float = 5.0
    token_price_per_1k: float = 0.002
    cpu_second_price: float = 0.00002
    gpu_minute_price: float = 0.005


@dataclass
class CostEstimate:
    """Estimated resource impact of one planned action."""

    action: str
    estimated_usd: float
    estimated_seconds: float
    tokens: int = 0
    compute_seconds: float = 0.0
    gpu_minutes: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "estimated_usd": round(float(self.estimated_usd), 6),
            "estimated_seconds": round(float(self.estimated_seconds), 3),
            "tokens": int(self.tokens),
            "compute_seconds": round(float(self.compute_seconds), 3),
            "gpu_minutes": round(float(self.gpu_minutes), 4),
            "details": dict(self.details),
        }


@dataclass
class ApprovalDecision:
    """Result of budget gate check."""

    approved: bool
    needs_user_confirmation: bool
    reason: str


class CostController:
    """Tracks spend and provides pre-execution budget checks."""

    def __init__(self, config: Optional[CostConfig] = None):
        self.config = config or CostConfig()
        self.tool_manager: Any = None
        self.budget_remaining: float = max(0.0, float(self.config.session_budget_usd))
        self.tokens_used: int = 0
        self.compute_seconds: float = 0.0
        self.gpu_minutes: float = 0.0
        self.estimated_spend_usd: float = 0.0
        self.approved_actions: int = 0
        self.blocked_actions: int = 0

    def set_tool_manager(self, manager: Any) -> None:
        self.tool_manager = manager

    def estimate(
        self, action: str, params: Optional[Dict[str, Any]] = None
    ) -> CostEstimate:
        """Estimate execution cost before running an action."""
        action_name = str(action or "action").strip()
        payload = dict(params or {})

        tool = None
        registry = getattr(self.tool_manager, "_registry", None)
        if isinstance(registry, dict):
            tool = registry.get(action_name)
        compute = getattr(tool, "compute", None) if tool is not None else None
        if compute is not None:
            prefer = str(getattr(compute, "prefer", "cpu")).strip().lower() or "cpu"
            if prefer not in {"cpu", "gpu"}:
                prefer = "cpu"
            node = str(getattr(compute, "node", "small")).strip().lower() or "small"
            timeout_seconds = max(
                1.0,
                self._coerce_finite_float(
                    getattr(compute, "timeout_seconds", 30), 30.0
                ),
            )
            memory_mb = max(
                32.0,
                self._coerce_finite_float(
                    getattr(compute, "memory_mb", 512), 512.0
                ),
            )
            gpu_minutes = timeout_seconds / 60.0 if prefer == "gpu" else 0.0
            configured_cost = self._coerce_float(
                getattr(compute, "estimated_cost_usd", 0.0), 0.0
            )
            if not math.isfinite(configured_cost):
                configured_cost = 0.0
            if configured_cost > 0:
                estimated_usd = configured_cost
            elif prefer == "gpu":
                estimated_usd = gpu_minutes * self.config.gpu_minute_price
            else:
                estimated_usd = timeout_seconds * self.config.cpu_second_price
            memory_factor = max(0.5, min(4.0, memory_mb / 512.0))
            if configured_cost <= 0 and prefer == "cpu":
                estimated_usd *= memory_factor
            return CostEstimate(
                action=action_name,
                estimated_usd=estimated_usd,
                estimated_seconds=timeout_seconds,
                compute_seconds=timeout_seconds,
                gpu_minutes=gpu_minutes,
                details={
                    "compute": f"{prefer}/{node}",
                    "memory_mb": memory_mb,
                    "source": "tool.compute",
                },
            )

        if action_name in {"run_test", "run_custom_test"}:
            compute = str(payload.get("compute", "cpu/small")).strip().lower()
            estimated_seconds = self._coerce_finite_float(
                payload.get("timeout_seconds"), 30.0
            )
            if "/" in compute:
                prefer, size = compute.split("/", 1)
            else:
                prefer, size = compute, "small"
            prefer = prefer.strip().lower() or "cpu"
            size = size.strip().lower() or "small"

            seconds_by_size = {
                "micro": 8.0,
                "xxsmall": 12.0,
                "xsmall": 20.0,
                "small": 30.0,
                "medium": 60.0,
                "large": 120.0,
            }
            estimated_seconds = max(1.0, seconds_by_size.get(size, estimated_seconds))
            gpu_minutes = estimated_seconds / 60.0 if prefer == "gpu" else 0.0
            estimated_usd = (
                gpu_minutes * self.config.gpu_minute_price
                if prefer == "gpu"
                else estimated_seconds * self.config.cpu_second_price
            )
            return CostEstimate(
                action=action_name,
                estimated_usd=estimated_usd,
                estimated_seconds=estimated_seconds,
                compute_seconds=estimated_seconds,
                gpu_minutes=gpu_minutes,
                details={"compute": f"{prefer}/{size}"},
            )

        if action_name in {"llm_call", "model_call"}:
            tokens = int(
                max(0, self._coerce_finite_float(payload.get("tokens"), 2000.0))
            )
            estimated_usd = (tokens / 1000.0) * float(self.config.token_price_per_1k)
            return CostEstimate(
                action=action_name,
                estimated_usd=estimated_usd,
                estimated_seconds=self._coerce_finite_float(
                    payload.get("latency_seconds"), 5.0
                ),
                tokens=tokens,
                details={"model": str(payload.get("model", ""))},
            )

        if action_name in {"batch_param_sweep", "parameter_sweep"}:
            iterations = int(
                max(1, self._coerce_finite_float(payload.get("iterations"), 25.0))
            )
            per_iter = 0.03
            estimated_seconds = iterations * per_iter
            estimated_usd = estimated_seconds * self.config.cpu_second_price
            return CostEstimate(
                action=action_name,
                estimated_usd=estimated_usd,
                estimated_seconds=estimated_seconds,
                compute_seconds=estimated_seconds,
                details={"iterations": iterations},
            )

        if action_name == "run_script":
            timeout = self._coerce_finite_float(payload.get("timeout_seconds"), 30.0)
            memory_mb = self._coerce_finite_float(payload.get("max_memory_mb"), 512.0)
            estimated_seconds = max(1.0, min(120.0, timeout))
            memory_factor = max(0.5, min(4.0, memory_mb / 512.0))
            estimated_usd = (
                estimated_seconds * self.config.cpu_second_price * memory_factor
            )
            return CostEstimate(
                action=action_name,
                estimated_usd=estimated_usd,
                estimated_seconds=estimated_seconds,
                compute_seconds=estimated_seconds,
                details={"memory_mb": memory_mb},
            )

        if action_name in {"web_search", "read_url"}:
            return CostEstimate(
                action=action_name,
                estimated_usd=0.002,
                estimated_seconds=2.5,
            )

        return CostEstimate(
            action=action_name, estimated_usd=0.0, estimated_seconds=0.2
        )

    def approve(
        self,
        estimate: CostEstimate,
        *,
        user_approved: bool = False,
    ) -> ApprovalDecision:
        """Gate expensive actions using configured thresholds and remaining budget."""
        required = max(0.0, float(estimate.estimated_usd))
        if required > self.budget_remaining:
            self.blocked_actions += 1
            return ApprovalDecision(
                approved=False,
                needs_user_confirmation=False,
                reason=(
                    f"Blocked: estimated ${required:.2f} exceeds remaining budget "
                    f"${self.budget_remaining:.2f}"
                ),
            )

        if required <= float(self.config.auto_approve_under_usd):
            self.approved_actions += 1
            return ApprovalDecision(
                approved=True,
                needs_user_confirmation=False,
                reason="Auto-approved low-cost action",
            )

        if required <= float(self.config.ask_user_over_usd):
            self.approved_actions += 1
            return ApprovalDecision(
                approved=True,
                needs_user_confirmation=False,
                reason="Approved and logged (medium cost)",
            )

        if user_approved:
            self.approved_actions += 1
            return ApprovalDecision(
                approved=True,
                needs_user_confirmation=False,
                reason="Approved by user confirmation",
            )

        self.blocked_actions += 1
        return ApprovalDecision(
            approved=False,
            needs_user_confirmation=True,
            reason=(
                f"Confirmation required: estimated ${required:.2f} is over "
                f"${self.config.ask_user_over_usd:.2f}"
            ),
        )

    def record_execution(
        self,
        estimate: CostEstimate,
        *,
        actual_seconds: Optional[float] = None,
        success: bool = True,
    ) -> None:
        """Update counters after an action is executed."""
        usd = max(0.0, float(estimate.estimated_usd))
        self.estimated_spend_usd += usd
        self.budget_remaining = max(0.0, self.budget_remaining - usd)

        self.tokens_used += max(0, int(estimate.tokens))
        if actual_seconds is None:
            seconds = max(
                0.0, float(estimate.compute_seconds or estimate.estimated_seconds)
            )
        else:
            fallback_seconds = float(
                estimate.compute_seconds or estimate.estimated_seconds
            )
            seconds = max(
                0.0, self._coerce_finite_float(actual_seconds, fallback_seconds)
            )
        self.compute_seconds += seconds

        if estimate.gpu_minutes > 0:
            self.gpu_minutes += max(0.0, float(estimate.gpu_minutes))

        if not success and usd > 0:
            # Failed runs still consume resources; no refund is assumed.
            pass

    def snapshot(self) -> Dict[str, Any]:
        """Return compact session-level budget telemetry."""
        spent = max(0.0, float(self.config.session_budget_usd) - self.budget_remaining)
        return {
            "budget_total_usd": round(float(self.config.session_budget_usd), 4),
            "budget_remaining_usd": round(self.budget_remaining, 4),
            "budget_spent_usd": round(spent, 4),
            "tokens_used": int(self.tokens_used),
            "compute_seconds": round(self.compute_seconds, 3),
            "gpu_minutes": round(self.gpu_minutes, 4),
            "approved_actions": int(self.approved_actions),
            "blocked_actions": int(self.blocked_actions),
        }

    def reset(self) -> None:
        """Reset counters while keeping configured thresholds."""
        self.budget_remaining = max(0.0, float(self.config.session_budget_usd))
        self.tokens_used = 0
        self.compute_seconds = 0.0
        self.gpu_minutes = 0.0
        self.estimated_spend_usd = 0.0
        self.approved_actions = 0
        self.blocked_actions = 0

    def progressive_execution(
        self,
        full_plan: Iterable[Dict[str, Any]],
        *,
        continue_after_probe: Optional[bool] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """Yield a plan in progressive stages (10% probe, then remainder)."""
        actions = list(full_plan)
        if not actions:
            return

        probe_count = max(1, int(math.ceil(len(actions) * 0.10)))
        for index, action in enumerate(actions):
            yield action
            if index + 1 == probe_count and continue_after_probe is False:
                return

    def _coerce_float(self, value: Any, default: float) -> float:
        try:
            return float(value)
        except Exception:
            return float(default)

    def _coerce_finite_float(self, value: Any, default: float) -> float:
        result = self._coerce_float(value, default)
        return result if math.isfinite(result) else float(default)
