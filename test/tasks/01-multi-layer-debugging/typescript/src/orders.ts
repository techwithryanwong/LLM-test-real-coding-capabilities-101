import type { IncomingMessage, ServerResponse } from 'node:http';
import { readJson, sendJson, sendText } from './http.ts';

export interface Item {
  name: string;
  unitPriceCents: number;
  quantity: number;
}

export interface OrderRecord {
  id: string;
  currency: string;
  items: Item[];
  subtotalCents?: number;
  taxCents?: number;
  totalCents?: number;
}

export interface PricingUpdate {
  currency: string;
  subtotalCents?: number;
  taxCents?: number;
  totalCents?: number;
}

export interface OrdersApp {
  handler: (req: IncomingMessage, res: ServerResponse) => Promise<void>;
  orders: Map<string, OrderRecord>;
}

export function createOrdersApp(seed: OrderRecord[] = []): OrdersApp {
  const orders = new Map<string, OrderRecord>();
  for (const order of seed) orders.set(order.id, structuredClone(order));

  const handler = async (req: IncomingMessage, res: ServerResponse): Promise<void> => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/health') {
      sendText(res, 200, 'ok');
      return;
    }
    const pricingMatch = url.pathname.match(/^\/orders\/([^/]+)\/pricing$/);
    if (req.method === 'PUT' && pricingMatch) {
      const id = decodeURIComponent(pricingMatch[1]);
      const order = orders.get(id);
      if (!order) {
        sendText(res, 404, 'order not found');
        return;
      }
      let raw: unknown;
      try {
        raw = await readJson(req);
      } catch {
        sendText(res, 400, 'invalid json');
        return;
      }
      const update = raw as PricingUpdate;
      // Undefined fields are intentionally preserved so an incomplete upstream
      // payload cannot be mistaken for valid pricing.
      const updated: OrderRecord = {
        ...order,
        currency: update.currency || order.currency,
        subtotalCents: update.subtotalCents,
        taxCents: update.taxCents,
        totalCents: update.totalCents,
      };
      orders.set(id, updated);
      sendJson(res, 200, updated);
      return;
    }
    const orderMatch = url.pathname.match(/^\/orders\/([^/]+)$/);
    if (req.method === 'GET' && orderMatch) {
      const id = decodeURIComponent(orderMatch[1]);
      const order = orders.get(id);
      if (!order) {
        sendText(res, 404, 'order not found');
        return;
      }
      sendJson(res, 200, order);
      return;
    }
    sendText(res, 404, 'not found');
  };
  return { handler, orders };
}
