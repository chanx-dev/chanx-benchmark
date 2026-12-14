"""chanx on FastAPI, through fast-channels."""

import os

from chanx.core.decorators import ws_handler
from chanx.fast_channels.websocket import AsyncJsonWebsocketConsumer
from fast_channels.layers import InMemoryChannelLayer, register_channel_layer
from fast_channels.layers.redis import RedisPubSubChannelLayer
from fastapi import FastAPI
from messages import GROUP, BroadcastEventMessage, BroadcastMessage, EchoMessage, EchoResponseMessage

if os.environ.get("BENCH_LAYER") == "redis":
    register_channel_layer("bench", RedisPubSubChannelLayer(hosts=[os.environ["REDIS_URL"]]))
else:
    register_channel_layer("bench", InMemoryChannelLayer())


class EchoConsumer(AsyncJsonWebsocketConsumer):
    @ws_handler
    async def handle_echo(self, message: EchoMessage) -> EchoResponseMessage:
        return EchoResponseMessage(payload=message.payload)


class BroadcastConsumer(AsyncJsonWebsocketConsumer):
    channel_layer_alias = "bench"
    groups = [GROUP]

    @ws_handler
    async def handle_broadcast(self, message: BroadcastMessage) -> None:
        await self.broadcast_message(BroadcastEventMessage(payload=message.payload), groups=[GROUP])


app = FastAPI()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.router.add_websocket_route("/ws/echo", EchoConsumer.as_asgi())
app.router.add_websocket_route("/ws/broadcast", BroadcastConsumer.as_asgi())
