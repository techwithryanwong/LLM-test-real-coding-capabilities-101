export interface OrderView {
  id: string;
  currency?: string;
  totalCents?: number;
}

/**
 * Mirrors the storefront expression `(order.totalCents / 100).toFixed(2)`.
 * When the gateway omits totalCents this prints "$NaN".
 */
export function formatOrderTotal(order: OrderView): string {
  const cents = order.totalCents as number;
  return `$${(cents / 100).toFixed(2)}`;
}
