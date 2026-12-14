"""Fan-out: one publisher at a fixed rate, N subscribers in one group; measures the share of frames delivered."""

from __future__ import annotations

import math
import statistics
import time
from pathlib import Path
from typing import Any

from bench import k6, results
from bench.server import ResourceSampler, ServerProcess
from bench.variants import Target

# One k6 publisher tops out near 850 publishes/s (setInterval's 1 ms floor); at or above
# this rate the load generator is the limit.
PUBLISHER_CEILING = 700.0


def scheduled_rate(requested: int) -> float:
    """The rate k6/fanout.js schedules: whole-millisecond intervals, so 400/s becomes 333/s."""
    if requested <= 0:
        return 0.0
    return 1000 / max(1, math.floor(1000 / requested + 0.5))


def _once(server: ServerProcess, subscribers: int, rate: int, payload: int, duration: int) -> dict[str, Any]:
    sampler = ResourceSampler(server.tree())
    sampler.start()
    summary = k6.run(
        "fanout.js", server, SUBSCRIBERS=subscribers, PUBLISH_RATE=rate, PAYLOAD_BYTES=payload, RUN_SECONDS=duration
    )
    usage = sampler.stop()
    published = summary.count("ws_published")
    delivered = summary.count("ws_delivered")
    owed = published * subscribers
    return {
        "published": published,
        "delivered": delivered,
        "owed": owed,
        "delivery_ratio": delivered / owed if owed else 0.0,
        "delivered_per_sec": delivered / duration,
        "latency_avg_ms": summary.value("ws_fanout_latency_ms", "avg"),
        "latency_p95_ms": summary.value("ws_fanout_latency_ms", "p(95)"),
        "latency_p99_ms": summary.value("ws_fanout_latency_ms", "p(99)"),
        "latency_max_ms": summary.value("ws_fanout_latency_ms", "max"),
        "errors": summary.count("ws_errors"),
        **usage,
        "client_cpu_avg_percent": summary.client_cpu,
    }


def _knee(server: ServerProcess, subscribers: int, payload: int, duration: int, threshold: float) -> dict[str, Any]:
    """Search for the highest publish rate still delivered in full: double until it fails, then bisect twice."""

    def probe(rate: int) -> dict[str, Any]:
        record = _once(server, subscribers, rate, payload, duration)
        print(
            f"      probe {rate:>5}/s -> {record['delivery_ratio'] * 100:5.1f}% "
            f"({record['delivered_per_sec']:,.0f} msg/s out)"
        )
        time.sleep(1)
        return record

    low = high = 0
    best: dict[str, Any] | None = None
    rate = 25
    while True:
        record = probe(rate)
        if record["delivery_ratio"] < threshold:
            high = rate
            break
        low, best = rate, record
        if scheduled_rate(rate) >= 1000:
            break
        rate *= 2
    for _ in range(2):
        if not high or high - low <= max(10, low // 10):
            break
        middle = (low + high) // 2
        record = probe(middle)
        if record["delivery_ratio"] >= threshold:
            low, best = middle, record
        else:
            high = middle

    # Never failing up to the publisher's ceiling means k6 ran out, and the figure is a
    # floor. Falling short of the scheduled rate below it is the server's back-pressure.
    achieved = (best or {}).get("published", 0) / duration
    short = bool(low and achieved < scheduled_rate(low) * 0.9)
    capped = not high and achieved >= PUBLISHER_CEILING
    return {
        "subscribers": subscribers,
        "max_sustained_rate_requested": low,
        "scheduled_publish_per_sec": scheduled_rate(low),
        "achieved_publish_per_sec": achieved,
        "sustained_fanout_per_sec": (best or {}).get("delivered", 0) / duration,
        "first_failing_rate": high,
        "threshold": threshold,
        "load_generator_capped": capped,
        "publisher_backpressured": short and not capped,
        **({"at_max": best} if best else {}),
    }


def run(
    targets: list[Target],
    *,
    subscribers: list[int],
    rates: list[int],
    knee: bool,
    knee_threshold: float,
    payload: int,
    duration: int,
    runs: int,
    out_dir: Path,
    override: bool,
    verbose: bool,
) -> int:
    results.prepare(out_dir, override)

    def matrix(server: ServerProcess) -> dict[str, Any]:
        cells: dict[str, Any] = {}
        for count in subscribers:
            for rate in rates:
                attempts = []
                for _ in range(runs):
                    attempts.append(_once(server, count, rate, payload, duration))
                    time.sleep(1)
                ratios = [attempt["delivery_ratio"] for attempt in attempts]
                chosen = next(a for a in attempts if a["delivery_ratio"] == statistics.median_low(ratios))
                label = f"{count}sub@{rate}/s"
                cells[label] = chosen
                print(
                    f"    {label:<14} {chosen['delivered_per_sec']:>9,.0f} msg/s out  "
                    f"delivered {chosen['delivery_ratio'] * 100:5.1f}%  "
                    f"lat {chosen['latency_avg_ms']:.1f}ms  p99 {chosen['latency_p99_ms']:.0f}ms  "
                    f"cpu {chosen['cpu_avg_percent']:.0f}%"
                )
        return cells

    def knees(server: ServerProcess) -> dict[str, Any]:
        cells: dict[str, Any] = {}
        for count in subscribers:
            print(f"    knee search, {count} subscribers")
            found = _knee(server, count, payload, duration, knee_threshold)
            cells[f"knee@{count}sub"] = found
            flag = ""
            if found["load_generator_capped"]:
                flag = "  [LOAD GENERATOR CAPPED: a floor, not a ceiling]"
            elif found["publisher_backpressured"]:
                flag = "  [server back-pressured the publisher]"
            print(
                f"    -> {found['achieved_publish_per_sec']:,.0f} pub/s = "
                f"{found['sustained_fanout_per_sec']:,.0f} msg/s fan-out at "
                f">={knee_threshold * 100:.0f}% delivery{flag}"
            )
        return cells

    def one(target: Target, server: ServerProcess) -> None:
        cells = knees(server) if knee else matrix(server)
        results.write(out_dir, target, cells, duration_s=duration, runs=runs, payload_bytes=payload)

    failed = results.measure(targets, verbose, one)
    print(f"\nResults written to {out_dir}/")
    return 1 if failed else 0
