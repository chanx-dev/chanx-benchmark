"""Result files: one JSON per target and scenario, under results/<scenario>/."""

from __future__ import annotations

import json
import platform
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from bench import k6, versions
from bench.server import ServerProcess, why_not
from bench.variants import ROOT, Target

RESULTS = ROOT / "results"


def meta(target: Target, **settings: object) -> dict[str, Any]:
    variant = target.variant
    return {
        "target": target.name,
        "variant": variant.name,
        "lang": variant.lang,
        "group": variant.group,
        "role": variant.role,
        "lib": variant.lib,
        "lib_version": versions.library(variant),
        "toolchain": versions.toolchain(variant.lang),
        "protocol": variant.protocol,
        "layer": target.layer,
        "threads": target.threads if variant.threaded else 1,
        "date": date.today().isoformat(),
        "platform": f"{platform.system()} {platform.machine()}",
        "cpu_count": k6.CORES,
        "k6": k6.version(),
        **settings,
    }


def prepare(out_dir: Path, override: bool) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if override:
        for stale in out_dir.glob("*.json"):
            stale.unlink()


def write(out_dir: Path, target: Target, cells: dict[str, Any], **settings: object) -> None:
    path = out_dir / f"{target.name}.json"
    # Cells a run did not measure are kept.
    if path.exists():
        cells = {**json.loads(path.read_text()).get("cells", {}), **cells}
    path.write_text(json.dumps({"meta": meta(target, **settings), "cells": cells}, indent=2) + "\n")


def load(scenario: str, root: Path = RESULTS) -> dict[str, dict[str, Any]]:
    """The results of a scenario, by target name."""
    return {path.stem: json.loads(path.read_text()) for path in sorted((root / scenario).glob("*.json"))}


def measure(targets: list[Target], verbose: bool, one: Callable[[Target, ServerProcess], None]) -> list[str]:
    """Run `one` against each target in turn; returns the names of those that failed."""
    failed: list[str] = []
    for target in targets:
        print(f"\n{target.name}")
        if reason := why_not(target):
            print(f"    SKIPPED: {reason}")
            continue
        try:
            with ServerProcess(target, verbose) as server:
                one(target, server)
        except Exception as exc:
            print(f"    FAILED: {exc}")
            failed.append(target.name)
    return failed
