import type { IncomingMessage, ServerResponse } from 'node:http';

export const GROUP = 'bench';

export interface Payload {
  data: string;
  ts: number;
}

export const options = {
  port: Number(process.env.BENCH_PORT ?? 8000),
  redis: process.env.BENCH_LAYER === 'redis',
  redisUrl: process.env.REDIS_URL ?? 'redis://127.0.0.1:6399',
};

export function health(request: IncomingMessage, response: ServerResponse): void {
  if (request.url !== '/health') {
    response.writeHead(404).end();
    return;
  }
  response.writeHead(200, { 'content-type': 'application/json' }).end('{"status":"ok"}');
}
