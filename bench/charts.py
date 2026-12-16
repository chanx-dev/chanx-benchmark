"""Horizontal bar charts as SVG, one file per colour scheme."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

THEMES = {
    "light": {
        "ink": "#0b0b0b",
        "muted": "#52514e",
        "axis": "#c3c2b7",
        "baseline": "#898781",
        "chanx": "#2a78d6",
        "alternative": "#eb6834",
    },
    "dark": {
        "ink": "#f0efec",
        "muted": "#c3c2b7",
        "axis": "#52514e",
        "baseline": "#898781",
        "chanx": "#3987e5",
        "alternative": "#d95926",
    },
}
ROLES = {"baseline": "Baseline", "chanx": "chanx", "alternative": "Alternative"}

WIDTH, LEFT, RIGHT = 760, 210, 130
BAR, PITCH, HEADER, GAP, LEGEND = 14, 22, 24, 10, 30
FONT = 'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12"'


@dataclass(frozen=True)
class Bar:
    label: str
    value: float
    role: str
    text: str


Groups = list[tuple[str, list[Bar]]]


def _bar(x: float, y: float, width: float, fill: str) -> str:
    if width < 8:
        return f'<rect x="{x}" y="{y}" width="{max(width, 1):.1f}" height="{BAR}" fill="{fill}"/>'
    return f'<path d="M{x} {y}h{width - 4:.1f}a4 4 0 0 1 4 4v{BAR - 8}a4 4 0 0 1 -4 4H{x}z" fill="{fill}"/>'


def render(groups: Groups, theme: str) -> str:
    colors = THEMES[theme]
    top = max(bar.value for _, bars in groups for bar in bars) or 1
    scale = (WIDTH - LEFT - RIGHT) / top
    out: list[str] = []

    x = LEFT
    for role in [role for role in ROLES if any(bar.role == role for _, bars in groups for bar in bars)]:
        out.append(f'<rect x="{x}" y="4" width="10" height="10" rx="2" fill="{colors[role]}"/>')
        out.append(f'<text x="{x + 16}" y="13" fill="{colors["muted"]}">{ROLES[role]}</text>')
        x += 16 + len(ROLES[role]) * 7 + 20

    y = LEGEND
    for index, (name, bars) in enumerate(groups):
        if index:
            y += GAP
        if name:
            out.append(
                f'<text x="{LEFT - 8}" y="{y + 15}" text-anchor="end" font-weight="600" fill="{colors["ink"]}">{escape(name)}</text>'
            )
            y += HEADER
        out.append(
            f'<line x1="{LEFT}" y1="{y - 2}" x2="{LEFT}" y2="{y + len(bars) * PITCH - 6}" stroke="{colors["axis"]}"/>'
        )
        for bar in bars:
            width = bar.value * scale
            out.append(
                f'<text x="{LEFT - 8}" y="{y + 11}" text-anchor="end" fill="{colors["muted"]}">{escape(bar.label)}</text>'
            )
            out.append(_bar(LEFT, y, width, colors[bar.role]))
            out.append(
                f'<text x="{LEFT + width + 6:.1f}" y="{y + 11}" fill="{colors["ink"]}">{escape(bar.text)}</text>'
            )
            y += PITCH

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {y}" width="{WIDTH}" height="{y}" {FONT}>\n'
        + "\n".join(out)
        + "\n</svg>\n"
    )


def write(directory: Path, name: str, groups: Groups) -> None:
    for theme in THEMES:
        (directory / f"{name}-{theme}.svg").write_text(render(groups, theme))


def picture(path: str, alt: str) -> str:
    return (
        "<picture>\n"
        f'  <source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg">\n'
        f'  <img alt="{escape(alt)}" src="{path}-light.svg">\n'
        "</picture>\n"
    )
