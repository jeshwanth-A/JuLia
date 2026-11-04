"""Verification primitives for validating execution and simulation results."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional


def _extract_metrics(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    metrics = payload.get("metrics")
    if isinstance(metrics, dict):
        return dict(metrics)
    return {
        key: value
        for key, value in payload.items()
        if key not in {"status", "message", "recommendations", "criteria_results"}
    }


def _is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        float(value)
    except OverflowError:
        return False
    return True


@dataclass
class VerificationReport:
    overall_pass: bool
    confidence: float
    baseline: Dict[str, Any]
    convergence: Dict[str, Any]


class BaselineComparator:
    """Compares test outputs against a stored baseline."""

    def compare(
        self,
        result: Dict[str, Any],
        baseline: Dict[str, Any],
        tolerance: float = 0.05,
    ) -> Dict[str, Any]:
        metrics = _extract_metrics(result)
        baseline_metrics = _extract_metrics(baseline)
        tol = max(0.0, float(tolerance))

        comparisons: Dict[str, Dict[str, Any]] = {}
        overall = True

        all_metric_names = sorted(set(metrics.keys()) | set(baseline_metrics.keys()))
        for name in all_metric_names:
            actual = metrics.get(name)
            expected = baseline_metrics.get(name)
            delta = None
            passed = True
            reason = ""

            if _is_number(actual) and _is_number(expected):
                denominator = max(abs(float(expected)), 1e-9)
                delta = (float(actual) - float(expected)) / denominator
                passed = abs(delta) <= tol
                if not passed:
                    reason = f"Relative delta {delta:.4f} exceeds tolerance {tol:.4f}"
            else:
                passed = actual == expected
                if not passed:
                    reason = "Values are not equal"

            comparisons[name] = {
                "baseline": expected,
                "actual": actual,
                "delta": delta,
                "pass": bool(passed),
                "reason": reason,
            }
            overall = overall and bool(passed)

        return {
            "overall_pass": bool(overall),
            "tolerance": tol,
            "comparisons": comparisons,
        }


class ConvergenceChecker:
    """Checks whether multiple independent approaches converge."""

    def check(
        self,
        results: List[Dict[str, Any]],
        tolerance: float = 0.05,
    ) -> Dict[str, Any]:
        if not results:
            return {
                "overall_converged": False,
                "reason": "No results provided",
                "metrics": {},
            }

        tol = max(0.0, float(tolerance))
        metric_values: Dict[str, List[float]] = {}
        for item in results:
            metrics = _extract_metrics(item)
            for name, value in metrics.items():
                if _is_number(value):
                    metric_values.setdefault(name, []).append(float(value))

        metric_report: Dict[str, Any] = {}
        overall = True
        for name, values in metric_values.items():
            if not values:
                continue
            minimum = min(values)
            maximum = max(values)
            mean = sum(values) / len(values)
            spread = (maximum - minimum) / max(abs(mean), 1e-9)
            converged = spread <= tol
            metric_report[name] = {
                "min": minimum,
                "max": maximum,
                "mean": mean,
                "spread": spread,
                "converged": bool(converged),
            }
            overall = overall and bool(converged)

        return {
            "overall_converged": bool(overall),
            "tolerance": tol,
            "metrics": metric_report,
        }


class ConfidenceScorer:
    """Estimates confidence for novel or uncertain outputs."""

    def score(
        self, result: Dict[str, Any], context: Optional[Dict[str, Any]] = None
    ) -> float:
        payload = dict(result or {})
        ctx = dict(context or {})

        status = str(payload.get("status", "")).strip().lower()
        score = 0.45

        if status in {"passed", "pass", "ok", "success"}:
            score += 0.25
        elif status in {"failed", "fail"}:
            score -= 0.10
        elif status in {"error", "timeout"}:
            score -= 0.35

        metrics = _extract_metrics(payload)
        numeric_metrics = [
            float(value) for value in metrics.values() if _is_number(value)
        ]
        if numeric_metrics:
            score += 0.10
            finite = [value for value in numeric_metrics if math.isfinite(value)]
            if len(finite) == len(numeric_metrics):
                score += 0.05
            if any(abs(value) > 1e9 for value in numeric_metrics):
                score -= 0.10
        else:
            score -= 0.05

        criteria = payload.get("criteria_results")
        if isinstance(criteria, list) and criteria:
            pass_count = sum(
                1 for item in criteria if isinstance(item, dict) and item.get("passed")
            )
            ratio = pass_count / max(1, len(criteria))
            score += 0.20 * ratio

        if ctx.get("has_baseline"):
            score += 0.05
        if ctx.get("converged"):
            score += 0.05
        if payload.get("timed_out"):
            score -= 0.20

        return max(0.0, min(1.0, score))


class ResultVerifier:
    """High-level verification orchestrator."""

    def __init__(self):
        self.baseline = BaselineComparator()
        self.convergence = ConvergenceChecker()
        self.confidence = ConfidenceScorer()

    def verify(
        self,
        result: Dict[str, Any],
        *,
        baseline: Optional[Dict[str, Any]] = None,
        peer_results: Optional[List[Dict[str, Any]]] = None,
        tolerance: float = 0.05,
    ) -> VerificationReport:
        baseline_report: Dict[str, Any] = {}
        baseline_pass = True
        if baseline is not None:
            baseline_report = self.baseline.compare(
                result, baseline, tolerance=tolerance
            )
            baseline_pass = bool(baseline_report.get("overall_pass", False))

        convergence_report: Dict[str, Any] = {}
        convergence_pass = True
        if peer_results:
            convergence_report = self.convergence.check(
                peer_results, tolerance=tolerance
            )
            convergence_pass = bool(convergence_report.get("overall_converged", False))

        confidence_value = self.confidence.score(
            result,
            {
                "has_baseline": baseline is not None and baseline_pass,
                "converged": bool(convergence_report.get("overall_converged", False)),
            },
        )

        overall = baseline_pass and convergence_pass and confidence_value >= 0.80
        return VerificationReport(
            overall_pass=bool(overall),
            confidence=confidence_value,
            baseline=baseline_report,
            convergence=convergence_report,
        )
