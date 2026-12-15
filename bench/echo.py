"""Echo: closed-loop request and reply, the cost of one message."""

from __future__ import annotations

import statistics
import time
from pathlib import Path
from typing import Any

from bench import k6, results
from bench.server import ResourceSampler, ServerProcess
from bench.variants import Target

WARMUP_SECONDS = 5


def _once(server: ServerProcess, conns: int, payload: int, duration: int) -> dict[str, Any]:
    sampler = ResourceSampler(server.tree(), skip=WARMUP_SECONDS)
    sampler.start()
    summary = k6.run(
        "echo.js",
        server,
        skip=WARMUP_SECONDS,
        CONNS=conns,
        PAYLOAD_BYTES=payload,
        RUN_SECONDS=duration,
        WARMUP_SECONDS=WARMUP_SECONDS,
    )
    usage = sampler.stop()
    total = summary.count("ws_echo_msgs")
    return {
        # Messages are counted inside a shared window of `duration`; k6's own rate spans the whole run.
        "msgs_per_sec": total / duration,
        "msgs_total": total,
        "rtt_mean_ms": summary.value("ws_rtt_mean_ms", "avg"),
        "rtt_p95_ms": summary.value("ws_rtt_coarse_ms", "p(95)"),
        "rtt_p99_ms": summary.value("ws_rtt_coarse_ms", "p(99)"),
        "rtt_max_ms": summary.value("ws_rtt_coarse_ms", "max"),
        "extra_frames": summary.count("ws_extra_frames"),
        "errors": summary.count("ws_errors"),
        "late_conns": summary.count("ws_late_conns"),
        **usage,
        "client_cpu_avg_percent": summary.client_cpu,
        "client_bound": summary.client_bound(usage["cpu_avg_percent"]),
    }


def run(
    targets: list[Target],
    *,
    conns: list[int],
    payloads: list[int],
    duration: int,
    runs: int,
    out_dir: Path,
    override: bool,
    verbose: bool,
) -> int:
    results.prepare(out_dir, override)

    def one(target: Target, server: ServerProcess) -> None:
        k6.run("echo.js", server, CONNS=10, PAYLOAD_BYTES=64, RUN_SECONDS=3)
        cells: dict[str, Any] = {}
        for payload in payloads:
            for count in conns:
                attempts = []
                for _ in range(runs):
                    attempts.append(_once(server, count, payload, duration))
                    time.sleep(1)
                rates = [attempt["msgs_per_sec"] for attempt in attempts]
                chosen = next(a for a in attempts if a["msgs_per_sec"] == statistics.median_low(rates))
                chosen["all_runs_msgs_per_sec"] = [round(rate, 1) for rate in rates]
                label = f"{payload}B@{count}"
                cells[label] = chosen
                print(
                    f"    {label:<12} {chosen['msgs_per_sec']:>10,.0f} msg/s  "
                    f"rtt {chosen['rtt_mean_ms']:.3f}ms  p99 {chosen['rtt_p99_ms']:.0f}ms  "
                    f"cpu {chosen['cpu_avg_percent']:.0f}%  mem {chosen['mem_avg_mb']:.0f}MB"
                    f"{'  [CLIENT-BOUND]' if chosen['client_bound'] else ''}"
                    f"{'  [ERRORS]' if chosen['errors'] else ''}{'  [LATE]' if chosen['late_conns'] else ''}"
                )
        results.write(out_dir, target, cells, duration_s=duration, runs=runs)

    failed = results.measure(targets, verbose, one)
    print(f"\nResults written to {out_dir}/")
    return 1 if failed else 0
