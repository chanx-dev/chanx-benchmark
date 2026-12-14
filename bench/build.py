"""Build the servers of each language from its lockfile."""

from __future__ import annotations

import os
import shutil
import subprocess

from bench.variants import SERVERS

# Run in servers/<lang>.
STEPS: dict[str, list[list[str]]] = {
    "python": [["uv", "sync", "--frozen"]],
    "go": [["go", "build", "-o", "bin/", "./cmd/..."]],
    "rust": [["cargo", "build", "--release", "--locked"]],
    "js": [["pnpm", "install", "--frozen-lockfile"], ["pnpm", "build"]],
}


def build(langs: list[str]) -> int:
    # The harness's own virtualenv is not the Python servers'.
    env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    failed: list[str] = []
    for lang in langs:
        print(f"\n{lang}")
        for step in STEPS[lang]:
            if shutil.which(step[0]) is None:
                print(f"    SKIPPED: {step[0]} is not installed")
                failed.append(lang)
                break
            print(f"    $ {' '.join(step)}")
            if subprocess.run(step, cwd=SERVERS / lang, env=env).returncode != 0:
                print("    FAILED")
                failed.append(lang)
                break
    if failed:
        print(f"\nNot built: {', '.join(failed)}. Their variants will be skipped.")
        return 1
    return 0
