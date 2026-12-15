"""Run a k6 script against a server and read its summary."""

from __future__ import annotations

import json
import os
import subprocess
from functools import cache
from typing import Any

import psutil

from bench.server import ResourceSampler, ServerProcess
from bench.variants import ROOT

CORES = psutil.cpu_count() or 1


class Summary:
    """The metrics of one k6 run, and the CPU k6 used."""

    def __init__(self, data: dict[str, Any], client: dict[str, float], stderr: str):
        self.metrics = data["metrics"]
        self.client_cpu = client["cpu_avg_percent"]
        self.stderr = stderr

    def value(self, metric: str, key: str, default: float = 0.0) -> float:
        return float(self.metrics.get(metric, {}).get("values", {}).get(key, default))

    def count(self, metric: str) -> float:
        return self.value(metric, "count")

    def client_bound(self, server_cpu: float) -> bool:
        """Whether k6 used most of the cores the server left it, and so was the limit."""
        spare = max(1.0, CORES - max(1.0, server_cpu / 100))
        return self.client_cpu > 0.70 * spare * 100


def run(script: str, server: ServerProcess, skip: float = 0.0, **env: object) -> Summary:
    settings = {
        "WS_BASE": server.ws_base,
        "PROTOCOL": server.target.variant.protocol,
        **{key: str(value) for key, value in env.items()},
    }
    proc = subprocess.Popen(
        ["k6", "run", "--quiet", str(ROOT / "k6" / script)],
        cwd=ROOT,
        env={**os.environ, **settings},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    sampler = ResourceSampler([psutil.Process(proc.pid)], skip=skip)
    sampler.start()
    stdout, stderr = proc.communicate()
    client = sampler.stop()
    if proc.returncode != 0:
        raise RuntimeError(f"k6 exited {proc.returncode}: {stderr.decode(errors='replace').strip()[-400:]}")
    return Summary(json.loads(stdout), client, stderr.decode(errors="replace"))


@cache
def version() -> str:
    try:
        out = subprocess.run(["k6", "version"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return out.split()[1] if len(out.split()) > 1 else out.strip()
