//! What the Rust servers share: the settings read from the environment, the
//! payload, the runtime and the listener.

use std::net::Ipv4Addr;

use axum::routing::get;
use axum::serve::ListenerExt;
use axum::{Json, Router};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::json;

pub const GROUP: &str = "bench";

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
pub struct Payload {
    pub data: String,
    #[serde(default)]
    pub ts: f64,
}

#[derive(Debug, Clone)]
pub struct Options {
    pub port: u16,
    /// Tokio worker threads; `None` is one per core.
    pub threads: Option<usize>,
    pub redis: bool,
    pub redis_url: String,
}

impl Options {
    pub fn from_env() -> Self {
        let var = |name: &str| std::env::var(name).ok();
        Self {
            port: var("BENCH_PORT")
                .and_then(|port| port.parse().ok())
                .unwrap_or(8000),
            threads: var("BENCH_THREADS")
                .and_then(|count| count.parse().ok())
                .filter(|count| *count > 0),
            redis: var("BENCH_LAYER").as_deref() == Some("redis"),
            redis_url: var("REDIS_URL").unwrap_or_else(|| "redis://127.0.0.1:6399".to_string()),
        }
    }

    pub fn runtime(&self) -> std::io::Result<tokio::runtime::Runtime> {
        let mut builder = tokio::runtime::Builder::new_multi_thread();
        builder.enable_all();
        if let Some(threads) = self.threads {
            builder.worker_threads(threads);
        }
        builder.build()
    }
}

pub fn health() -> Router {
    Router::new().route("/health", get(|| async { Json(json!({"status": "ok"})) }))
}

pub async fn serve(port: u16, app: Router) -> std::io::Result<()> {
    let listener = tokio::net::TcpListener::bind((Ipv4Addr::LOCALHOST, port))
        .await?
        // The Python, Node and Go servers all run with TCP_NODELAY.
        .tap_io(|stream| {
            let _ = stream.set_nodelay(true);
        });
    axum::serve(listener, app).await
}
