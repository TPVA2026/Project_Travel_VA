# Candidate generation recovery: data and evidence audit (2026-12-16)

## Scope

This note documents **what is confirmed in the repository** and what still requires genuine evidence. It does not treat estimated values as verified, does not populate unknown travel times with zero, and does not claim 3/3 FEASIBLE for every destination.

## Confirmed constraints and gaps

- The itinerary generator requires **at least four distinct sightseeing places and two distinct dining places each day**. A requested three-day trip therefore needs twelve sightseeing slots, although an attraction may be revisited across days where the diversity rules permit.
- The Huế dataset currently contains **ten curated dining venues** (see `backend/app/data/Hue/restaurants.json`). `REST_H_03` (Gia Hoi Bun Giam Nuoc) is recorded with hours **15:00–18:00** and cannot serve a lunch slot at 11:00. Do not change those hours to make a plan pass.
- The `mealOptions` planning context already classifies lunch/dinner eligibility from the recorded hours. Invalid lunch placement is a generation/repair problem, not justification to rewrite source data.
- The source-of-truth for explicit directed routes is `backend/app/data/travel_matrix.json`. When a route is absent, coordinate-derived durations are **estimated** planning evidence only. They are not verified directions, and they must not be used to silently convert `UNVERIFIED` to `FEASIBLE`.
- Per `backend/app/data/README.md`, reference transport fares outside Huế are generally absent, and the provided fares are estimates without confirmed booking quotes. Missing transport or lodging costs cannot be counted as zero.

## Changes on PR #152

- Make daily sightseeing/dining constraints explicit at generation time.
- Re-prompt for exact day count during compact repair, with a bounded retry.
- Allow a hydration failure in initial compact generation to enter the repair flow. Accept a recovered plan **only after full schema, grounding, attraction/dining, hotel, travel-gap and metadata checks**.
- Improve repair guidance for out-of-hours restaurants, daily variety, and travel gaps.
- Keep duplicate missing-route warnings out of the post-edit display without removing backend checks.

## Remaining work requiring independent verified source material

1. Confirm current opening hours and seasonal availability for venues with ambiguous or unverified hours. Retain the original source and observation date.
2. Obtain directed route evidence per origin/destination/mode; do not infer `VERIFIED` solely from coordinates.
3. Obtain priced transport and accommodation evidence for each supported destination. Track source, currency, scope, date and confidence.
4. Retest live requests for Huế, Đà Nẵng and another city, including 1–3-day requests, with real model responses; automated mocked tests cannot prove a live model returns three distinct feasible plans every time.

The correct outcome for insufficient data remains `UNVERIFIED` or `PARTIAL` with explicit reasons, never invented data.
