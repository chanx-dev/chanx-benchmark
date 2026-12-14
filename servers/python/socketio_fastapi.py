"""python-socketio beside FastAPI: a namespace per scenario, a room for the group."""

import os
from typing import Any

import socketio
from fastapi import FastAPI

GROUP = "bench"

manager = socketio.AsyncRedisManager(os.environ["REDIS_URL"]) if os.environ.get("BENCH_LAYER") == "redis" else None
sio = socketio.AsyncServer(async_mode="asgi", client_manager=manager, cors_allowed_origins="*")


@sio.on("echo", namespace="/echo")
async def echo(sid: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"data": payload["data"], "ts": payload["ts"]}


@sio.on("connect", namespace="/broadcast")
async def join(sid: str, environ: dict[str, Any]) -> None:
    await sio.enter_room(sid, GROUP, namespace="/broadcast")


@sio.on("broadcast", namespace="/broadcast")
async def broadcast(sid: str, payload: dict[str, Any]) -> None:
    event = {"data": payload["data"], "ts": payload["ts"]}
    await sio.emit("broadcast_event", event, room=GROUP, namespace="/broadcast")


api = FastAPI()


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app = socketio.ASGIApp(sio, other_asgi_app=api)
