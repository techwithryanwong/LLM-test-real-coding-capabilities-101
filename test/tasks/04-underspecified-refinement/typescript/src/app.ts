import type { IncomingMessage, ServerResponse } from 'node:http';
import { Catalog } from './catalog.ts';

/**
 * Create the catalog HTTP app.
 *
 * `dataFile` is the JSON persistence path for favorite state. It may not exist
 * yet when the app is created.
 */
export function createApp(dataFile: string, catalog: Catalog = new Catalog()): (req: IncomingMessage, res: ServerResponse) => void {
  void dataFile;
  return (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/health') {
      res.writeHead(200, { 'content-type': 'text/plain; charset=utf-8' });
      res.end('ok');
      return;
    }
    if (req.method === 'GET' && url.pathname === '/api/items') {
      sendJson(res, 200, catalog.list());
      return;
    }
    sendJson(res, 404, { error: 'not found' });
  };
}

function sendJson(res: ServerResponse, status: number, body: unknown): void {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
}
