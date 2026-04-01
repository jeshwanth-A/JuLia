"""
JuLia Tests - Cultivate Stage Test Framework

This module provides the test execution framework for the Cultivate stage.
It enables running physics tests on models and generating frame videos.
"""

# This module defines runtime test framework classes and is not a pytest test module.
__test__ = False

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime

from .compute_bridge import ComputeBridge
from system.storage.test_store import TestManifest, TestStore


class TestStatus(Enum):
    """Status of a test."""

    PENDING = auto()
    RUNNING = auto()
    PASSED = auto()
    FAILED = auto()
    SKIPPED = auto()
    ERROR = auto()


@dataclass
class TestResult:
    """Result of a test execution."""

    test_name: str
    status: TestStatus
    duration_seconds: float = 0.0
    metrics: Dict[str, Any] = field(default_factory=dict)
    message: str = ""
    recommendations: List[str] = field(default_factory=list)
    frames: Optional[List[Any]] = None  # Frame data for visualization
    timestamp: datetime = field(default_factory=datetime.now)

    @property
    def passed(self) -> bool:
        return self.status == TestStatus.PASSED

    def to_dict(self) -> dict:
        return {
            "test_name": self.test_name,
            "status": self.status.name,
            "duration_seconds": self.duration_seconds,
            "metrics": self.metrics,
            "message": self.message,
            "recommendations": self.recommendations,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class TestCase:
    """
    Definition of a physics test.

    A test case defines:
    - What to test (target model/part)
    - Test parameters (load, duration, etc.)
    - Pass/fail criteria
    """

    id: str
    name: str
    description: str
    category: str = "general"
    parameters: Dict[str, Any] = field(default_factory=dict)
    criteria: Dict[str, Any] = field(default_factory=dict)
    manifest: Optional[TestManifest] = None

    # Test function (to be implemented)
    test_fn: Optional[Callable] = None

    def run(
        self, model: Any, compute_bridge: Optional[ComputeBridge] = None
    ) -> TestResult:
        """Run the test on a model."""
        start_time = datetime.now()

        try:
            if self.test_fn:
                result = self.test_fn(model, self.parameters)
            elif self.manifest is not None and compute_bridge is not None:
                compute_result = compute_bridge.run_store_test(
                    test_id=self.manifest.id,
                    parameter_values=self.parameters,
                    model_source=model,
                )
                status_text = str(compute_result.get("status", "error")).strip().lower()
                mapped_status = {
                    "passed": TestStatus.PASSED,
                    "failed": TestStatus.FAILED,
                    "error": TestStatus.ERROR,
                }.get(status_text, TestStatus.ERROR)
                result = TestResult(
                    test_name=self.name,
                    status=mapped_status,
                    metrics=dict(compute_result.get("metrics", {})),
                    message=str(compute_result.get("message", "")),
                    recommendations=list(compute_result.get("recommendations", [])),
                )
            else:
                # Placeholder for unimplemented tests
                result = TestResult(
                    test_name=self.name,
                    status=TestStatus.SKIPPED,
                    message="Test not implemented",
                )
        except Exception as e:
            result = TestResult(
                test_name=self.name,
                status=TestStatus.ERROR,
                message=str(e),
            )

        end_time = datetime.now()
        result.duration_seconds = (end_time - start_time).total_seconds()

        return result


class TestRunner:
    """
    Executes tests on models.

    Manages a collection of test cases and executes them
    against models, collecting results.
    """

    def __init__(
        self,
        test_store: Optional[TestStore] = None,
        compute_bridge: Optional[ComputeBridge] = None,
    ):
        self.test_store = test_store or TestStore()
        self.compute_bridge = compute_bridge or ComputeBridge(self.test_store)
        self._tests: Dict[str, TestCase] = {}
        self._results: List[TestResult] = []
        self._register_default_tests()

    def _register_default_tests(self):
        """Register tests from the filesystem store."""
        self._tests.clear()
        for manifest in self.test_store.list_tests():
            default_parameters = self.test_store.resolve_parameter_values(manifest, {})
            criteria = {
                str(item.get("metric", "metric")): item.get("threshold")
                for item in manifest.pass_criteria
                if isinstance(item, dict)
            }
            self.add_test(
                TestCase(
                    id=manifest.id,
                    name=manifest.name,
                    description=manifest.description,
                    category=manifest.category,
                    parameters=default_parameters,
                    criteria=criteria,
                    manifest=manifest,
                )
            )

    def add_test(self, test: TestCase):
        """Add a test case."""
        self._tests[test.id] = test

    def get_test(self, test_id: str) -> Optional[TestCase]:
        """Get a test by ID."""
        return self._tests.get(test_id)

    def get_all_tests(self) -> List[TestCase]:
        """Get all registered tests."""
        return list(self._tests.values())

    def get_tests_by_category(self, category: str) -> List[TestCase]:
        """Get tests filtered by category."""
        return [t for t in self._tests.values() if t.category == category]

    def run_test(self, test_id: str, model: Any) -> TestResult:
        """Run a single test on a model."""
        test = self.get_test(test_id)
        if not test:
            return TestResult(
                test_name=test_id,
                status=TestStatus.ERROR,
                message=f"Test not found: {test_id}",
            )

        result = test.run(model, compute_bridge=self.compute_bridge)
        self._results.append(result)
        return result

    def run_all_tests(self, model: Any) -> List[TestResult]:
        """Run all tests on a model."""
        results = []
        for test in self._tests.values():
            result = test.run(model, compute_bridge=self.compute_bridge)
            self._results.append(result)
            results.append(result)
        return results

    def get_results(self) -> List[TestResult]:
        """Get all results from this session."""
        return self._results.copy()

    def clear_results(self):
        """Clear all results."""
        self._results.clear()

    def get_summary(self) -> dict:
        """Get a summary of test results."""
        passed = sum(1 for r in self._results if r.status == TestStatus.PASSED)
        failed = sum(1 for r in self._results if r.status == TestStatus.FAILED)
        skipped = sum(1 for r in self._results if r.status == TestStatus.SKIPPED)
        errors = sum(1 for r in self._results if r.status == TestStatus.ERROR)

        return {
            "total": len(self._results),
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "errors": errors,
            "pass_rate": passed / len(self._results) if self._results else 0,
        }
