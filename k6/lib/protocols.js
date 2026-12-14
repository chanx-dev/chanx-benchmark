// One connection in the wire protocol of the server under test, so every scenario sends
// the same payloads whatever the server speaks.
//
//   const conn = connect(PROTOCOL, WS_BASE, 'echo' | 'broadcast', {
//     ready, reply(payload), event(payload), other, error, close,
//   });
//   conn.request(conn.encode(payload));   // answered by reply(payload)
//   conn.publish(conn.encode(payload));   // every group member gets event(payload)

import { WebSocket } from 'k6/websockets';

const ROUTES = { echo: '/ws/echo', broadcast: '/ws/broadcast' };
const noop = () => {};

function handlers(on) {
  return {
    ready: on.ready || noop,
    reply: on.reply || noop,
    event: on.event || noop,
    other: on.other || noop,
    error: on.error || noop,
    close: on.close || noop,
  };
}

function base(ws, h) {
  ws.onerror = (e) => h.error(e);
  ws.onclose = () => h.close();
  return {
    encode: (payload) => JSON.stringify(payload),
    close: () => {
      try {
        ws.close();
      } catch (e) {
        // already closing
      }
    },
  };
}

// {name, body} JSON frames, one route per scenario.
function named(nameKey, bodyKey) {
  const echoHead = `{"${nameKey}":"echo","${bodyKey}":`;
  const broadcastHead = `{"${nameKey}":"broadcast","${bodyKey}":`;
  return (url, scenario, on) => {
    const h = handlers(on);
    const ws = new WebSocket(url + ROUTES[scenario]);
    const conn = base(ws, h);
    conn.request = (body) => ws.send(`${echoHead}${body}}`);
    conn.publish = (body) => ws.send(`${broadcastHead}${body}}`);
    ws.onopen = () => h.ready();
    ws.onmessage = (e) => {
      let msg;
      try {
        msg = JSON.parse(e.data);
      } catch (err) {
        h.error(err);
        return;
      }
      const name = msg[nameKey];
      if (name === 'echo_response') h.reply(msg[bodyKey]);
      else if (name === 'broadcast_event') h.event(msg[bodyKey]);
      else h.other(msg);
    };
    return conn;
  };
}

// Socket.IO v4 on Engine.IO v4: a namespace per scenario, a request is an event with an
// acknowledgement.
function socketio(url, scenario, on) {
  const h = handlers(on);
  const ns = `/${scenario}`;
  const ws = new WebSocket(`${url}/socket.io/?EIO=4&transport=websocket`);
  const conn = base(ws, h);
  let ack = 0;
  conn.request = (body) => {
    ack += 1;
    ws.send(`42${ns},${ack}["echo",${body}]`);
  };
  conn.publish = (body) => ws.send(`42${ns},["broadcast",${body}]`);
  ws.onmessage = (e) => {
    const data = e.data;
    const engine = data[0];
    if (engine === '4') {
      const kind = data[1];
      // 4<kind>[/namespace,][ack id]<json>
      let at = 2;
      if (data[at] === '/') at = data.indexOf(',', at) + 1;
      try {
        if (kind === '3') {
          while (data.charCodeAt(at) >= 48 && data.charCodeAt(at) <= 57) at += 1;
          h.reply(JSON.parse(data.slice(at))[0]);
        } else if (kind === '2') {
          const packet = JSON.parse(data.slice(at));
          if (packet[0] === 'broadcast_event') h.event(packet[1]);
          else h.other(packet);
        } else if (kind === '0') {
          h.ready();
        } else {
          h.error(data);
        }
      } catch (err) {
        h.error(err);
      }
    } else if (engine === '0') {
      ws.send(`40${ns},`);
    } else if (engine === '2') {
      ws.send('3');
    }
  };
  return conn;
}

// Centrifuge's JSON protocol: a request is an RPC, a broadcast a publication. One frame
// may carry several newline-separated replies.
function centrifuge(url, scenario, on) {
  const h = handlers(on);
  const ws = new WebSocket(`${url}/connection/websocket`);
  const conn = base(ws, h);
  let id = 2;
  let pong = false;
  conn.request = (body) => {
    id += 1;
    ws.send(`{"id":${id},"rpc":{"method":"echo","data":${body}}}`);
  };
  conn.publish = (body) => {
    id += 1;
    ws.send(`{"id":${id},"publish":{"channel":"bench","data":${body}}}`);
  };
  const one = (line) => {
    if (line === '{}') {
      if (pong) ws.send('{}');
      return;
    }
    const msg = JSON.parse(line);
    if (msg.push) {
      if (msg.push.pub) h.event(msg.push.pub.data);
      else h.other(msg);
    } else if (msg.rpc) {
      h.reply(msg.rpc.data);
    } else if (msg.error) {
      h.error(msg.error);
    } else if (msg.connect) {
      pong = !!msg.connect.pong;
      if (scenario === 'broadcast') ws.send('{"id":2,"subscribe":{"channel":"bench"}}');
      else h.ready();
    } else if (msg.subscribe) {
      h.ready();
    } else {
      h.other(msg);
    }
  };
  ws.onopen = () => ws.send('{"id":1,"connect":{}}');
  ws.onmessage = (e) => {
    try {
      const data = e.data;
      if (data.indexOf('\n') === -1) one(data);
      else data.split('\n').forEach((line) => line && one(line));
    } catch (err) {
      h.error(err);
    }
  };
  return conn;
}

const PROTOCOLS = {
  chanx: named('action', 'payload'),
  nest: named('event', 'data'),
  socketio,
  centrifuge,
};

export function connect(protocol, url, scenario, on) {
  const open = PROTOCOLS[protocol];
  if (!open) throw new Error(`unknown protocol ${protocol}`);
  return open(url, scenario, on);
}
