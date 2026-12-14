// Closed loop: each connection keeps one request outstanding. k6's clock has 1 ms steps,
// so mean round-trip time is each connection's elapsed time over its message count; the
// per-message trend is only for the tail percentiles.

import { Counter, Trend } from 'k6/metrics';

import { connect } from './lib/protocols.js';

const rttCoarse = new Trend('ws_rtt_coarse_ms', true); // per message, 1 ms steps
const rttMean = new Trend('ws_rtt_mean_ms', true); // per connection, precise
const echoMsgs = new Counter('ws_echo_msgs');
const extraFrames = new Counter('ws_extra_frames');
const wsErrors = new Counter('ws_errors');

const WS_BASE = __ENV.WS_BASE;
const PROTOCOL = __ENV.PROTOCOL || 'chanx';
const PAYLOAD_BYTES = parseInt(__ENV.PAYLOAD_BYTES || '64', 10);
const CONNS = parseInt(__ENV.CONNS || '50', 10);
const RUN_SECONDS = parseInt(__ENV.RUN_SECONDS || '10', 10);

const PAYLOAD = { data: 'x'.repeat(PAYLOAD_BYTES), ts: 0 };

export const options = {
  scenarios: {
    echo: {
      executor: 'per-vu-iterations',
      vus: CONNS,
      iterations: 1,
      maxDuration: `${RUN_SECONDS + 60}s`,
    },
  },
  thresholds: {},
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  return new Promise((resolve) => {
    let sentAt = 0;
    let count = 0;
    let startedAt = 0;
    let deadline = 0;
    let done = false;
    let body = '';

    const finish = () => {
      if (done) return;
      done = true;
      if (count > 0) rttMean.add((Date.now() - startedAt) / count);
      conn.close();
      resolve();
    };

    const sendOne = () => {
      sentAt = Date.now();
      conn.request(body);
    };

    const conn = connect(PROTOCOL, WS_BASE, 'echo', {
      ready: () => {
        body = conn.encode(PAYLOAD);
        startedAt = Date.now();
        deadline = startedAt + RUN_SECONDS * 1000;
        sendOne();
      },
      reply: () => {
        const now = Date.now();
        rttCoarse.add(now - sentAt);
        echoMsgs.add(1);
        count += 1;
        if (now >= deadline) finish();
        else sendOne();
      },
      other: () => extraFrames.add(1),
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
