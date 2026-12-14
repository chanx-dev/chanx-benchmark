"""BENCH_STACK picks the consumers: raw (Django Channels by hand) or chanx."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "django_bench.settings")

import django  # noqa: E402

django.setup()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from django.core.asgi import get_asgi_application  # noqa: E402
from django.urls import re_path  # noqa: E402

from django_bench import consumers  # noqa: E402

if os.environ.get("BENCH_STACK") == "chanx":
    echo, broadcast = consumers.ChanxEchoConsumer, consumers.ChanxBroadcastConsumer
else:
    echo, broadcast = consumers.RawEchoConsumer, consumers.RawBroadcastConsumer

application = ProtocolTypeRouter(
    {
        "http": get_asgi_application(),
        "websocket": URLRouter(
            [
                re_path(r"^ws/echo$", echo.as_asgi()),
                re_path(r"^ws/broadcast$", broadcast.as_asgi()),
            ]
        ),
    }
)
