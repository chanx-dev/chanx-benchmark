// Closed loop: each connection keeps one request outstanding. Messages count only inside
// a window every connection shares, so handshakes and closes stay out of the rate.
// k6's clock has 1 ms steps, so mean round-trip time is each connection's measured time
// over its message count; the per-message trend is only for the tail percentiles.

import { Counter, Trend } from 'k6/metrics';

import { connect } from './lib/protocols.js';

const rttCoarse = new Trend('ws_rtt_coarse_ms', true); // per message, 1 ms steps
const rttMean = new Trend('ws_rtt_mean_ms', true); // per connection, precise
const echoMsgs = new Counter('ws_echo_msgs');
const extraFrames = new Counter('ws_extra_frames');
const wsErrors = new Counter('ws_errors');
const lateConns = new Counter('ws_late_conns');

const WS_BASE = __ENV.WS_BASE;
const PROTOCOL = __ENV.PROTOCOL || 'chanx';
const PAYLOAD_BYTES = parseInt(__ENV.PAYLOAD_BYTES || '64', 10);
const CONNS = parseInt(__ENV.CONNS || '50', 10);
const RUN_SECONDS = parseInt(__ENV.RUN_SECONDS || '10', 10);
const WARMUP_SECONDS = parseInt(__ENV.WARMUP_SECONDS || '5', 10);
const STALL_SECONDS = WARMUP_SECONDS + RUN_SECONDS + 15;

const PAYLOAD = { data: 'x'.repeat(PAYLOAD_BYTES), ts: 0 };

export const options = {
  scenarios: {
    echo: {
      executor: 'per-vu-iterations',
      vus: CONNS,
      iterations: 1,
      maxDuration: `${WARMUP_SECONDS + RUN_SECONDS + 60}s`,
    },
  },
  thresholds: {},
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export function setup() {
  const windowStart = Date.now() + WARMUP_SECONDS * 1000;
  return { sendStart: windowStart - 1000, windowStart, windowEnd: windowStart + RUN_SECONDS * 1000 };
}

export default function ({ sendStart, windowStart, windowEnd }) {
  return new Promise((resolve) => {
    let sentAt = 0;
    let count = 0;
    let startedAt = 0;
    let lastAt = 0;
    let done = false;
    let body = '';
    let conn = null;

    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(watchdog);
      if (count > 0) rttMean.add((lastAt - startedAt) / count);
      if (conn) conn.close();
      resolve();
    };

    // A connection that never gets ready or loses a reply would hold the run open.
    const watchdog = setTimeout(() => {
      wsErrors.add(1);
      finish();
    }, STALL_SECONDS * 1000);

    const sendOne = () => {
      sentAt = Date.now();
      conn.request(body);
    };

    // Sockets open spread over an idle warm-up, then every connection starts sending at once:
    // opening them in one instant overflows the listen backlog, and traffic delays handshakes.
    const stagger = ((__VU - 1) / CONNS) * WARMUP_SECONDS * 500;
    setTimeout(() => {
      conn = connect(PROTOCOL, WS_BASE, 'echo', {
        ready: () => {
          body = conn.encode(PAYLOAD);
          const wait = sendStart - Date.now();
          if (wait < 0) lateConns.add(1);
          setTimeout(sendOne, Math.max(0, wait));
        },
        reply: () => {
          const now = Date.now();
          if (startedAt) {
            rttCoarse.add(now - sentAt);
            echoMsgs.add(1);
            count += 1;
            lastAt = now;
          } else if (now >= windowStart) {
            startedAt = now;
          }
          if (now >= windowEnd) finish();
          else sendOne();
        },
        other: () => extraFrames.add(1),
        error: () => {
          wsErrors.add(1);
          finish();
        },
        close: finish,
      });
    }, stagger);
  });
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data) };
}
