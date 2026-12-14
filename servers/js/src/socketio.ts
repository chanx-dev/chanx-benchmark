// Socket.IO on node:http: a namespace per scenario, a room for the group.
import { createServer } from 'node:http';

import { createAdapter } from '@socket.io/redis-adapter';
import { createClient } from 'redis';
import { Server } from 'socket.io';

import { GROUP, health, options, type Payload } from './shared.js';

const server = createServer(health);
const io = new Server(server);

if (options.redis) {
  const publisher = createClient({ url: options.redisUrl });
  const subscriber = publisher.duplicate();
  await Promise.all([publisher.connect(), subscriber.connect()]);
  io.adapter(createAdapter(publisher, subscriber));
}

io.of('/echo').on('connection', (socket) => {
  socket.on('echo', (payload: Payload, reply: (payload: Payload) => void) => {
    reply({ data: payload.data, ts: payload.ts });
  });
});

const broadcast = io.of('/broadcast');
broadcast.on('connection', (socket) => {
  socket.join(GROUP);
  socket.on('broadcast', (payload: Payload) => {
    broadcast.to(GROUP).emit('broadcast_event', { data: payload.data, ts: payload.ts });
  });
});

server.listen(options.port, '127.0.0.1');
