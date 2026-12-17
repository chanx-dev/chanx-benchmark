"""Write RESULTS.md and a page per language from the result files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bench import charts, results
from bench.charts import Bar
from bench.matrix import GROUPS, LANGS, VARIANTS

ROLE_ORDER = {"baseline": 0, "chanx": 1, "alternative": 2}
Results = dict[str, dict[str, Any]]
LANG_TITLES = {"python": "Python", "go": "Go", "rust": "Rust", "js": "JavaScript"}
PAGES = "report"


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


def _rate(cell: dict[str, Any]) -> str:
    return f"{cell['msgs_per_sec']:,.0f}"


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
                f"{_rate(cell)}{' ⚠️' if cell['client_bound'] else ''}{' ❗' if cell['errors'] or cell.get('late_conns') else ''}"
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


def _echo(data: Results, groups: list[str], chart_dir: Path) -> str:
    out = [
        "## Echo\n",
        "Closed-loop request and reply, median of the runs. ⚠️ marks a cell where k6, not the server, was the limit; ❗ one where a connection failed, stalled or joined late.\n",
    ]
    for group in groups:
        rows = _in_group(data, group)
        if not rows:
            continue
        labels = _labels(dict(rows))
        first = labels[0]
        name = f"echo-{group.replace('/', '-')}"
        bars = [
            Bar(target, result["cells"][first]["msgs_per_sec"], result["meta"]["role"], _rate(result["cells"][first]))
            for target, result in rows
            if first in result["cells"]
        ]
        charts.write(chart_dir, name, [("", bars)])
        out += [
            f"### {group}\n",
            f"Messages per second at {first}.\n",
            charts.picture(f"charts/{name}", f"Echo, messages per second at {first}, {group}"),
            _echo_group(rows, labels),
        ]
    return "\n".join(out) if len(out) > 2 else ""


def _knee_rate(knee: dict[str, Any]) -> str:
    return f"{'≥' if knee['load_generator_capped'] else ''}{knee['sustained_fanout_per_sec']:,.0f}"


def _fanout(data: Results, groups: list[str], chart_dir: Path) -> str:
    out = ["## Fan-out\n"]
    matrix = [label for label in _labels(data) if not label.startswith("knee")]
    knees = _labels(data, "knee")
    for group in groups:
        rows = _in_group(data, group)
        if not rows:
            continue
        out.append(f"### {group}\n")
        if knees:
            name = f"knee-{group.replace('/', '-')}"
            bars = [
                Bar(target, knee["sustained_fanout_per_sec"], result["meta"]["role"], _knee_rate(knee))
                for target, result in rows
                if (knee := result["cells"].get(knees[-1]))
            ]
            if bars:
                charts.write(chart_dir, name, [("", bars)])
                out += [
                    f"Messages per second still delivered in full ({knees[-1]}); ≥ marks a rate the load generator could not exceed.\n",
                    charts.picture(
                        f"charts/{name}", f"Fan-out, messages per second still delivered in full, {knees[-1]}, {group}"
                    ),
                ]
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
                body.append(
                    [
                        f"`{name}`",
                        result["meta"]["layer"],
                        _knee_rate(knee),
                        f"{knee['achieved_publish_per_sec']:,.0f}",
                        limit,
                    ]
                )
            if body:
                body.sort(key=lambda row: -float(re.sub(r"[^\d.]", "", row[2]) or 0))
                out += [
                    f"Highest rate still delivered in full ({label}).\n",
                    _table(["target", "layer", "msg/s delivered", "publishes/s", "limited by"], body),
                ]
    return "\n".join(out) if len(out) > 1 else ""


def _conns(data: Results, groups: list[str]) -> str:
    out = [
        "## Connections\n",
        "Idle connections: memory per connection from a fit across the counts, and handshake latency at the largest.\n",
    ]
    for group in groups:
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
    return "\n".join(out) if len(out) > 2 else ""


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


def _pick(data: Results, variant: str, layer: str | None = None) -> dict[str, Any] | None:
    for result in data.values():
        meta = result["meta"]
        if meta["variant"] == variant and meta["threads"] == 1 and layer in (None, meta["layer"]):
            return result
    return None


def _group_baseline(data: Results, group: str) -> dict[str, Any] | None:
    return next((result for _, result in _in_group(data, group) if result["meta"]["role"] == "baseline"), None)


def _summary(echo: Results, fanout: Results, conns: Results, chart_dir: Path) -> str:
    label = _labels(echo)[0]
    matrix = [cell for cell in _labels(fanout) if not cell.startswith("knee")]
    knees = _labels(fanout, "knee")
    heavy, knee = (matrix[-1] if matrix else None), (knees[-1] if knees else None)
    body, fan_body, echo_bars, knee_bars = [], [], [], []
    for group in GROUPS:
        for name, result in _in_group(echo, group):
            meta, cell = result["meta"], result["cells"].get(label)
            base = _group_baseline(echo, group)
            if meta["role"] != "chanx" or meta["threads"] != 1 or not cell or not base or label not in base["cells"]:
                continue
            ratio = f"{cell['msgs_per_sec'] / base['cells'][label]['msgs_per_sec'] * 100:.0f}%"
            layers = [_pick(fanout, name, layer) for layer in ("memory", "redis")]
            delivered = [
                f"{found['cells'][heavy]['delivery_ratio'] * 100:.0f}%" if found and heavy in found["cells"] else ""
                for found in layers
            ]
            sustained = [
                _knee_rate(found["cells"][knee]) if found and knee in found["cells"] else "" for found in layers
            ]
            mine, theirs = _pick(conns, name), _pick(conns, base["meta"]["variant"])
            memory = (
                f"{mine['meta']['kb_per_conn']:.1f} / {theirs['meta']['kb_per_conn']:.1f} KB" if mine and theirs else ""
            )
            body.append([group, _library(meta), meta["toolchain"], _rate(cell), ratio, memory])
            fan_body.append([group, _library(meta), *delivered, *sustained])
            base_rate = base["cells"][label]["msgs_per_sec"]
            echo_bars.append(
                (
                    group,
                    [
                        Bar(
                            other["meta"]["lib"],
                            other["cells"][label]["msgs_per_sec"],
                            other["meta"]["role"],
                            _rate(other["cells"][label])
                            + (
                                ""
                                if other is base
                                else f" ({other['cells'][label]['msgs_per_sec'] / base_rate * 100:.0f}%)"
                            ),
                        )
                        for _, other in _in_group(echo, group)
                        if other["meta"]["threads"] == 1 and label in other["cells"]
                    ],
                )
            )
            bars = [
                Bar(
                    f"{found['meta']['lib']}, {found['meta']['layer']}",
                    found["cells"][knee]["sustained_fanout_per_sec"],
                    found["meta"]["role"],
                    _knee_rate(found["cells"][knee]),
                )
                for _, found in _in_group(fanout, group)
                if found["meta"]["threads"] == 1 and knee in found["cells"]
            ]
            if bars:
                knee_bars.append((group, bars))
    if not body:
        return ""
    out = [
        "## chanx on each stack\n",
        f"Echo at {label}. “Of baseline” compares chanx with the same framework's WebSocket API written by hand; "
        "memory per connection is chanx / baseline.\n",
        _table(["stack", "library", "runtime", "echo msg/s", "of baseline", "per connection"], body, text=3),
        f"Every library of each stack at {label}, in messages per second, with its share of the baseline.\n",
    ]
    charts.write(chart_dir, "summary-echo", echo_bars)
    out.append(
        charts.picture(
            f"{PAGES}/charts/summary-echo", f"Echo messages per second at {label}, every library on each stack"
        )
    )
    if knee_bars:
        charts.write(chart_dir, "summary-knee", knee_bars)
        out += [
            "### Fan-out\n",
            f"Share of owed frames delivered at {heavy}, and the highest rate still delivered in full ({knee}, msg/s). "
            "≥ marks a rate the load generator could not exceed.\n",
            _table(
                [
                    "stack",
                    "library",
                    *[f"delivered, {layer}" for layer in ("memory", "redis")],
                    *[f"knee, {layer}" for layer in ("memory", "redis")],
                ],
                fan_body,
            ),
            charts.picture(
                f"{PAGES}/charts/summary-knee",
                f"Fan-out messages per second still delivered in full, {knee}, every library and layer on each stack",
            ),
        ]
    return "\n".join(out)


def report(root: Path, out: Path) -> int:
    echo, fanout, conns = (results.load(scenario, root) for scenario in ("echo", "fanout", "conns"))
    if not (echo or fanout or conns):
        print(f"No results under {root}/.")
        return 1
    pages = out.parent / PAGES
    chart_dir = pages / "charts"
    chart_dir.mkdir(parents=True, exist_ok=True)
    for stale in [*pages.glob("*.md"), *chart_dir.glob("*.svg")]:
        stale.unlink()

    environment = _environment([echo, fanout, conns])
    links = []
    for lang in LANGS:
        groups = [group for group in GROUPS if any(v.group == group and v.lang == lang for v in VARIANTS)]
        sections = [_echo(echo, groups, chart_dir), _fanout(fanout, groups, chart_dir), _conns(conns, groups)]
        if not any(sections):
            continue
        title = LANG_TITLES.get(lang, lang)
        page = [
            f"# {title} results\n",
            f"Generated by `uv run bench report`. The summary across languages is in [RESULTS.md](../{out.name}); method and caveats are in [README.md](../README.md).\n",
            environment,
            *[section for section in sections if section],
        ]
        (pages / f"{lang}.md").write_text("\n".join(page))
        links.append(f"- [{title}]({PAGES}/{lang}.md): {', '.join(f'`{group}`' for group in groups)}")

    parts = [
        "# Results\n",
        "Generated by `uv run bench report`. Method and caveats are in [README.md](README.md).\n",
        environment,
    ]
    if echo:
        parts.append(_summary(echo, fanout, conns, chart_dir))
    parts += [
        "## By language\n",
        "Every target of a stack, with the baseline and the alternatives: echo, fan-out and connections.\n",
        "\n".join(links) + "\n",
    ]
    out.write_text("\n".join(parts))
    print(f"Wrote {out} and {pages}/")
    return 0
