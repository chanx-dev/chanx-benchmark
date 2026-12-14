from typing import Literal

from chanx.messages.base import BaseMessage
from pydantic import BaseModel

GROUP = "bench"


class Payload(BaseModel):
    data: str
    ts: float = 0.0


class EchoMessage(BaseMessage):
    action: Literal["echo"] = "echo"
    payload: Payload


class EchoResponseMessage(BaseMessage):
    action: Literal["echo_response"] = "echo_response"
    payload: Payload


class BroadcastMessage(BaseMessage):
    action: Literal["broadcast"] = "broadcast"
    payload: Payload


class BroadcastEventMessage(BaseMessage):
    action: Literal["broadcast_event"] = "broadcast_event"
    payload: Payload
