"""A `Variant` is one server program; a `Target` is a variant with a layer and a thread count chosen."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVERS = ROOT / "servers"

SCENARIOS = ("echo", "fanout", "conns")

# No channel layer: the group is a set in the server's own process.
LOCAL = "local"


@dataclass(frozen=True)
class Variant:
    name: str
    # Also the directory under servers/ that the command runs in.
    lang: str
    # The stack it is compared within, e.g. "python/fastapi"; one baseline per group.
    group: str
    # baseline | chanx | alternative
    role: str
    lib: str
    package: str
    # Adapter in k6/lib/protocols.js.
    protocol: str
    # Relative to servers/<lang>; "{port}" is filled in.
    cmd: tuple[str, ...]
    # Built by `bench build`; a variant without it is skipped.
    artifact: str
    env: dict[str, str] = field(default_factory=dict)
    # Fan-out runs on each; echo and conns on the first.
    layers: tuple[str, ...] = (LOCAL,)
    scenarios: tuple[str, ...] = SCENARIOS
    # A multi-threaded runtime (tokio, Go), limited to one thread unless `--threads all`.
    threaded: bool = False
    note: str = ""

    @property
    def cwd(self) -> Path:
        return SERVERS / self.lang

    @property
    def unavailable(self) -> str | None:
        if (self.cwd / self.artifact).exists():
            return None
        return f"servers/{self.lang}/{self.artifact} is missing: run `uv run bench build {self.lang}`"


@dataclass(frozen=True)
class Target:
    variant: Variant
    layer: str
    # 0 is the runtime's default of one thread per core.
    threads: int = 1
    # Fan-out names carry the layer: "py-chanx-fastapi-redis".
    layered: bool = False

    @property
    def name(self) -> str:
        name = self.variant.name
        if self.layered and self.layer != LOCAL:
            name += f"-{self.layer}"
        if self.threads != 1:
            name += "-mt"
        return name

    @property
    def needs_redis(self) -> bool:
        return self.layer == "redis"


def targets(
    variants: list[Variant],
    scenario: str,
    *,
    langs: list[str] | None = None,
    groups: list[str] | None = None,
    only: list[str] | None = None,
    layers: list[str] | None = None,
    threads: str = "1",
) -> list[Target]:
    """The targets of a scenario. `only` takes shell patterns; `threads` is "1", "all" or "both"."""
    counts = {"1": [1], "all": [0], "both": [1, 0]}[threads]
    out: list[Target] = []
    for variant in variants:
        if scenario not in variant.scenarios:
            continue
        if langs and variant.lang not in langs:
            continue
        if groups and variant.group not in groups:
            continue
        variant_layers = variant.layers if scenario == "fanout" else variant.layers[:1]
        for layer in variant_layers:
            if layers and layer not in layers:
                continue
            for count in counts if variant.threaded else [1]:
                target = Target(variant, layer, count, layered=scenario == "fanout")
                if only and not any(fnmatch.fnmatch(target.name, pattern) for pattern in only):
                    continue
                out.append(target)
    if threads == "all":
        out = [target for target in out if target.variant.threaded]
    return out
