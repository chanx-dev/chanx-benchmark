"""Write RESULTS.md from the result files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bench import results
from bench.matrix import GROUPS

ROLE_ORDER = {"baseline": 0, "chanx": 1, "alternative": 2}
Results = dict[str, dict[str, Any]]


def _table(head: list[str], rows: list[list[str]], text: int = 2) -> str:
    align = ["---"] * text + ["---:"] * (len(head) - text)
    return "\n".join("| " + " | ".join(line) + " |" for line in [head, align, *rows]) + "\n"


def _numbers(label: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", label))


def _labels(data: Results, prefix: str = "") -> list[str]:
    labels = {label for result in data.values() for label in result["cells"] if label.startswith(prefix)}
    return sorted(labels, key=_numbers)


def _in_group(data: Results, group: str) -> list[tuple[str, dict[str, Any]]]:
    rows = [(name, result) for name, result in data.items() if result["meta"]["group"] == group]
    return sorted(rows, key=lambda row: (row[1]["meta"]["threads"] != 1, ROLE_ORDER[row[1]["meta"]["role"]], row[0]))


def _library(meta: dict[str, Any]) -> str:
    return f"{meta['lib']} {meta['lib_version']}".strip()


def _baseline(rows: list[tuple[str, dict[str, Any]]], meta: dict[str, Any]) -> dict[str, Any] | None:
    for _, result in rows:
        if result["meta"]["role"] == "baseline" and result["meta"]["threads"] == meta["threads"]:
            return result
    return None


def _echo_group(rows: list[tuple[str, dict[str, Any]]], labels: list[str]) -> str:
    first, last = labels[0], labels[-1]
    head = [
        "target",
        "library",
        *[f"msg/s {label}" for label in labels],
        "of baseline",
        f"mean RTT {first}",
        f"p99 {last}",
        "CPU",
        "memory",
    ]
    body = []
    for name, result in rows:
        cells, meta = result["cells"], result["meta"]
        base = _baseline(rows, meta)
        rates = []
        for label in labels:
            cell = cells.get(label)
            rates.append(
                f"{cell['msgs_per_sec']:,.0f}{' ⚠️' if cell['client_bound'] else ''}{' ❗' if cell['errors'] or cell.get('late_conns') else ''}"
                if cell
                else ""
            )
        ratio = ""
        if base and first in cells and first in base["cells"]:
            ratio = f"{cells[first]['msgs_per_sec'] / base['cells'][first]['msgs_per_sec'] * 100:.0f}%"
        body.append(
            [
                f"`{name}`",
                _library(meta),
                *rates,
                ratio,
                f"{cells[first]['rtt_mean_ms']:.2f} ms" if first in cells else "",
                f"{cells[last]['rtt_p99_ms']:.0f} ms" if last in cells else "",
                f"{cells[first]['cpu_avg_percent']:.0f}%" if first in cells else "",
                f"{cells[last]['mem_avg_mb']:.0f} MB" if last in cells else "",
            ]
        )
    return _table(head, body)


def _echo(data: Results) -> str:
    out = [
        "## Echo\n",
        "Closed-loop request and reply, median of the runs. ⚠️ marks a cell where k6, not the server, was the limit; ❗ one where a connection failed, stalled or joined late.\n",
    ]
    for group in GROUPS:
        rows = _in_group(data, group)
        if rows:
            labels = _labels({name: result for name, result in rows})
            out += [f"### {group}\n", _echo_group(rows, labels)]

    chanx = [(name, result) for name, result in data.items() if result["meta"]["role"] == "chanx"]
    if len(chanx) > 1:
        label = _labels(dict(chanx))[0]
        body = []
        for name, result in sorted(chanx, key=lambda row: -row[1]["cells"].get(label, {}).get("msgs_per_sec", 0)):
            cell, meta = result["cells"].get(label), result["meta"]
            base = _baseline(_in_group(data, meta["group"]), meta)
            if not cell:
                continue
            ratio = (
                f"{cell['msgs_per_sec'] / base['cells'][label]['msgs_per_sec'] * 100:.0f}%"
                if base and label in base["cells"]
                else ""
            )
            body.append(
                [
                    f"`{name}`",
                    _library(meta),
                    meta["toolchain"],
                    f"{cell['msgs_per_sec']:,.0f}",
                    ratio,
                    f"{cell['rtt_mean_ms']:.2f} ms",
                ]
            )
        out += [
            f"### chanx across languages ({label})\n",
            _table(["target", "library", "runtime", "msg/s", "of its baseline", "mean RTT"], body, text=3),
        ]
    return "\n".join(out)


def _fanout(data: Results) -> str:
    out = ["## Fan-out\n"]
    matrix = [label for label in _labels(data) if not label.startswith("knee")]
    knees = _labels(data, "knee")
    for group in GROUPS:
        rows = _in_group(data, group)
        if not rows:
            continue
        out.append(f"### {group}\n")
        if matrix:
            body = []
            for name, result in rows:
                cells = result["cells"]
                body.append(
                    [
                        f"`{name}`",
                        result["meta"]["layer"],
                        *[f"{cells[label]['delivery_ratio'] * 100:.0f}%" if label in cells else "" for label in matrix],
                    ]
                )
            out += [
                "Share of owed frames delivered, one publisher at a fixed rate.\n",
                _table(["target", "layer", *matrix], body),
            ]
        for label in knees:
            body = []
            for name, result in rows:
                knee = result["cells"].get(label)
                if not knee:
                    continue
                limit = (
                    "load generator"
                    if knee["load_generator_capped"]
                    else "publisher back-pressure"
                    if knee["publisher_backpressured"]
                    else "server"
                )
                rate = f"{'≥' if knee['load_generator_capped'] else ''}{knee['sustained_fanout_per_sec']:,.0f}"
                body.append(
                    [f"`{name}`", result["meta"]["layer"], rate, f"{knee['achieved_publish_per_sec']:,.0f}", limit]
                )
            if body:
                body.sort(key=lambda row: -float(re.sub(r"[^\d.]", "", row[2]) or 0))
                out += [
                    f"Highest rate still delivered in full ({label}).\n",
                    _table(["target", "layer", "msg/s delivered", "publishes/s", "limited by"], body),
                ]
    return "\n".join(out)


def _conns(data: Results) -> str:
    out = [
        "## Connections\n",
        "Idle connections: memory per connection from a fit across the counts, and handshake latency at the largest.\n",
    ]
    for group in GROUPS:
        rows = _in_group(data, group)
        if not rows:
            continue
        body = []
        for name, result in rows:
            meta = result["meta"]
            largest = result["cells"][max(result["cells"], key=int)]
            body.append(
                [
                    f"`{name}`",
                    _library(meta),
                    f"{meta['idle_baseline_mb']:.0f} MB",
                    f"{meta['kb_per_conn']:.1f} KB" if meta["fit_points"] > 1 else "",
                    f"{largest['connect_p99_ms']:.0f} ms",
                    f"{largest['failed']:.0f}",
                ]
            )
        out += [
            f"### {group}\n",
            _table(["target", "library", "idle", "per connection", "connect p99", "failed"], body),
        ]
    return "\n".join(out)


def _environment(everything: list[Results]) -> str:
    metas = [result["meta"] for data in everything for result in data.values()]
    if not metas:
        return ""
    latest = max(metas, key=lambda meta: meta["date"])
    toolchains = sorted({meta["toolchain"] for meta in metas if meta["toolchain"]})
    rows = [
        ["Measured", latest["date"]],
        ["Machine", f"{latest['platform']}, {latest['cpu_count']} cores"],
        ["Load generator", f"k6 {latest['k6']}"],
        ["Runtimes", ", ".join(toolchains)],
    ]
    return "\n".join("| " + " | ".join(row) + " |" for row in [["", ""], ["---", "---"], *rows]) + "\n"


def report(root: Path, out: Path) -> int:
    echo, fanout, conns = (results.load(scenario, root) for scenario in ("echo", "fanout", "conns"))
    if not (echo or fanout or conns):
        print(f"No results under {root}/.")
        return 1
    parts = [
        "# Results\n",
        "Generated by `uv run bench report`. Method and caveats are in [README.md](README.md).\n",
        _environment([echo, fanout, conns]),
    ]
    if echo:
        parts.append(_echo(echo))
    if fanout:
        parts.append(_fanout(fanout))
    if conns:
        parts.append(_conns(conns))
    out.write_text("\n".join(parts))
    print(f"Wrote {out}")
    return 0
