// Opens N connections over a ramp and holds them idle. A connection is open once its
// protocol handshake is done.

import { Counter, Trend } from 'k6/metrics';

import { connect } from './lib/protocols.js';

const connectMs = new Trend('ws_connect_ms', true);
const opened = new Counter('ws_opened');
const failed = new Counter('ws_failed');

const WS_BASE = __ENV.WS_BASE;
const PROTOCOL = __ENV.PROTOCOL || 'chanx';
const CONNS = parseInt(__ENV.CONNS || '1000', 10);
const HOLD_SECONDS = parseInt(__ENV.HOLD_SECONDS || '15', 10);
const RAMP_SECONDS = parseInt(__ENV.RAMP_SECONDS || '10', 10);

export const options = {
  scenarios: {
    hold: {
      executor: 'per-vu-iterations',
      vus: CONNS,
      iterations: 1,
      maxDuration: `${RAMP_SECONDS + HOLD_SECONDS + 120}s`,
    },
  },
  thresholds: {},
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  return new Promise((resolve) => {
    const delay = Math.floor((__VU / CONNS) * RAMP_SECONDS * 1000);

    setTimeout(() => {
      const startedAt = Date.now();
      let done = false;
      let isOpen = false;
      let conn = null;
      const finish = () => {
        if (done) return;
        done = true;
        if (!isOpen) failed.add(1);
        if (conn) conn.close();
        resolve();
      };
      try {
        conn = connect(PROTOCOL, WS_BASE, 'echo', {
          ready: () => {
            isOpen = true;
            connectMs.add(Date.now() - startedAt);
            opened.add(1);
            // All N are released together, so they are all up for the whole hold.
            setTimeout(finish, (RAMP_SECONDS + HOLD_SECONDS) * 1000 - delay);
          },
          error: finish,
          close: finish,
        });
      } catch (e) {
        finish();
      }
    }, delay);
  });
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data) };
}
