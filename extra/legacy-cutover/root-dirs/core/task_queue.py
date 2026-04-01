"""Background task queue for long-running executions."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import datetime, timezone
import threading
from typing import Any, Callable, Dict, List, Optional
import uuid


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class TaskRecord:
    id: str
    name: str
    status: str = "pending"
    created_at: str = field(default_factory=_utc_now)
    started_at: str = ""
    finished_at: str = ""
    result: Any = None
    error: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "result": self.result,
            "error": self.error,
            "metadata": dict(self.metadata),
        }


class BackgroundTaskQueue:
    """Small thread-pool queue with task lifecycle tracking."""

    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(max_workers=max(1, int(max_workers)))
        self._records: Dict[str, TaskRecord] = {}
        self._futures: Dict[str, Future] = {}
        self._lock = threading.Lock()

    def submit(
        self,
        name: str,
        fn: Callable[..., Any],
        *args: Any,
        metadata: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> str:
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        record = TaskRecord(
            id=task_id,
            name=str(name or "task"),
            status="pending",
            metadata=dict(metadata or {}),
        )

        def _runner() -> Any:
            with self._lock:
                rec = self._records.get(task_id)
                if rec is not None:
                    rec.status = "running"
                    rec.started_at = _utc_now()
            try:
                value = fn(*args, **kwargs)
                with self._lock:
                    rec = self._records.get(task_id)
                    if rec is not None:
                        rec.status = "completed"
                        rec.finished_at = _utc_now()
                        rec.result = value
                return value
            except Exception as exc:
                with self._lock:
                    rec = self._records.get(task_id)
                    if rec is not None:
                        rec.status = "failed"
                        rec.finished_at = _utc_now()
                        rec.error = str(exc)
                raise

        future = self._executor.submit(_runner)
        with self._lock:
            self._records[task_id] = record
            self._futures[task_id] = future
        return task_id

    def get(self, task_id: str) -> Optional[TaskRecord]:
        with self._lock:
            record = self._records.get(task_id)
            if record is None:
                return None
            return TaskRecord(**record.to_dict())

    def list(self, status: Optional[str] = None) -> List[TaskRecord]:
        with self._lock:
            items = [
                TaskRecord(**record.to_dict()) for record in self._records.values()
            ]
        if status is None:
            return sorted(items, key=lambda item: item.created_at)
        token = str(status).strip().lower()
        return [item for item in items if item.status.lower() == token]

    def cancel(self, task_id: str) -> bool:
        with self._lock:
            future = self._futures.get(task_id)
            record = self._records.get(task_id)
        if future is None:
            return False
        cancelled = future.cancel()
        if cancelled and record is not None:
            with self._lock:
                rec = self._records.get(task_id)
                if rec is not None:
                    rec.status = "cancelled"
                    rec.finished_at = _utc_now()
        return cancelled

    def result(self, task_id: str, timeout: Optional[float] = None) -> Any:
        with self._lock:
            future = self._futures.get(task_id)
        if future is None:
            raise KeyError(f"Unknown task id: {task_id}")
        try:
            return future.result(timeout=timeout)
        except FutureTimeout as exc:
            raise TimeoutError(f"Task {task_id} timed out") from exc

    def shutdown(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=bool(wait), cancel_futures=not bool(wait))
