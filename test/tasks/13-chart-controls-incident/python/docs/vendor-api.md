# Market data vendor: API reference (v1)

Base URL in production: `https://api.vendor.example/v1`. Locally, use `python3 -m fakevendor` on
`http://127.0.0.1:8801/v1`, which has the same behaviour. Authenticate with the `X-Api-Key` header.

## Endpoints

### `GET /v1/symbols?kind=&sector=&industry=`
Every symbol, filtered by any of the given fields (case-insensitive). Returns
`{"symbols": [{symbol, name, kind, sector, industry}]}`. `kind` is `stock` or `etf`. ETFs have no sector or
industry.

### `GET /v1/profile?symbol=X`
One symbol's profile. It has `symbol, name, kind, sector, industry, country, currency, reportingCurrency,
listed, delisted, fiscalYearEnd, isAdr`. A changed ticker also carries `formerSymbol` and `symbolChanged`;
its whole history is served under the current ticker. Unknown symbols return `404 {"error": "unknown symbol X"}`.

### `GET /v1/history?symbol=X&from=YYYY-MM-DD&to=YYYY-MM-DD`
Daily rows between `from` and `to`, inclusive: `{"symbol", "rows": [{date, close, adjClose, volume,
dividend, split}]}`.
- `close` is the price as traded that day. `adjClose` is adjusted for splits and dividends, on today's share
  basis. Use `adjClose` for returns.
- Rows are ordered **newest first**.
- Delisted symbols have no rows after their delisting date. Newly listed symbols have none before listing.

### `GET /v1/statements?symbol=X&page=N&limit=L`
Quarterly income statements, newest period first, `limit` ≤ 40 per page. Each response has `nextPage`
(`null` on the last page). Every filing is returned. A restated quarter appears once per `revision` (0 =
as first filed), so use the highest revision. Amounts are in the filer's `reportingCurrency`. Fiscal years
need not end in December, so `fiscalYear` / `fiscalQuarter` follow the company's own calendar.

## Limits

| Limit | Value |
|---|---|
| Requests | token bucket per key: 8 burst, 4 per second sustained. Over the limit: `429` with `Retry-After` (seconds) |
| Rows per history response | **5,000**. Longer ranges return the newest 5,000 rows only |
| Statement page size | 40 |
| Outages | an upstream feed outage returns `503` with `Retry-After`; retry a few times, then give up |

## Changelog

- **2024-03**: history responses capped at 5,000 rows (previously unlimited).
- **2023-11**: `adjClose` now includes dividends as well as splits.
- **2023-06**: statements return every revision instead of the latest only.
