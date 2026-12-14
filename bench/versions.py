"""The library and runtime versions that were measured, from each language's lockfile and toolchain."""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from functools import cache

from bench.variants import SERVERS, Variant


@cache
def _locked(lang: str) -> dict[str, str]:
    root = SERVERS / lang
    try:
        if lang == "python":
            lock = tomllib.loads((root / "uv.lock").read_text())
            return {package["name"]: package["version"] for package in lock["package"] if "version" in package}
        if lang == "rust":
            lock = tomllib.loads((root / "Cargo.lock").read_text())
            return {package["name"]: package["version"] for package in lock["package"]}
        if lang == "go":
            pairs = re.findall(r"^\s*(?:require\s+)?(\S+)\s+v(\S+)", (root / "go.mod").read_text(), re.M)
            return dict(pairs)
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        pass
    return {}


def library(variant: Variant) -> str:
    """The locked version of a variant's library, or ""."""
    if variant.lang == "js":
        try:
            manifest = SERVERS / "js" / "node_modules" / variant.package / "package.json"
            return str(json.loads(manifest.read_text())["version"])
        except (OSError, KeyError, json.JSONDecodeError):
            return ""
    return _locked(variant.lang).get(variant.package, "")


TOOLCHAINS = {
    "python": [".venv/bin/python", "--version"],
    "go": ["go", "version"],
    "rust": ["rustc", "--version"],
    "js": ["node", "--version"],
}


@cache
def toolchain(lang: str) -> str:
    """E.g. "Python 3.14.2"."""
    cmd = TOOLCHAINS[lang]
    try:
        out = subprocess.run(cmd, cwd=SERVERS / lang, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
    if lang == "go":
        return out.removeprefix("go version ").split()[0].replace("go", "Go ", 1)
    if lang == "js":
        return f"Node {out.removeprefix('v')}"
    if lang == "rust":
        return " ".join(out.split()[:2])
    return out
