"""The `bench` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from bench import build, conns, echo, fanout, report, results, smoke, versions
from bench.matrix import GROUPS, LANGS, VARIANTS
from bench.variants import ROOT, SCENARIOS, targets


def _selection(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("which servers")
    group.add_argument("--lang", nargs="+", choices=LANGS, metavar="LANG", help=f"one or more of: {', '.join(LANGS)}")
    group.add_argument(
        "--group", nargs="+", choices=GROUPS, metavar="GROUP", help=f"one or more of: {', '.join(GROUPS)}"
    )
    group.add_argument("--only", nargs="+", metavar="PATTERN", help='target names or shell patterns, e.g. "*chanx*"')
    group.add_argument("--layer", nargs="+", choices=["local", "memory", "redis"], help="fan-out layers to include")
    group.add_argument(
        "--threads",
        choices=["1", "all", "both"],
        default="1",
        help="runtime threads of the Go and Rust servers: 1 (default), all cores, or both",
    )
    parser.add_argument("--verbose", action="store_true", help="show the servers' output")


def _measurement(parser: argparse.ArgumentParser, scenario: str) -> None:
    parser.add_argument("-o", "--results-dir", type=Path, default=results.RESULTS, help="default: results/")
    parser.add_argument("--override", action="store_true", help=f"delete the existing {scenario} results first")


def _targets(args: argparse.Namespace, scenario: str) -> list:
    return targets(
        VARIANTS, scenario, langs=args.lang, groups=args.group, only=args.only, layers=args.layer, threads=args.threads
    )


def _list(args: argparse.Namespace) -> int:
    for scenario in SCENARIOS:
        print(f"\n{scenario}")
        for target in _targets(args, scenario):
            variant = target.variant
            status = "" if not variant.unavailable else "  (not built)"
            library = f"{variant.lib} {versions.library(variant)}".strip()
            print(f"  {target.name:<32} {variant.group:<16} {variant.role:<12} {library}{status}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="bench", description="Benchmark chanx against the libraries of its stacks.")
    commands = parser.add_subparsers(dest="command", required=True)

    sub = commands.add_parser("list", help="show the targets of each scenario")
    _selection(sub)

    sub = commands.add_parser("build", help="build the servers of each language")
    sub.add_argument("langs", nargs="*", metavar="LANG", help=f"default: all of {', '.join(LANGS)}")

    sub = commands.add_parser("smoke", help="check that every server does the work")
    _selection(sub)
    sub.add_argument("--subscribers", type=int, default=3)

    sub = commands.add_parser("echo", help="request and reply: throughput and latency")
    _selection(sub)
    _measurement(sub, "echo")
    sub.add_argument("--conns", nargs="+", type=int, default=[50, 200, 1000])
    sub.add_argument("--payloads", nargs="+", type=int, default=[64], help="payload sizes in bytes")
    sub.add_argument("-d", "--duration", type=int, default=10)
    sub.add_argument("-r", "--runs", type=int, default=3)

    sub = commands.add_parser("fanout", help="group broadcast: share of frames delivered")
    _selection(sub)
    _measurement(sub, "fanout")
    sub.add_argument("--subscribers", nargs="+", type=int, default=[100, 500])
    sub.add_argument("--rates", nargs="+", type=int, default=[50, 200], help="publishes per second")
    sub.add_argument("--knee", action="store_true", help="search for the highest rate still delivered in full")
    sub.add_argument("--knee-threshold", type=float, default=0.99)
    sub.add_argument("--payload", type=int, default=64)
    sub.add_argument("-d", "--duration", type=int, default=8)
    sub.add_argument("-r", "--runs", type=int, default=3)

    sub = commands.add_parser("conns", help="idle connections: memory and handshake latency")
    _selection(sub)
    _measurement(sub, "conns")
    sub.add_argument("--conns", nargs="+", type=int, default=[1000, 4000, 8000])
    sub.add_argument("--hold", type=int, default=15)
    sub.add_argument("--ramp", type=int, default=10)

    sub = commands.add_parser("report", help="write RESULTS.md from the result files")
    sub.add_argument("-i", "--results-dir", type=Path, default=results.RESULTS)
    sub.add_argument("-o", "--output", type=Path, default=ROOT / "RESULTS.md")

    args = parser.parse_args()
    if args.command == "list":
        return _list(args)
    if args.command == "build":
        if unknown := set(args.langs) - set(LANGS):
            parser.error(f"unknown language: {', '.join(sorted(unknown))}")
        return build.build(args.langs or LANGS)
    if args.command == "report":
        return report.report(args.results_dir, args.output)
    if args.command == "smoke":
        return smoke.smoke(_targets(args, "echo"), _targets(args, "fanout"), args.subscribers, args.verbose)

    selected = _targets(args, args.command)
    if not selected:
        print("No target matches.")
        return 1
    common = {"out_dir": args.results_dir / args.command, "override": args.override, "verbose": args.verbose}
    if args.command == "echo":
        return echo.run(
            selected, conns=args.conns, payloads=args.payloads, duration=args.duration, runs=args.runs, **common
        )
    if args.command == "fanout":
        return fanout.run(
            selected,
            subscribers=args.subscribers,
            rates=args.rates,
            knee=args.knee,
            knee_threshold=args.knee_threshold,
            payload=args.payload,
            duration=args.duration,
            runs=args.runs,
            **common,
        )
    return conns.run(selected, conns=args.conns, hold=args.hold, ramp=args.ramp, **common)


if __name__ == "__main__":
    sys.exit(main())
