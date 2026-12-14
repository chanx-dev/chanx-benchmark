// Open loop: one publisher at a fixed rate, N subscribers in one group. What is measured
// is the share of the N * P owed frames that were delivered.

import { Counter, Trend } from 'k6/metrics';

import { connect } from './lib/protocols.js';

const fanoutLatency = new Trend('ws_fanout_latency_ms', true);
const delivered = new Counter('ws_delivered');
const published = new Counter('ws_published');
const wsErrors = new Counter('ws_errors');

const WS_BASE = __ENV.WS_BASE;
const PROTOCOL = __ENV.PROTOCOL || 'chanx';
const SUBSCRIBERS = parseInt(__ENV.SUBSCRIBERS || '100', 10);
const PUBLISH_RATE = parseInt(__ENV.PUBLISH_RATE || '50', 10); // publishes per second
const RUN_SECONDS = parseInt(__ENV.RUN_SECONDS || '10', 10);
const PAYLOAD_BYTES = parseInt(__ENV.PAYLOAD_BYTES || '64', 10);

const DATA = 'x'.repeat(PAYLOAD_BYTES);
// Redis-backed layers join the group asynchronously.
const WARMUP_MS = 2000;
const DRAIN_MS = 3000;

const scenario = (exec, vus) => ({
  executor: 'per-vu-iterations',
  vus,
  iterations: 1,
  maxDuration: `${RUN_SECONDS + 90}s`,
  exec,
});

export const options = {
  scenarios: {
    subscribers: scenario('subscriber', SUBSCRIBERS),
    publisher: scenario('publisher', 1),
  },
  thresholds: {},
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export function subscriber() {
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      conn.close();
      resolve();
    };
    const conn = connect(PROTOCOL, WS_BASE, 'broadcast', {
      ready: () => setTimeout(finish, WARMUP_MS + RUN_SECONDS * 1000 + DRAIN_MS),
      event: (payload) => {
        delivered.add(1);
        if (payload.ts > 0) fanoutLatency.add(Date.now() - payload.ts);
      },
      error: () => {
        wsErrors.add(1);
        finish();
      },
      close: finish,
    });
  });
}

export function publisher() {
  return new Promise((resolve) => {
    let done = false;
    let timer = null;
    const finish = () => {
      if (done) return;
      done = true;
      if (timer !== null) clearInterval(timer);
      conn.close();
      resolve();
    };
    const conn = connect(PROTOCOL, WS_BASE, 'broadcast', {
      ready: () => {
        setTimeout(() => {
          const intervalMs = Math.max(1, Math.round(1000 / PUBLISH_RATE));
          timer = setInterval(() => {
            conn.publish(conn.encode({ data: DATA, ts: Date.now() }));
            published.add(1);
          }, intervalMs);
          setTimeout(finish, RUN_SECONDS * 1000);
        }, WARMUP_MS);
      },
      error: () => {
        wsErrors.add(1);
        finish();
      },
      close: finish,
    });
  });
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data) };
}
