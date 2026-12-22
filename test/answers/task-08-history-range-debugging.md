# Task 08 — History range debugging

**Root cause:** `loader.load_holdings` kept only the single most recent filing across the whole history — `latest = f` whenever `f["accepted"] > latest["accepted"]` — instead of the latest filing per reporting period. Everything else was silently dropped, so each fund ended up with one "period" (the single most recent filing overall, usually outside the requested range), and every chart got the note `"not enough history"`. Nothing failed loudly because the loader returned a well-formed but empty rows list — the metrics and chart layers are dumb renderers that faithfully render whatever they're handed.

**Fix:** the loader now groups filings by `period`, keeps the latest `accepted` filing per period inside `[start, end]` (inclusive), and emits one row per reporting period per fund, in period order. One vendor call per fund per chart.

**Verification:** `python3 -m unittest discover -s tests -t .` passes (3/3), including GRWX with 5 points and VALX with 3, plus one vendor call per fund.
