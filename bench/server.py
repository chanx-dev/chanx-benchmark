"""Start and stop a server under test, and sample the CPU and memory of a process tree."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import psutil

from bench.variants import LOCAL, Target

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6399")

# Would change what a server does if inherited: chanx picks its Django defaults from
# DJANGO_SETTINGS_MODULE alone.
SCRUBBED = ("DJANGO_SETTINGS_MODULE", "VIRTUAL_ENV", "PYTHONPATH", "GOMAXPROCS", "TOKIO_WORKER_THREADS")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def redis_reachable(url: str = REDIS_URL) -> bool:
    parsed = urlparse(url)
    try:
        with socket.create_connection((parsed.hostname or "127.0.0.1", parsed.port or 6379), timeout=1):
            return True
    except OSError:
        return False


def why_not(target: Target) -> str | None:
    """Why a target cannot run here, or None."""
    if reason := target.variant.unavailable:
        return reason
    if target.needs_redis and not redis_reachable():
        return f"no Redis at {REDIS_URL}: run `docker compose up -d`, or set REDIS_URL"
    return None


class ServerProcess:
    """A server under test on a free port, for the length of a `with` block."""

    def __init__(self, target: Target, verbose: bool = False):
        self.target = target
        self.verbose = verbose
        self.port = free_port()
        self.proc: subprocess.Popen[bytes] | None = None
        self._ps: psutil.Process | None = None
        self._log: tempfile._TemporaryFileWrapper[bytes] | None = None

    @property
    def ws_base(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    def __enter__(self) -> ServerProcess:
        variant = self.target.variant
        env = {k: v for k, v in os.environ.items() if k not in SCRUBBED}
        env.update(variant.env)
        env["BENCH_PORT"] = str(self.port)
        env["REDIS_URL"] = REDIS_URL
        if self.target.layer != LOCAL:
            env["BENCH_LAYER"] = self.target.layer
        if variant.threaded:
            env["BENCH_THREADS"] = str(self.target.threads)

        # Never through a wrapper such as `uv run`: the PID sampled must do the work.
        exe = variant.cmd[0]
        exe = str(variant.cwd / exe) if "/" in exe else (shutil.which(exe) or exe)
        args = [arg.replace("{port}", str(self.port)) for arg in variant.cmd[1:]]

        if not self.verbose:
            self._log = tempfile.NamedTemporaryFile(prefix=f"{self.target.name}-", suffix=".log")
        sink = None if self.verbose else self._log
        self.proc = subprocess.Popen([exe, *args], cwd=variant.cwd, env=env, stdout=sink, stderr=sink)
        self._ps = psutil.Process(self.proc.pid)
        try:
            self._wait_ready()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_exc: object) -> None:
        if self.proc is None:
            return
        for child in self._children():
            try:
                child.terminate()
            except psutil.Error:
                pass
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc = None
        if self._log is not None:
            self._log.close()
            self._log = None

    def _children(self) -> list[psutil.Process]:
        if self._ps is None:
            return []
        try:
            return self._ps.children(recursive=True)
        except psutil.Error:
            return []

    def _output_tail(self) -> str:
        if self._log is None:
            return ""
        tail = Path(self._log.name).read_text(errors="replace").strip().splitlines()[-8:]
        return "\n      " + "\n      ".join(tail) if tail else ""

    def _wait_ready(self, timeout: float = 45.0) -> None:
        url = f"http://127.0.0.1:{self.port}/health"
        deadline = time.time() + timeout
        last: Exception | None = None
        while time.time() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                raise RuntimeError(
                    f"exited with code {self.proc.returncode} before becoming ready{self._output_tail()}"
                )
            try:
                with urllib.request.urlopen(url, timeout=2) as response:
                    if response.status == 200:
                        return
            except (urllib.error.URLError, OSError, TimeoutError) as exc:
                last = exc
            time.sleep(0.1)
        raise RuntimeError(f"never answered {url}: {last}{self._output_tail()}")

    def tree(self) -> list[psutil.Process]:
        return ([self._ps] if self._ps else []) + self._children()


class ResourceSampler(threading.Thread):
    """Samples the summed CPU (100 is one core) and RSS of a process tree until stopped."""

    def __init__(self, procs: list[psutil.Process], interval: float = 0.25, skip: float = 0.0):
        super().__init__(daemon=True)
        self.procs = procs
        self.interval = interval
        self.skip = skip
        self._halt = threading.Event()
        self.cpu: list[float] = []
        self.rss: list[float] = []
        self.errors: list[str] = []

    def run(self) -> None:
        for proc in self.procs:
            try:
                proc.cpu_percent(None)
            except psutil.Error:
                pass
        started = time.monotonic()
        while not self._halt.wait(self.interval):
            if time.monotonic() - started < self.skip:
                for proc in self.procs:
                    try:
                        proc.cpu_percent(None)
                    except psutil.Error:
                        pass
                continue
            cpu = rss = 0.0
            sampled = False
            for proc in self.procs:
                try:
                    cpu += proc.cpu_percent(None)
                    rss += proc.memory_info().rss
                    sampled = True
                except psutil.Error as exc:
                    self.errors.append(f"{proc.pid}: {type(exc).__name__}")
            # A zero for a failed sample would read as an idle server.
            if sampled:
                self.cpu.append(cpu)
                self.rss.append(rss / (1024 * 1024))

    def stop(self) -> dict[str, float]:
        self._halt.set()
        self.join(timeout=5)
        if not self.cpu:
            raise RuntimeError(
                f"no resource samples were taken (errors: {sorted(set(self.errors))[:3]}): "
                "the process sampled is not the one doing the work"
            )
        return {
            "cpu_avg_percent": sum(self.cpu) / len(self.cpu),
            "cpu_peak_percent": max(self.cpu),
            "mem_avg_mb": sum(self.rss) / len(self.rss),
            "mem_peak_mb": max(self.rss),
        }
