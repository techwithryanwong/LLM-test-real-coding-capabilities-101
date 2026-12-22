# Task 01 — Multi-layer debugging

**Root cause:** the gateway (`gateway/service.go` / `src/gateway.ts`) decoded the pricing v2 response into the **legacy cents shape** (`legacyQuote`), which has no fields for the v2 decimal-dollar strings. `encoding/json` (Go) and `JSON.parse` (TS) silently ignore unknown fields and leave the cents fields `nil`/`undefined`. The gateway then persisted a mostly-empty pricing snapshot and the frontend rendered `$NaN`.

**Where it was silent:** the pricing service itself was fine — it was returning a valid v2 response. The contract break was at the gateway → pricing boundary: the response schema and the code disagreed. The orders service did not reject the empty snapshot either (it faithfully persisted what the gateway sent).

**Fix (both languages):**
- Gateway decodes pricing v2 as `{currency, subtotal, tax, total}` — decimal dollar strings.
- Parses each with a strict validator (exactly two fractional digits, no sign, no leading zeros except bare `0`, whole part < 15 digits, safe integer).
- Validates the quote: currency present and equal to the order's currency (required by the reference), total === subtotal + tax, all values representable.
- On any invalid response: return HTTP 502 and never call the orders service (no pricing update is attempted).
- Frontend was left unchanged: the symptom reproduction test (`$NaN` for a missing total) is expected behavior — the real fix is that the gateway always returns integer `totalCents` for any valid order.

**Verification:** `go test ./...` and `npm test` both pass (10/10 TS tests, all Go tests incl. malformed-response and end-to-end cases).
