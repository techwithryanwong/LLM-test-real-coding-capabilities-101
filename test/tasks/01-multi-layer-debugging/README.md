# Task 01 — Multi-Layer Debugging Across Services

## Scenario

A customer occasionally sees **`$NaN`** as the order total in the storefront, even though every
request in the browser network panel returned HTTP 200. The request path is:

```
frontend  ──►  API gateway  ──►  orders service
                    │
                    └──────────►  pricing service
```

Three services are involved. The pricing service was recently upgraded to its v2 quote API, which
returns decimal **dollar strings**:

```json
{
  "currency": "USD",
  "subtotal": "34.99",
  "tax": "2.89",
  "total": "37.88"
}
```

The public gateway contract is documented in `contracts/gateway-api.md`, and the pricing v2
contract is documented in `contracts/pricing-v2.md` inside each language project. The gateway must
return and persist integer cents for the order.

## Your job

1. Reproduce the bad total with the provided tests.
2. Trace the request through gateway, pricing, and orders to find where the contract is broken.
3. Fix the root cause at the integration boundary. Do **not** mask it by hard-coding totals or only
   adding a frontend fallback: the user still has no correct total, and a malformed pricing response
   must not be persisted as if it were valid.
4. Make the gateway reject malformed/incomplete pricing responses with **HTTP 502** and leave the
   order's stored pricing untouched.

## Rules

- Keep the pricing service's v2 response format unchanged.
- The gateway response must contain integer `subtotalCents`, `taxCents`, and `totalCents` fields.
- Compute tax in pricing with half-up rounding to the nearest cent.
- Work only in the language project you were assigned (`go/` or `typescript/`). Both implement the
  same contracts and the same faults.

## Run the tests

```sh
# Go
cd go && go test ./...

# TypeScript (Node 22+, no dependencies, no build step)
cd typescript && npm test
```

Initially the end-to-end total tests and the malformed-response test fail. A correct fix makes all
tests pass.

## Acceptance criteria

- `GET /api/orders/{id}` returns the correct subtotal, tax, and total in cents for any valid order.
- The orders service persists the same correct pricing snapshot.
- A 200 response from pricing with missing fields, non-decimal values, or an inconsistent total
  causes the gateway to return 502 and does not overwrite stored pricing.
- The frontend renders a valid dollar amount for every order returned by the fixed gateway.
- The pricing service remains unchanged and its tests still pass.

## Deliverable

The modified source files in your assigned language project. Include a short root-cause note in
your final response: which hop broke the contract, why it was silent, and what you changed.
