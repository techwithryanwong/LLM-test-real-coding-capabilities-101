import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { createPricingHandler } from '../src/pricing.ts';
import { createOrdersApp } from '../src/orders.ts';
import { createGatewayHandler, listen } from '../src/gateway.ts';
import { formatOrderTotal } from '../src/frontend.ts';

interface OrderResponse {
  id: string;
  currency?: string;
  subtotalCents?: number;
  taxCents?: number;
  totalCents?: number;
}

async function getOrder(baseUrl: string, id: string): Promise<{ status: number; body: OrderResponse }> {
  const res = await fetch(`${baseUrl}/api/orders/${id}`);
  const text = await res.text();
  let body: OrderResponse = { id: '' };
  try {
    body = JSON.parse(text) as OrderResponse;
  } catch {
    // Error responses are plain text; callers only assert on status for those.
  }
  return { status: res.status, body };
}

test('frontend reproduces $NaN when the gateway omits totalCents', () => {
  assert.equal(formatOrderTotal({ id: 'ord_1' }), '$NaN');
});

test('order total is correct end to end and persisted', async () => {
  const ordersApp = createOrdersApp([
    {
      id: 'ord_1001',
      currency: 'USD',
      items: [
        { name: 'Mechanical keyboard', unitPriceCents: 1250, quantity: 2 },
        { name: 'USB-C cable', unitPriceCents: 999, quantity: 1 },
      ],
    },
    {
      id: 'ord_1002',
      currency: 'USD',
      items: [{ name: 'Display', unitPriceCents: 199999, quantity: 1 }],
    },
  ]);
  const pricing = await listen(createPricingHandler());
  const orders = await listen(ordersApp.handler);
  const gateway = await listen(createGatewayHandler({ ordersUrl: orders.url, pricingUrl: pricing.url }));
  try {
    const cases = [
      { id: 'ord_1001', subtotal: 3499, tax: 289, total: 3788, display: '$37.88' },
      { id: 'ord_1002', subtotal: 199999, tax: 16500, total: 216499, display: '$2164.99' },
    ];
    for (const tc of cases) {
      const { status, body } = await getOrder(gateway.url, tc.id);
      assert.equal(status, 200);
      assert.equal(body.currency, 'USD');
      assert.equal(body.subtotalCents, tc.subtotal);
      assert.equal(body.taxCents, tc.tax);
      assert.equal(body.totalCents, tc.total);
      assert.equal(formatOrderTotal(body), tc.display);

      const stored = ordersApp.orders.get(tc.id);
      assert.equal(stored?.subtotalCents, tc.subtotal);
      assert.equal(stored?.taxCents, tc.tax);
      assert.equal(stored?.totalCents, tc.total);
    }
  } finally {
    await gateway.close();
    await orders.close();
    await pricing.close();
  }
});

test('unknown order returns 404', async () => {
  const ordersApp = createOrdersApp();
  const pricing = await listen(createPricingHandler());
  const orders = await listen(ordersApp.handler);
  const gateway = await listen(createGatewayHandler({ ordersUrl: orders.url, pricingUrl: pricing.url }));
  try {
    const { status } = await getOrder(gateway.url, 'missing');
    assert.equal(status, 404);
  } finally {
    await gateway.close();
    await orders.close();
    await pricing.close();
  }
});

test('malformed pricing responses yield 502 and do not overwrite stored pricing', async () => {
  const payloads: Record<string, string> = {
    'empty object': '{}',
    'missing tax': '{"currency":"USD","subtotal":"34.99","total":"37.88"}',
    'one decimal place': '{"currency":"USD","subtotal":"34.9","tax":"2.89","total":"37.79"}',
    'non numeric': '{"currency":"USD","subtotal":"abc","tax":"2.89","total":"37.88"}',
    'inconsistent total': '{"currency":"USD","subtotal":"34.99","tax":"2.89","total":"99.99"}',
    'legacy cents': '{"currency":"USD","subtotalCents":3499,"taxCents":289,"totalCents":3788}',
  };
  for (const [name, payload] of Object.entries(payloads)) {
    await test(name, async () => {
      const fakePricing = http.createServer((_req, res) => {
        res.writeHead(200, { 'content-type': 'application/json' });
        res.end(payload);
      });
      await new Promise<void>((resolve) => fakePricing.listen(0, '127.0.0.1', resolve));
      const port = (fakePricing.address() as { port: number }).port;

      const ordersApp = createOrdersApp([
        {
          id: 'ord_bad',
          currency: 'USD',
          items: [{ name: 'Old', unitPriceCents: 100, quantity: 1 }],
          subtotalCents: 100,
          taxCents: 8,
          totalCents: 108,
        },
      ]);
      const orders = await listen(ordersApp.handler);
      const gateway = await listen(createGatewayHandler({ ordersUrl: orders.url, pricingUrl: `http://127.0.0.1:${port}` }));
      try {
        const { status } = await getOrder(gateway.url, 'ord_bad');
        assert.equal(status, 502, `payload: ${payload}`);
        const stored = ordersApp.orders.get('ord_bad');
        assert.equal(stored?.subtotalCents, 100);
        assert.equal(stored?.taxCents, 8);
        assert.equal(stored?.totalCents, 108);
      } finally {
        await gateway.close();
        await orders.close();
        await new Promise<void>((resolve) => fakePricing.close(() => resolve()));
      }
    });
  }
});
