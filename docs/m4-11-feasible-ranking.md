# M4-11 – Huế demo with feasible plans ranked

Owner: M4. Test: `backend/tests/test_m4_11_feasible_ranking.py`.
Fixture: `backend/tests/fixtures/hue_feasible_ranking.json`.

## Result

Three 3-day Huế candidates (2 travellers, budget 6,000,000 VND) built only from
places that have a price, parseable opening hours and a leg in
`travel_matrix.json`. With the evidence below, all three are `FEASIBLE` and
ranked:

| Rank | Plan | Travel (min, estimated) | C | P_current | Score |
|---|---|---|---|---|---|
| 1 | B | 33 | 0.36 | 1.0 | 74.4 |
| 2 | C | 54 | 0.31 | 1.0 | 72.2 |
| 3 | A | 19 | 0.29 | 1.0 | 71.8 |

Score uses `S = 0.6P + 0.4C` (TPVA-93). All plans match both interests, so the
order is decided by cost (C) alone: B leaves the most budget. Travel minutes are
still checked as hard constraints and reported, but no longer change the order
(under the old formula with T, A ranked first at 78.8).

No check was relaxed to produce this. The fixture adds two pieces of **test
evidence** that the real dataset does not have yet. Both are applied only inside
the test, never written to `data/`.

## What the real dataset is missing (for M2)

`test_real_dataset_blocks_feasible` fixes this list. On the real data the same
plans are `UNVERIFIED`, and the only failing check is `BUDGET`. Schedule and
travel checks already pass.

1. **Dining prices are not verified.** All 10 Huế restaurants have
   `priceStatus: ESTIMATED` or no `avgPricePerPersonVnd` (`REST_H_01`,
   `REST_H_05`). A plan needs at least one dining cost to confirm the budget.
   Needed: `avgPricePerPersonVnd` with a source and `priceStatus: VERIFIED`
   for a few restaurants (TPVA-86).
2. **No trusted transport/accommodation quote.** Hotel prices are `ESTIMATED` or
   unverified from-prices, transport rows have `sourceStatus: PENDING`, so
   `trusted_supplemental_costs()` returns nothing. Needed: a
   `supplementalCostQuotes` record (group, VND, `evidenceStatus: VERIFIED`,
   source), or a team decision on how the demo supplies these two totals.
3. **Restaurants have no coordinates.** The matrix has restaurant↔restaurant
   legs only, so a day cannot go from an attraction to a restaurant without an
   `UNSUPPORTED_LEG`. The fixture works around this by keeping meals and
   sightseeing on separate days. Needed: coordinates for restaurants (TPVA-86).
4. Only `ATTR_H_01`, `ATTR_H_02`, `ATTR_H_03` and `ATTR_H_09` have a price with
   status `KNOWN`. The other attractions with price 0 are marked unverified.

Until 1 and 2 are fixed, the live demo cannot show a `FEASIBLE` plan, so it
cannot show ranking either. This is expected behaviour under the goal's rule
"missing essential costs → budget cannot be confirmed".
