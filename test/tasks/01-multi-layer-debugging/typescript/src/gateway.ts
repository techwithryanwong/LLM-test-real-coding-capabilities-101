import http, { type IncomingMessage, type ServerResponse } from 'node:http';
import { readBody, sendJson, sendText } from './http.ts';

export interface GatewayOptions {
  ordersUrl: string;
  pricingUrl: string;
}

interface LegacyQuote {
  currency?: string;
  subtotalCents?: number;
  taxCents?: number;
  totalCents?: number;
}

interface OrderFromOrders {
  id: string;
  currency: string;
  items: Array<{ name: string; unitPriceCents: number; quantity: number }>;
}

interface HttpResponse {
  status: number;
  text: string;
}

async function request(url: string, init?: RequestInit): Promise<HttpResponse> {
  const res = await fetch(url, init);
  return { status: res.status, text: await res.text() };
}

const DEFAULT_TAX_RATE_BPS = 825;

export function createGatewayHandler(options: GatewayOptions): (req: IncomingMessage, res: ServerResponse) => Promise<void> {
  const ordersUrl = options.ordersUrl.replace(/\/+$/, '');
  const pricingUrl = options.pricingUrl.replace(/\/+$/, '');

  return async (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/health') {
      sendText(res, 200, 'ok');
      return;
    }
    const match = url.pathname.match(/^\/api\/orders\/([^/]+)$/);
    if (req.method !== 'GET' || !match) {
      sendText(res, 404, 'not found');
      return;
    }
    const id = decodeURIComponent(match[1]);

    const orderRes = await request(`${ordersUrl}/orders/${encodeURIComponent(id)}`);
    if (orderRes.status === 404) {
      sendText(res, 404, 'order not found');
      return;
    }
    if (orderRes.status !== 200) {
      sendText(res, 502, 'orders service error');
      return;
    }
    const order = JSON.parse(orderRes.text) as OrderFromOrders;
    const subtotal = order.items.reduce((sum, item) => sum + item.unitPriceCents * item.quantity, 0);

    const quoteRes = await request(`${pricingUrl}/v2/quote`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ currency: order.currency, subtotalCents: subtotal, taxRateBps: DEFAULT_TAX_RATE_BPS }),
    });
    if (quoteRes.status !== 200) {
      sendText(res, 502, 'pricing service error');
      return;
    }

    // BUG: pricing v2 returns decimal dollar strings ("subtotal", "tax", "total").
    // Reading legacy cents fields silently produces undefined values.
    const quote = JSON.parse(quoteRes.text) as LegacyQuote;
    const update = {
      currency: quote.currency || order.currency,
      subtotalCents: quote.subtotalCents,
      taxCents: quote.taxCents,
      totalCents: quote.totalCents,
    };

    const putRes = await request(`${ordersUrl}/orders/${encodeURIComponent(id)}/pricing`, {
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(update),
    });
    if (putRes.status === 404) {
      sendText(res, 404, 'order not found');
      return;
    }
    if (putRes.status !== 200) {
      sendText(res, 502, 'failed to persist pricing');
      return;
    }
    res.writeHead(200, { 'content-type': 'application/json' });
    res.end(putRes.text);
  };
}

export async function listen(handler: (req: IncomingMessage, res: ServerResponse) => Promise<void> | void): Promise<{ url: string; close: () => Promise<void> }> {
  const server = http.createServer((req, res) => {
    Promise.resolve(handler(req, res)).catch(() => {
      sendText(res, 500, 'internal error');
    });
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('no address');
  return {
    url: `http://127.0.0.1:${address.port}`,
    close: () => new Promise<void>((resolve, reject) => server.close((err) => (err ? reject(err) : resolve()))),
  };
}

export { readBody, sendJson };
