"""Broadcaster on FastAPI: pub/sub only, so it serves the fan-out scenario alone."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from broadcaster import Broadcast
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

GROUP = "bench"

broadcast = Broadcast(os.environ["REDIS_URL"] if os.environ.get("BENCH_LAYER") == "redis" else "memory://")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await broadcast.connect()
    yield
    await broadcast.disconnect()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def relay(websocket: WebSocket) -> None:
    async with broadcast.subscribe(channel=GROUP) as subscriber:
        async for event in subscriber:
            await websocket.send_text(event.message)


@app.websocket("/ws/broadcast")
async def fanout(websocket: WebSocket) -> None:
    await websocket.accept()
    relaying = asyncio.create_task(relay(websocket))
    try:
        while True:
            payload = json.loads(await websocket.receive_text())["payload"]
            event = {"action": "broadcast_event", "payload": {"data": payload["data"], "ts": payload["ts"]}}
            await broadcast.publish(channel=GROUP, message=json.dumps(event))
    except WebSocketDisconnect:
        pass
    finally:
        relaying.cancel()
