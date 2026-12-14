"""The gate: every server answers a request with its payload and delivers a broadcast to the whole group."""

from __future__ import annotations

from bench import k6
from bench.server import ServerProcess, why_not
from bench.variants import Target


def _echo(server: ServerProcess) -> str | None:
    summary = k6.run("smoke.js", server, CHECK="echo")
    if summary.count("smoke_reply_ok") == 1:
        return None
    return f"no matching reply to an echo request. {summary.stderr.strip()[-300:]}"


def _broadcast(server: ServerProcess, subscribers: int) -> str | None:
    summary = k6.run("smoke.js", server, CHECK="broadcast", SUBSCRIBERS=subscribers)
    got = int(summary.count("smoke_delivered"))
    if got == subscribers and not summary.count("smoke_mismatch"):
        return None
    return f"a broadcast reached {got} of {subscribers} connections. {summary.stderr.strip()[-300:]}"


def smoke(echo: list[Target], fanout: list[Target], subscribers: int, verbose: bool) -> int:
    checks = [(target, "echo") for target in echo] + [(target, "broadcast") for target in fanout]
    width = max((len(target.name) for target, _ in checks), default=0) + 2
    failures: list[str] = []
    passed = 0

    for target, check in checks:
        print(f"  {check:<10}{target.name:<{width}}", end="", flush=True)
        if reason := why_not(target):
            print(f"SKIP  {reason}")
            continue
        try:
            with ServerProcess(target, verbose) as server:
                problem = _echo(server) if check == "echo" else _broadcast(server, subscribers)
        except Exception as exc:
            problem = str(exc)
        if problem:
            failures.append(f"{check} {target.name}: {problem}")
            print(f"FAIL  {problem}")
        else:
            passed += 1
            print("ok")

    if failures:
        print("\nFailures:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    if not passed:
        print("\nNothing was checked: every target was skipped.")
        return 1
    print(f"\nAll {passed} checks passed. Safe to benchmark.")
    return 0
