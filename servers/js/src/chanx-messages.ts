import { InMemoryChannelLayer } from '@chanx-js/layers';
import { RedisPubSubChannelLayer } from '@chanx-js/layers/redis';
import { defineMessage } from '@chanx-js/server';
import { z } from 'zod';

import { options } from './shared.js';

const Payload = z.object({ data: z.string(), ts: z.number().default(0) });

export const EchoMessage = defineMessage('echo', Payload);
export const EchoResponseMessage = defineMessage('echo_response', Payload);
export const BroadcastMessage = defineMessage('broadcast', Payload);
export const BroadcastEventMessage = defineMessage('broadcast_event', Payload);

export function layer() {
  return options.redis
    ? new RedisPubSubChannelLayer({ hosts: [options.redisUrl] })
    : new InMemoryChannelLayer();
}
