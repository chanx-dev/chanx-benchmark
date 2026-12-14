// The gate: a request is answered with its payload, and a broadcast reaches every group
// member with it.

import { Counter } from 'k6/metrics';

import { connect } from './lib/protocols.js';

const requestsOk = new Counter('smoke_reply_ok');
const delivered = new Counter('smoke_delivered');
const mismatches = new Counter('smoke_mismatch');
const errors = new Counter('smoke_errors');

const WS_BASE = __ENV.WS_BASE;
const PROTOCOL = __ENV.PROTOCOL || 'chanx';
const CHECK = __ENV.CHECK || 'echo'; // echo | broadcast
const SUBSCRIBERS = parseInt(__ENV.SUBSCRIBERS || '3', 10);
const SETTLE_MS = parseInt(__ENV.SETTLE_MS || '1000', 10);
const WAIT_MS = 3000;

// A fraction, so a server that reads ts as an integer is caught.
const PAYLOAD = { data: 'smoke-test-payload', ts: 1234.5 };

export const options = {
  scenarios: { smoke: { executor: 'per-vu-iterations', vus: 1, iterations: 1, maxDuration: '30s' } },
  thresholds: {},
};

function same(payload) {
  if (payload === null || typeof payload !== 'object') return false;
  const keys = Object.keys(payload);
  return keys.length === 2 && payload.data === PAYLOAD.data && payload.ts === PAYLOAD.ts;
}

function fail(what) {
  errors.add(1);
  console.error(`${CHECK}: ${typeof what === 'string' ? what : JSON.stringify(what)}`);
}

function echo(resolve) {
  const done = () => {
    conn.close();
    resolve();
  };
  const conn = connect(PROTOCOL, WS_BASE, 'echo', {
    ready: () => conn.request(conn.encode(PAYLOAD)),
    reply: (payload) => {
      if (same(payload)) {
        requestsOk.add(1);
      } else {
        mismatches.add(1);
        console.error(`echo: replied ${JSON.stringify(payload)}`);
      }
      done();
    },
    error: (e) => fail(e),
  });
  setTimeout(done, WAIT_MS);
}

function broadcast(resolve) {
  const conns = [];
  let ready = 0;
  const event = (payload) => {
    if (same(payload)) {
      delivered.add(1);
    } else {
      mismatches.add(1);
      console.error(`broadcast: delivered ${JSON.stringify(payload)}`);
    }
  };
  const onReady = () => {
    ready += 1;
    if (ready < SUBSCRIBERS) return;
    setTimeout(() => {
      conns[0].publish(conns[0].encode(PAYLOAD));
      setTimeout(() => {
        conns.forEach((c) => c.close());
        resolve();
      }, WAIT_MS);
    }, SETTLE_MS);
  };
  for (let i = 0; i < SUBSCRIBERS; i += 1) {
    conns.push(connect(PROTOCOL, WS_BASE, 'broadcast', { ready: onReady, event, error: (e) => fail(e) }));
  }
  setTimeout(resolve, SETTLE_MS + WAIT_MS + 10000);
}

export default function () {
  return new Promise((resolve) => (CHECK === 'broadcast' ? broadcast(resolve) : echo(resolve)));
}

export function handleSummary(data) {
  return { stdout: JSON.stringify(data) };
}
