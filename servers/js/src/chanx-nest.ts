// chanx-js for NestJS.
import 'reflect-metadata';

import { ChanxConsumer, ChanxModule, Ctx, On, Payload } from '@chanx-js/nestjs';
import type { Context, MessageOf } from '@chanx-js/server';
import { Module } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';

import {
  BroadcastEventMessage,
  BroadcastMessage,
  EchoMessage,
  EchoResponseMessage,
  layer,
} from './chanx-messages.js';
import { HealthController } from './nest-health.js';
import { GROUP, options, type Payload as Body } from './shared.js';

type BroadcastContext = Context<'/ws/broadcast', unknown, unknown, MessageOf<typeof BroadcastEventMessage>>;

@ChanxConsumer('/ws/echo', { name: 'echo' })
class EchoGateway {
  @On(EchoMessage, { output: EchoResponseMessage })
  echo(@Payload() payload: Body) {
    return EchoResponseMessage.create(payload);
  }
}

@ChanxConsumer('/ws/broadcast', { name: 'broadcast', groups: [GROUP] })
class BroadcastGateway {
  @On(BroadcastMessage, { output: BroadcastEventMessage })
  broadcast(@Payload() payload: Body, @Ctx() ctx: BroadcastContext) {
    return ctx.broadcast(BroadcastEventMessage.create(payload));
  }
}

@Module({
  imports: [ChanxModule.forRoot({ layers: { default: layer() } })],
  controllers: [HealthController],
  providers: [EchoGateway, BroadcastGateway],
})
class AppModule {}

const app = await NestFactory.create(AppModule, { logger: false });
await app.listen(options.port, '127.0.0.1');
