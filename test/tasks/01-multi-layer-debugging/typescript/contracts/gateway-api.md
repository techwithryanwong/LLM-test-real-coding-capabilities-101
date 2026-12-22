# Public gateway API

`GET /api/orders/{id}` → `200 OK`

```json
{
  "id": "ord_1001",
  "currency": "USD",
  "subtotalCents": 3499,
  "taxCents": 289,
  "totalCents": 3788
}
```

- All money fields are non-negative integers in cents.
- The gateway obtains the order from the orders service, requests a quote from pricing v2, persists
  the pricing snapshot through the orders service, then returns the stored snapshot.
- If pricing returns an invalid quote, the gateway returns `502 Bad Gateway` and must not update the
  order's stored pricing.
- Unknown order → `404 Not Found`.
