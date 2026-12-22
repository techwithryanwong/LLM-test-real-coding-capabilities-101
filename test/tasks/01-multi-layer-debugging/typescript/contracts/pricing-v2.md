# Pricing service — v2 quote API

`POST /v2/quote`

Request body:

```json
{ "currency": "USD", "subtotalCents": 3499, "taxRateBps": 825 }
```

- `subtotalCents`: non-negative integer
- `taxRateBps`: integer basis points, `0..10000` (825 = 8.25%)

Response `200 OK`:

```json
{ "currency": "USD", "subtotal": "34.99", "tax": "2.89", "total": "37.88" }
```

- All money values are decimal **dollar strings** with exactly two fractional digits.
- Tax is rounded half-up to the nearest cent: `floor((subtotalCents * taxRateBps + 5000) / 10000)`.
- Any other pricing response that is missing a field, has the wrong type/format, or whose
  `total` is not `subtotal + tax` is invalid and must not be treated as a quote.
