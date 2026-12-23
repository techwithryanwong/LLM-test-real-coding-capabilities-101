# CS-2291: Added company missing from chart

**From:** client, Research team
**Priority:** High
**Opened:** 2025-12-18

> On the lodging peers chart I added Novasoft (NOVA) to Harbor, Skyline, Pinnacle and Wavecrest. The chart
> came back fine and the title even says Novasoft, but there's no Novasoft line. Same thing on some other
> charts when I add a company. Also our "since 2004" charts look short. Can you fix this properly? We have
> ~200 library charts and can't rebuild them.

**Support notes:**
- Reproduced on chart `c001` (lodging peers) and `c002` (software names, adding CLDX). Both return
  `status: ok`. See `docs/logs/redraw-2025-12-18.log`.
- The client has asked twice whether "since 2004" means 2004 or 2006.
- Engineering noted that `test_cache_freshness` has been failing on CI now and then this week. It's probably
  related to the caching, so check it while you're in there.
