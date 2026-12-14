// The NestJS baseline: @nestjs/websockets gateways on the ws adapter, with the
// gateway's client set for the group.
import 'reflect-metadata';

import { Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { WsAdapter } from '@nestjs/platform-ws';
import { MessageBody, SubscribeMessage, WebSocketGateway, WebSocketServer } from '@nestjs/websockets';
import { WebSocket, type WebSocketServer as Server } from 'ws';

import { HealthController } from './nest-health.js';
import { options, type Payload } from './shared.js';

@WebSocketGateway({ path: '/ws/echo' })
class EchoGateway {
  @SubscribeMessage('echo')
  echo(@MessageBody() payload: Payload) {
    return { event: 'echo_response', data: { data: payload.data, ts: payload.ts } };
  }
}

@WebSocketGateway({ path: '/ws/broadcast' })
class BroadcastGateway {
  @WebSocketServer()
  server!: Server;

  @SubscribeMessage('broadcast')
  broadcast(@MessageBody() payload: Payload) {
    const frame = JSON.stringify({ event: 'broadcast_event', data: { data: payload.data, ts: payload.ts } });
    for (const peer of this.server.clients) {
      if (peer.readyState === WebSocket.OPEN) peer.send(frame);
    }
  }
}

@Module({ controllers: [HealthController], providers: [EchoGateway, BroadcastGateway] })
class AppModule {}

const app = await NestFactory.create(AppModule, { logger: false });
app.useWebSocketAdapter(new WsAdapter(app));
await app.listen(options.port, '127.0.0.1');
