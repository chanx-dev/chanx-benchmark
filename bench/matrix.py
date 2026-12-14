"""Every server that is measured. CONTRIBUTING.md says how to add one."""

from __future__ import annotations

from bench.variants import LOCAL, Variant

MEMORY_AND_REDIS = ("memory", "redis")


def _uvicorn(app: str) -> tuple[str, ...]:
    return (
        ".venv/bin/uvicorn",
        "--host",
        "127.0.0.1",
        "--port",
        "{port}",
        "--workers",
        "1",
        "--no-access-log",
        "--log-level",
        "warning",
        "--ws",
        "websockets-sansio",
        "--loop",
        "uvloop",
        app,
    )


def _python(name: str, group: str, role: str, lib: str, package: str, app: str, **kw: object) -> Variant:
    return Variant(
        name=name,
        lang="python",
        group=group,
        role=role,
        lib=lib,
        package=package,
        protocol=str(kw.pop("protocol", "chanx")),
        cmd=_uvicorn(app),
        artifact=".venv/bin/uvicorn",
        **kw,  # type: ignore[arg-type]
    )


DJANGO_ASGI = "django_bench.asgi:application"
DJANGO_ENV = {"DJANGO_SETTINGS_MODULE": "django_bench.settings"}

PYTHON = [
    _python("py-raw-fastapi", "python/fastapi", "baseline", "FastAPI WebSocket", "fastapi", "raw_fastapi:app"),
    _python(
        "py-chanx-fastapi",
        "python/fastapi",
        "chanx",
        "chanx",
        "chanx",
        "chanx_fastapi:app",
        layers=MEMORY_AND_REDIS,
    ),
    _python(
        "py-socketio",
        "python/fastapi",
        "alternative",
        "python-socketio",
        "python-socketio",
        "socketio_fastapi:app",
        protocol="socketio",
        layers=MEMORY_AND_REDIS,
    ),
    _python(
        "py-broadcaster",
        "python/fastapi",
        "alternative",
        "Broadcaster",
        "broadcaster",
        "broadcaster_fastapi:app",
        layers=MEMORY_AND_REDIS,
        scenarios=("fanout",),
        note="pub/sub only, so it takes part in fan-out alone",
    ),
    _python(
        "py-raw-channels",
        "python/django",
        "baseline",
        "Django Channels",
        "channels",
        DJANGO_ASGI,
        env={**DJANGO_ENV, "BENCH_STACK": "raw"},
        layers=MEMORY_AND_REDIS,
    ),
    _python(
        "py-chanx-channels",
        "python/django",
        "chanx",
        "chanx",
        "chanx",
        DJANGO_ASGI,
        env={**DJANGO_ENV, "BENCH_STACK": "chanx"},
        layers=MEMORY_AND_REDIS,
    ),
]


def _go(name: str, role: str, lib: str, package: str, binary: str, **kw: object) -> Variant:
    return Variant(
        name=name,
        lang="go",
        group="go/net-http",
        role=role,
        lib=lib,
        package=package,
        protocol=str(kw.pop("protocol", "chanx")),
        cmd=(f"bin/{binary}",),
        artifact=f"bin/{binary}",
        threaded=True,
        **kw,  # type: ignore[arg-type]
    )


GO = [
    _go("go-raw-nethttp", "baseline", "coder/websocket", "github.com/coder/websocket", "raw-nethttp"),
    _go("go-chanx-nethttp", "chanx", "chanx-go", "go.chanx.dev/v201", "chanx-nethttp", layers=MEMORY_AND_REDIS),
    _go(
        "go-melody",
        "alternative",
        "melody",
        "github.com/olahol/melody",
        "melody",
        note="sessions and broadcast in one process; messages are parsed by hand",
    ),
    _go(
        "go-centrifuge",
        "alternative",
        "Centrifuge",
        "github.com/centrifugal/centrifuge",
        "centrifuge",
        protocol="centrifuge",
        layers=MEMORY_AND_REDIS,
        note="its own protocol: echo is an RPC, a broadcast a publication",
    ),
]


def _rust(name: str, role: str, lib: str, package: str, binary: str, **kw: object) -> Variant:
    return Variant(
        name=name,
        lang="rust",
        group="rust/axum",
        role=role,
        lib=lib,
        package=package,
        protocol=str(kw.pop("protocol", "chanx")),
        cmd=(f"target/release/{binary}",),
        artifact=f"target/release/{binary}",
        threaded=True,
        **kw,  # type: ignore[arg-type]
    )


RUST = [
    _rust("rs-raw-axum", "baseline", "axum WebSocket", "axum", "raw-axum"),
    _rust("rs-chanx-axum", "chanx", "chanx-rs", "chanx", "chanx-axum", layers=MEMORY_AND_REDIS),
    _rust(
        "rs-socketioxide",
        "alternative",
        "socketioxide",
        "socketioxide",
        "socketioxide-axum",
        protocol="socketio",
        layers=MEMORY_AND_REDIS,
    ),
]


def _js(name: str, group: str, role: str, lib: str, package: str, script: str, **kw: object) -> Variant:
    return Variant(
        name=name,
        lang="js",
        group=group,
        role=role,
        lib=lib,
        package=package,
        protocol=str(kw.pop("protocol", "chanx")),
        cmd=("node", f"dist/{script}.js"),
        artifact=f"dist/{script}.js",
        **kw,  # type: ignore[arg-type]
    )


JS = [
    _js("js-raw-ws", "js/node", "baseline", "ws", "ws", "raw-ws"),
    _js("js-chanx-ws", "js/node", "chanx", "chanx-js", "@chanx-js/server", "chanx-ws", layers=MEMORY_AND_REDIS),
    _js(
        "js-socketio",
        "js/node",
        "alternative",
        "Socket.IO",
        "socket.io",
        "socketio",
        protocol="socketio",
        layers=MEMORY_AND_REDIS,
    ),
    _js(
        "js-raw-nest",
        "js/nestjs",
        "baseline",
        "NestJS gateway (ws)",
        "@nestjs/websockets",
        "raw-nest",
        protocol="nest",
    ),
    _js(
        "js-chanx-nest",
        "js/nestjs",
        "chanx",
        "chanx-js for NestJS",
        "@chanx-js/nestjs",
        "chanx-nest",
        layers=MEMORY_AND_REDIS,
    ),
]

VARIANTS: list[Variant] = [*PYTHON, *GO, *RUST, *JS]
BY_NAME = {variant.name: variant for variant in VARIANTS}
GROUPS = list(dict.fromkeys(variant.group for variant in VARIANTS))
LANGS = list(dict.fromkeys(variant.lang for variant in VARIANTS))

assert all(v.layers[0] in (LOCAL, "memory") for v in VARIANTS)
