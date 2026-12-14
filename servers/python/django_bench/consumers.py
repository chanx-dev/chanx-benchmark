"""The Django Channels consumers written by hand, and the same two on chanx."""

from typing import Any

from channels.generic.websocket import AsyncJsonWebsocketConsumer as ChannelsConsumer
from chanx.channels.websocket import AsyncJsonWebsocketConsumer as ChanxConsumer
from chanx.core.decorators import ws_handler
from messages import GROUP, BroadcastEventMessage, BroadcastMessage, EchoMessage, EchoResponseMessage


def payload_of(content: dict[str, Any]) -> dict[str, Any]:
    payload = content["payload"]
    return {"data": payload["data"], "ts": payload["ts"]}


class RawEchoConsumer(ChannelsConsumer):
    async def connect(self) -> None:
        await self.accept()

    async def receive_json(self, content: dict[str, Any], **kwargs: Any) -> None:
        await self.send_json({"action": "echo_response", "payload": payload_of(content)})


class RawBroadcastConsumer(ChannelsConsumer):
    async def connect(self) -> None:
        await self.channel_layer.group_add(GROUP, self.channel_name)
        await self.accept()

    async def disconnect(self, code: int) -> None:
        await self.channel_layer.group_discard(GROUP, self.channel_name)

    async def receive_json(self, content: dict[str, Any], **kwargs: Any) -> None:
        await self.channel_layer.group_send(GROUP, {"type": "fanout", "payload": payload_of(content)})

    async def fanout(self, event: dict[str, Any]) -> None:
        await self.send_json({"action": "broadcast_event", "payload": event["payload"]})


class ChanxEchoConsumer(ChanxConsumer):
    @ws_handler
    async def handle_echo(self, message: EchoMessage) -> EchoResponseMessage:
        return EchoResponseMessage(payload=message.payload)


class ChanxBroadcastConsumer(ChanxConsumer):
    groups = [GROUP]

    @ws_handler
    async def handle_broadcast(self, message: BroadcastMessage) -> None:
        await self.broadcast_message(BroadcastEventMessage(payload=message.payload), groups=[GROUP])
