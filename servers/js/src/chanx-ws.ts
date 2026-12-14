// chanx-js on node:http and ws.
import { createServer } from 'node:http';

import { consumer, createChanx } from '@chanx-js/server';
import { attachChanx } from '@chanx-js/server/node';

import {
  BroadcastEventMessage,
  BroadcastMessage,
  EchoMessage,
  EchoResponseMessage,
  layer,
} from './chanx-messages.js';
import { GROUP, health, options } from './shared.js';

const echo = consumer('/ws/echo', { name: 'echo' }).on(
  EchoMessage,
  { output: EchoResponseMessage },
  (message) => EchoResponseMessage.create(message.payload),
);

const broadcast = consumer('/ws/broadcast', { name: 'broadcast', groups: [GROUP] }).on(
  BroadcastMessage,
  { output: BroadcastEventMessage },
  (message, ctx) => ctx.broadcast(BroadcastEventMessage.create(message.payload)),
);

const chanx = createChanx({ consumers: [echo, broadcast], layers: { default: layer() } });
const server = createServer(health);
attachChanx(server, chanx);
server.listen(options.port, '127.0.0.1');
