"""Connections: memory per idle connection (the slope of a fit across counts) and handshake latency."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from bench import k6, results
from bench.server import ResourceSampler, ServerProcess
from bench.variants import Target

# macOS's ephemeral port range: one client holds about 16k connections to one server port.
EPHEMERAL_PORT_CEILING = 16_000


def linear_fit(points: list[tuple[int, float]]) -> tuple[float, float]:
    """Least-squares slope and intercept of RSS (MB) against connection count."""
    n = len(points)
    if n < 2:
        return 0.0, points[0][1] if points else 0.0
    sx = sum(x for x, _ in points)
    sy = sum(y for _, y in points)
    sxx = sum(x * x for x, _ in points)
    sxy = sum(x * y for x, y in points)
    denominator = n * sxx - sx * sx
    if denominator == 0:
        return 0.0, sy / n
    slope = (n * sxy - sx * sy) / denominator
    return slope, (sy - slope * sx) / n


def _idle_rss_mb(server: ServerProcess) -> float:
    sampler = ResourceSampler(server.tree())
    sampler.start()
    time.sleep(2)
    return sampler.stop()["mem_avg_mb"]


def run(
    targets: list[Target], *, conns: list[int], hold: int, ramp: int, out_dir: Path, override: bool, verbose: bool
) -> int:
    if over := [count for count in conns if count > EPHEMERAL_PORT_CEILING]:
        print(
            f"warning: {over} is past the ~{EPHEMERAL_PORT_CEILING} ephemeral ports one client has "
            "for one server port; those cells will fail for a reason that is not the server.\n"
        )
    results.prepare(out_dir, override)

    def one(target: Target, server: ServerProcess) -> None:
        baseline = _idle_rss_mb(server)
        print(f"    idle baseline  {baseline:.1f} MB")
        cells: dict[str, Any] = {}
        points: list[tuple[int, float]] = []
        for count in conns:
            sampler = ResourceSampler(server.tree())
            sampler.start()
            summary = k6.run("conns.js", server, CONNS=count, HOLD_SECONDS=hold, RAMP_SECONDS=ramp)
            usage = sampler.stop()
            opened = summary.count("ws_opened")
            peak = usage["mem_peak_mb"]
            cells[str(count)] = {
                "requested": count,
                "opened": opened,
                "failed": summary.count("ws_failed"),
                "peak_mem_mb": peak,
                "connect_avg_ms": summary.value("ws_connect_ms", "avg"),
                "connect_p99_ms": summary.value("ws_connect_ms", "p(99)"),
                "cpu_avg_percent": usage["cpu_avg_percent"],
                "client_cpu_avg_percent": summary.client_cpu,
            }
            if opened >= count * 0.99:
                points.append((int(opened), peak))
            print(
                f"    {count:>6} conns   opened {opened:>6.0f}  failed {cells[str(count)]['failed']:>4.0f}  "
                f"mem {peak:>6.1f} MB  connect p99 {cells[str(count)]['connect_p99_ms']:>4.0f}ms  "
                f"cpu {usage['cpu_avg_percent']:.0f}%"
            )
            time.sleep(2)

        slope, intercept = linear_fit(points)
        print(f"    marginal cost  {slope * 1024:.1f} KB/connection")
        results.write(
            out_dir,
            target,
            cells,
            hold_s=hold,
            ramp_s=ramp,
            idle_baseline_mb=baseline,
            kb_per_conn=slope * 1024,
            fit_intercept_mb=intercept,
            fit_points=len(points),
        )

    failed = results.measure(targets, verbose, one)
    print(f"\nResults written to {out_dir}/")
    return 1 if failed else 0
