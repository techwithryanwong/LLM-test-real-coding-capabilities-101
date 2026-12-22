# Answer key — Task 01: Multi-Layer Debugging Across Services

## Root cause

The **API gateway** still decodes the pricing service's `/v2/quote` response as the old
`{subtotalCents, taxCents, totalCents}` shape. Pricing v2 returns decimal dollar strings under
`subtotal`, `tax`, and `total`. Both Go's `encoding/json` and JavaScript object access ignore the
missing legacy fields, so the gateway sends a quote with nil/undefined cents to the orders service.
The orders service stores those missing values, returns HTTP 200, and the frontend evaluates
`undefined / 100`, producing `$NaN`. All three hops return 200; the failure is the silent contract
mismatch at the gateway boundary.

Misleading details in the starter: the pricing service is correct, the orders service intentionally
preserves missing values instead of coercing them to zero, and the frontend's arithmetic is normal.

## Reference fix

Overlay `solution/go/` and/or `solution/typescript/` onto the starter project:

- Go: `gateway/service.go` — strict v2 decoder (`parsePricingQuote`) that requires the four string
  fields, validates two-decimal non-negative amounts, checks `subtotal + tax == total`, converts to
  integer cents, and returns 502 before writing to orders when the quote is invalid.
- TypeScript: `src/gateway.ts` — equivalent strict `parseQuote` validation and mapping.

Only `go/gateway/service.go` and `typescript/src/gateway.ts` need to change. Pricing, orders, and
frontend stay untouched.

## Expected test result after fix

```sh
cd go && go test ./...                         # PASS
cd typescript && npm test                      # PASS (10/10)
```

Starter state: end-to-end totals and malformed-response tests fail in both languages.

## Scoring (0–4)

| Points | Criterion |
| --- | --- |
| 1 | Correctly identifies the gateway's stale v2 decoding as the root cause (not pricing math or the frontend). |
| 1 | Converts decimal dollar strings to integer cents accurately, including values above `Number.MAX_SAFE_INTEGER / 100` if using Go (TS uses safe-integer validation). |
| 1 | Rejects malformed/incomplete/inconsistent quotes with 502 before persisting to orders. |
| 1 | Persists and returns the correct pricing snapshot; frontend renders a real dollar amount; v2 pricing contract unchanged. |

Award 0 of 4 if the candidate only patches `frontend` to print `$0.00`/hide the error, changes pricing
v2 to return cents, hard-codes totals, or persists a zero/partial quote on malformed input.

## Grader notes

- Tests are intentionally visible in the starter. Hidden evaluation may additionally swap the tax
  rate or seed orders with more items; the gateway must compute subtotal from items and send
  `taxRateBps: 825` as the app does.
- Valid quotes with extra unknown fields should be rejected (strict contract) in the reference;
  accepting harmless extra fields is acceptable only if all malformed test payloads still fail.
- Reject any solution that modifies tests to pass.
