//! The baseline: axum's WebSocket API written by hand, with a map of
//! connections for the group.

use std::collections::HashMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};

use axum::Router;
use axum::extract::State;
use axum::extract::ws::{Message, Utf8Bytes, WebSocket, WebSocketUpgrade};
use axum::response::Response;
use axum::routing::get;
use bench::{Options, Payload, health, serve};
use futures_util::{SinkExt, StreamExt};
use serde::{Deserialize, Serialize};
use tokio::sync::mpsc;

/// chanx-rs's default `outbox_size`.
const OUTBOX_SIZE: usize = 256;

#[derive(Deserialize)]
struct Incoming {
    payload: Payload,
}

#[derive(Serialize)]
struct Outgoing<'a> {
    action: &'static str,
    payload: &'a Payload,
}

fn reframe(action: &'static str, text: &str) -> Option<Utf8Bytes> {
    let incoming: Incoming = serde_json::from_str(text).ok()?;
    let outgoing = Outgoing {
        action,
        payload: &incoming.payload,
    };
    Some(serde_json::to_string(&outgoing).ok()?.into())
}

async fn echo(mut socket: WebSocket) {
    while let Some(Ok(message)) = socket.recv().await {
        let Message::Text(text) = message else { continue };
        let Some(frame) = reframe("echo_response", &text) else {
            break;
        };
        if socket.send(Message::Text(frame)).await.is_err() {
            break;
        }
    }
}

#[derive(Clone, Default)]
struct Subscribers {
    next_id: Arc<AtomicU64>,
    outboxes: Arc<Mutex<HashMap<u64, mpsc::Sender<Utf8Bytes>>>>,
}

impl Subscribers {
    fn add(&self, outbox: mpsc::Sender<Utf8Bytes>) -> u64 {
        let id = self.next_id.fetch_add(1, Ordering::Relaxed);
        self.outboxes.lock().unwrap().insert(id, outbox);
        id
    }

    fn remove(&self, id: u64) {
        self.outboxes.lock().unwrap().remove(&id);
    }

    fn snapshot(&self) -> Vec<mpsc::Sender<Utf8Bytes>> {
        self.outboxes.lock().unwrap().values().cloned().collect()
    }
}

async fn broadcast(socket: WebSocket, subscribers: Subscribers) {
    let (mut sink, mut stream) = socket.split();
    let (outbox, mut queued) = mpsc::channel::<Utf8Bytes>(OUTBOX_SIZE);
    let id = subscribers.add(outbox);
    let writer = tokio::spawn(async move {
        while let Some(frame) = queued.recv().await {
            if sink.send(Message::Text(frame)).await.is_err() {
                break;
            }
        }
    });

    while let Some(Ok(message)) = stream.next().await {
        let Message::Text(text) = message else { continue };
        let Some(frame) = reframe("broadcast_event", &text) else {
            break;
        };
        for peer in subscribers.snapshot() {
            let _ = peer.send(frame.clone()).await;
        }
    }

    subscribers.remove(id);
    writer.abort();
}

fn main() -> std::io::Result<()> {
    let options = Options::from_env();
    let app = Router::new()
        .route(
            "/ws/echo",
            get(|ws: WebSocketUpgrade| async move { ws.on_upgrade(echo) }),
        )
        .route(
            "/ws/broadcast",
            get(
                |ws: WebSocketUpgrade, State(subscribers): State<Subscribers>| async move {
                    let response: Response = ws.on_upgrade(move |socket| broadcast(socket, subscribers));
                    response
                },
            ),
        )
        .with_state(Subscribers::default())
        .merge(health());
    options.runtime()?.block_on(serve(options.port, app))
}
