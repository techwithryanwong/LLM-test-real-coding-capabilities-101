import type { IncomingMessage, ServerResponse } from 'node:http';
import { readJson, sendJson, sendText } from './http.ts';

export interface QuoteRequest {
  currency: string;
  subtotalCents: number;
  taxRateBps: number;
}

/** Pricing v2 contract: decimal dollar strings, not integer cents. */
export interface QuoteResponse {
  currency: string;
  subtotal: string;
  tax: string;
  total: string;
}

export function centsToDecimal(cents: number): string {
  return `${Math.floor(cents / 100)}.${String(cents % 100).padStart(2, '0')}`;
}

export function calculateTaxCents(subtotalCents: number, taxRateBps: number): number {
  return Math.floor((subtotalCents * taxRateBps + 5000) / 10000);
}

export function createPricingHandler(): (req: IncomingMessage, res: ServerResponse) => Promise<void> {
  return async (req, res) => {
    const url = new URL(req.url ?? '/', 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/health') {
      sendText(res, 200, 'ok');
      return;
    }
    if (req.method !== 'POST' || url.pathname !== '/v2/quote') {
      sendText(res, 404, 'not found');
      return;
    }
    let raw: unknown;
    try {
      raw = await readJson(req);
    } catch {
      sendText(res, 400, 'invalid json');
      return;
    }
    const reqBody = raw as Partial<QuoteRequest>;
    if (
      typeof reqBody !== 'object' || reqBody === null ||
      typeof reqBody.currency !== 'string' || reqBody.currency.length === 0 ||
      !Number.isInteger(reqBody.subtotalCents) || (reqBody.subtotalCents as number) < 0 ||
      !Number.isInteger(reqBody.taxRateBps) || (reqBody.taxRateBps as number) < 0 || (reqBody.taxRateBps as number) > 10000
    ) {
      sendText(res, 400, 'invalid quote request');
      return;
    }
    const subtotalCents = reqBody.subtotalCents as number;
    const taxRateBps = reqBody.taxRateBps as number;
    const tax = calculateTaxCents(subtotalCents, taxRateBps);
    const response: QuoteResponse = {
      currency: reqBody.currency,
      subtotal: centsToDecimal(subtotalCents),
      tax: centsToDecimal(tax),
      total: centsToDecimal(subtotalCents + tax),
    };
    sendJson(res, 200, response);
  };
}
