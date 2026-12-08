"""Prometheus-style metrics (strictly no tenant_id label cardinality)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class WorkerMetrics:
    """In-memory / Prometheus-compatible counters and histograms."""

    jobs_processed_total: dict[str, int] = field(default_factory=dict)
    stage_latency_ms: list[float] = field(default_factory=list)
    triton_errors_total: int = 0

    def inc_job(self, status: str) -> None:
        self.jobs_processed_total[status] = self.jobs_processed_total.get(status, 0) + 1

    def observe_latency(self, ms: float) -> None:
        self.stage_latency_ms.append(ms)

    def inc_triton_error(self) -> None:
        self.triton_errors_total += 1
