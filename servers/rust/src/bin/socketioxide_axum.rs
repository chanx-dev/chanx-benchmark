//! socketioxide on axum: a namespace per scenario, a room for the group.

use bench::{GROUP, Options, Payload, health, serve};
use socketioxide::SocketIo;
use socketioxide::adapter::Adapter;
use socketioxide::extract::{AckSender, Data, SocketRef};
use socketioxide_redis::drivers::redis::redis_client;
use socketioxide_redis::{RedisAdapter, RedisAdapterCtr};

async fn echo<A: Adapter>(socket: SocketRef<A>) {
    socket.on("echo", async |ack: AckSender<A>, Data::<Payload>(payload)| {
        let _ = ack.send(&payload);
    });
}

async fn broadcast<A: Adapter>(socket: SocketRef<A>) {
    socket.join(GROUP);
    socket.on(
        "broadcast",
        async |socket: SocketRef<A>, Data::<Payload>(payload)| {
            let _ = socket.within(GROUP).emit("broadcast_event", &payload).await;
        },
    );
}

async fn run(options: Options) -> Result<(), Box<dyn std::error::Error>> {
    let app = if options.redis {
        let client = redis_client::Client::open(format!("{}?protocol=resp3", options.redis_url))?;
        let adapter = RedisAdapterCtr::new_with_redis(&client).await?;
        let (layer, io) = SocketIo::builder()
            .with_adapter::<RedisAdapter<_>>(adapter)
            .build_layer();
        io.ns("/echo", echo).await?;
        io.ns("/broadcast", broadcast).await?;
        health().layer(layer)
    } else {
        let (layer, io) = SocketIo::new_layer();
        io.ns("/echo", echo);
        io.ns("/broadcast", broadcast);
        health().layer(layer)
    };
    serve(options.port, app).await?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let options = Options::from_env();
    options.runtime()?.block_on(run(options))
}
