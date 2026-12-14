"""Baseline: FastAPI's WebSocket API written by hand, with a set of sockets for the group."""

import json

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI()
subscribers: set[WebSocket] = set()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def frame(action: str, raw: str) -> str:
    payload = json.loads(raw)["payload"]
    return json.dumps({"action": action, "payload": {"data": payload["data"], "ts": payload["ts"]}})


@app.websocket("/ws/echo")
async def echo(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.send_text(frame("echo_response", await websocket.receive_text()))
    except WebSocketDisconnect:
        pass


@app.websocket("/ws/broadcast")
async def broadcast(websocket: WebSocket) -> None:
    await websocket.accept()
    subscribers.add(websocket)
    try:
        while True:
            event = frame("broadcast_event", await websocket.receive_text())
            for peer in list(subscribers):
                try:
                    await peer.send_text(event)
                except (WebSocketDisconnect, RuntimeError):
                    subscribers.discard(peer)
    except WebSocketDisconnect:
        pass
    finally:
        subscribers.discard(websocket)
