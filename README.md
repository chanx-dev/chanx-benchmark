# chanx-benchmark

What does [chanx](https://chanx.dev) cost over the WebSocket API of the framework it runs
on, and how does it compare with the other libraries a team on that stack would pick?

Each chanx implementation is measured inside its own stack: against a baseline written by
hand on the same framework, and against the alternatives its documentation names. The
same three scenarios run on every server, driven by one load generator.

## Results

[RESULTS.md](RESULTS.md) has the summary across stacks, and links to a page per language
with every target, its tables and its charts.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="report/charts/summary-echo-dark.svg">
  <img alt="Echo messages per second, chanx and its baseline on each stack" src="report/charts/summary-echo-light.svg">
</picture>

## What is compared

| Stack | Baseline | chanx | Alternatives |
| --- | --- | --- | --- |
| `python/fastapi` | FastAPI `WebSocket` | [chanx](https://github.com/chanx-dev/chanx) on fast-channels | python-socketio, Broadcaster (fan-out only) |
| `python/django` | Django Channels | chanx on Channels | |
| `go/net-http` | coder/websocket | [chanx-go](https://github.com/chanx-dev/chanx-go) | melody, Centrifuge |
| `rust/axum` | axum `WebSocket` | [chanx-rs](https://github.com/chanx-dev/chanx-rs) | socketioxide |
| `js/node` | `ws` | [chanx-js](https://github.com/chanx-dev/chanx-js) | Socket.IO |
| `js/nestjs` | `@nestjs/websockets` gateway on `ws` | chanx-js for NestJS | |

`uv run bench list` prints every target with the version it is locked to.

Ratios are taken inside a stack, against its baseline. The report also lines the chanx
implementations up against each other, which compares runtimes as much as libraries.

## Scenarios

| Command | Workload | Measures |
| --- | --- | --- |
| `bench echo` | Each connection sends a request, waits for the reply, sends again | Messages per second, round-trip time, CPU, memory |
| `bench fanout` | One publisher at a fixed rate, N subscribers in one group | Share of the owed frames that were delivered; `--knee` finds the highest rate still delivered in full |
| `bench conns` | N connections opened over a ramp and held idle | Memory per connection, handshake latency |

Fan-out runs each library on every layer it has: `local` (a set in the server's process),
`memory` (the library's in-memory layer) and `redis`.

## Run it

Needs [uv](https://docs.astral.sh/uv/), [k6](https://k6.io), Docker for Redis, and the
toolchain of each language you measure: Go 1.26+, Rust, Node 22+ with pnpm. A language
that is not built is skipped.

```bash
uv sync
docker compose up -d                 # Redis on 6399, for the redis layers
uv run bench build                   # or: uv run bench build python go

uv run bench smoke                   # every server does the work; run it first
uv run bench echo
uv run bench fanout
uv run bench fanout --knee
uv run bench conns
uv run bench report                  # results/ -> RESULTS.md and report/
```

Every command takes the same filters:

```bash
uv run bench echo --lang go rust             # by language
uv run bench echo --group python/fastapi     # by stack
uv run bench fanout --only "*chanx*redis"    # by target name
uv run bench echo --threads both             # Go and Rust on one thread and on all cores
```

Results merge into `results/<scenario>/<target>.json`, so one target can be measured
again without the others; `--override` clears the scenario first.
`REDIS_URL` (default `redis://127.0.0.1:6399`) names the Redis every `redis` target uses.

## Method

- **Each library is used as its documentation shows, at its defaults.** chanx validates
  typed messages; a baseline parses JSON and reads two fields; a Socket.IO handler takes
  an untyped object. The differences in work are the differences between the libraries.
- **Each library speaks its own protocol.** chanx frames are `{"action", "payload"}`, a
  NestJS gateway reads `{"event", "data"}`, Socket.IO and Centrifuge have protocols of
  their own. `k6/lib/protocols.js` drives each as its client would, so every scenario
  sends the same payload whatever the server speaks. A request is an event with an
  acknowledgement on Socket.IO and an RPC on Centrifuge; a broadcast goes to a room and
  to a channel.
- **`bench smoke` is a gate.** A server has to answer a request with the payload it was
  sent and deliver a broadcast to every group member, through the same adapters the
  benchmarks use. A server that did less would post the best numbers.
- **One thread by default.** A Python or Node server is one event loop, so the Go and
  Rust servers run with `GOMAXPROCS=1` and one tokio worker. `--threads all` gives them
  every core, where k6 is usually the limit before the server is.
- **Closed-loop echo.** One request is outstanding per connection, so the server is the
  bottleneck. Sockets open over an idle warm-up, every connection starts sending at the
  same moment, and messages count only inside one window they all share, so handshakes
  and closes stay out of the rate. k6's clock has 1 ms steps; mean round-trip time is each connection's
  elapsed time over its message count, and the per-message trend is used for p95 and p99
  only.
- **Fan-out reports delivery.** The publisher does not slow down for a server that falls
  behind, so throughput alone would flatter one that dropped most of what it owed.
- **k6's CPU is sampled with the server's.** A cell where k6 used most of the cores the
  server left it is marked client-bound: it understates the server.
- **Memory per connection is a slope.** A least-squares fit across the connection counts
  leaves the runtime's fixed baseline out.
- **Echo and fan-out cells are the median of three runs**, on a loopback interface.

## Limits

- Loopback on one machine: no network, and the load generator shares the CPU.
- One k6 publisher tops out near 850 publishes per second. A knee at that rate is a
  floor on what the server can do and is reported as one.
- macOS gives one client about 16,000 ephemeral ports per server port, so `bench conns`
  stops there.
- Go has no maintained Socket.IO server, and tRPC subscriptions are not request and
  reply over a shared socket, so neither is measured.

## Versions

Every library is pinned by its language's lockfile under `servers/`, and each result file
records the versions it measured. To measure a new release, update the lockfile and
rebuild. To measure a checkout, point the dependency at it with the language's own
mechanism (an editable install, a `replace` directive, a cargo `[patch]`, `pnpm link`).

## Layout

| Path | What |
| --- | --- |
| `bench/` | The harness: `matrix.py` lists the servers, one module per scenario, `report.py` and `charts.py` |
| `k6/` | One script per scenario, and `lib/protocols.js` with the protocol adapters |
| `servers/<lang>/` | The servers of a language, with its lockfile |
| `results/` | Result files, written by the scenarios |
| `RESULTS.md`, `report/` | The summary across stacks, and a page per language with its charts |

[CONTRIBUTING.md](CONTRIBUTING.md) says how to add a server.

## Related

[python-websocket-benchmark](https://github.com/huynguyengl99/python-websocket-benchmark)
is the Python-only study this grew from. It also measures ASGI servers, per-message
logging and multi-worker fan-out, which are out of scope here.
