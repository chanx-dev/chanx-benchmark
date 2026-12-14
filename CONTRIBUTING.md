# Contributing

## Add a server

1. Write it under `servers/<lang>/`, the way the library's documentation shows, at the
   library's defaults.
2. Follow the server contract below.
3. Add a `Variant` to `bench/matrix.py`: its stack (`group`), its `role` (`baseline`,
   `chanx` or `alternative`), the package its version is read from, the protocol adapter
   that speaks to it, and the layers it has.
4. `uv run bench build <lang>` and `uv run bench smoke --only "<name>*"` must pass.

A new stack needs a baseline first: the framework's own WebSocket API written by hand.

## Server contract

A server reads its settings from the environment:

| Variable | Meaning |
| --- | --- |
| `BENCH_PORT` | Port to listen on, on `127.0.0.1` |
| `BENCH_LAYER` | `memory` (default) or `redis`; unset for a server without a layer |
| `REDIS_URL` | The Redis of the `redis` layer |
| `BENCH_THREADS` | Runtime threads, for a multi-threaded runtime; `0` is the runtime's default |

It answers `GET /health` with 200 once it can take connections, and serves both
scenarios with the payload `{"data": string, "ts": number}`:

| Scenario | chanx protocol | The server |
| --- | --- | --- |
| Request and reply | `/ws/echo`: `echo` in, `echo_response` out | Replies with the payload it was sent |
| Group broadcast | `/ws/broadcast`: `broadcast` in, `broadcast_event` out | Joins every connection to the group `bench` and sends the payload to all of them, the sender included |

A library with its own protocol maps the two onto what it has, as `k6/lib/protocols.js`
does for Socket.IO (a namespace per scenario) and Centrifuge (an RPC and a channel).

## Add a protocol

Add an adapter to `k6/lib/protocols.js` that calls `ready`, `reply(payload)` and
`event(payload)`, and provides `request(body)` and `publish(body)`. The scenario scripts
stay as they are.

## Style

- Few comments: only what is complex or cannot be read from the code. Docstrings are
  concise. Reasoning about the method belongs in `README.md`.
- Format and lint with the commands in [AGENTS.md](AGENTS.md).

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), subject line only, with no
body and no co-author trailers.
