// The baseline: ws on node:http written by hand, with the server's client set
// for the group.
import { createServer } from 'node:http';

import { WebSocket, WebSocketServer, type RawData } from 'ws';

import { health, options } from './shared.js';

function reframe(action: string, data: RawData): string {
  const { payload } = JSON.parse(data.toString());
  return JSON.stringify({ action, payload: { data: payload.data, ts: payload.ts } });
}

const echo = new WebSocketServer({ noServer: true });
echo.on('connection', (socket) => {
  socket.on('message', (data) => socket.send(reframe('echo_response', data)));
});

const broadcast = new WebSocketServer({ noServer: true });
broadcast.on('connection', (socket) => {
  socket.on('message', (data) => {
    const frame = reframe('broadcast_event', data);
    for (const peer of broadcast.clients) {
      if (peer.readyState === WebSocket.OPEN) peer.send(frame);
    }
  });
});

const routes: Record<string, WebSocketServer> = { '/ws/echo': echo, '/ws/broadcast': broadcast };

const server = createServer(health);
server.on('upgrade', (request, socket, head) => {
  const route = routes[request.url ?? ''];
  if (!route) {
    socket.destroy();
    return;
  }
  route.handleUpgrade(request, socket, head, (ws) => route.emit('connection', ws, request));
});
server.listen(options.port, '127.0.0.1');
