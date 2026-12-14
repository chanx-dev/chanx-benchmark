//! chanx-rs on axum.

use std::sync::Arc;

use bench::{GROUP, Options, Payload, health, serve};
use chanx::layers::redis::{RedisPubSubLayer, RedisPubSubOptions};
use chanx::{Conn, Context, Engine, Message};

#[derive(Debug, Clone, Message)]
#[message(action = "echo")]
struct EchoMessage {
    payload: Payload,
}

#[derive(Debug, Clone, Message)]
#[message(action = "echo_response")]
struct EchoResponseMessage {
    payload: Payload,
}

#[derive(Debug, Clone, Message)]
#[message(action = "broadcast")]
struct BroadcastMessage {
    payload: Payload,
}

#[derive(Debug, Clone, Message)]
#[message(action = "broadcast_event")]
struct BroadcastEventMessage {
    payload: Payload,
}

struct EchoConsumer;

#[chanx::consumer]
impl EchoConsumer {
    #[ws_handler]
    async fn handle_echo(&self, _ctx: &Context, message: EchoMessage) -> chanx::Result<EchoResponseMessage> {
        Ok(EchoResponseMessage {
            payload: message.payload,
        })
    }
}

struct BroadcastConsumer;

#[chanx::consumer]
impl BroadcastConsumer {
    #[groups]
    fn groups(&self, _conn: &Conn) -> Vec<String> {
        vec![GROUP.to_string()]
    }

    #[ws_handler(replies(BroadcastEventMessage))]
    async fn handle_broadcast(&self, ctx: &Context, message: BroadcastMessage) -> chanx::Result<()> {
        ctx.broadcast(BroadcastEventMessage {
            payload: message.payload,
        })
        .await
    }
}

async fn run(options: Options) -> Result<(), Box<dyn std::error::Error>> {
    let mut builder = Engine::builder();
    if options.redis {
        let layer = RedisPubSubLayer::new(RedisPubSubOptions::default().hosts([&options.redis_url])).await?;
        builder = builder.layer(Arc::new(layer));
    }
    let engine = builder.build();
    engine.route("/ws/echo", EchoConsumer)?;
    engine.route("/ws/broadcast", BroadcastConsumer)?;
    serve(options.port, health().merge(chanx_axum::router(&engine))).await?;
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let options = Options::from_env();
    options.runtime()?.block_on(run(options))
}
