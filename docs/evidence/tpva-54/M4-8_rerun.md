# TPVA-54 rerun after M4 (M4-8)

Rerun on 2026-12-05 on branch `feature/m4-feasibility-ranking`, in-process
(FastAPI `TestClient` as the HTTP transport, base URL `http://testserver`), with
`FREEMODEL_API_KEY` unset. Raw requests and responses are in the `S*.json` files;
counts are in `summary.json`.

| Run | Scenarios | PASS | FAIL | BLOCKED |
|---|---|---|---|---|
| 2026-11-11 (before M4) | 19 | 15 | 3 | 1 |
| 2026-12-05 (after M4-1 … M4-7) | 18 | 15 | 2 | 1 |

S18 (OSRM timeout) was removed with OSRM, so its evidence file was deleted.

## What changed

- **Estimated legs are used (M4-1):** S03, S05 to S09 and S11 no longer report
  `UNSUPPORTED_LEG`/`TRAVEL_DATA` for legs the matrix has as estimates; they report
  `ESTIMATED_LEG` instead. `UNSUPPORTED_LEG` remains only where no row and no
  coordinates exist: S09 (a restaurant without coordinates, waits on M2-1) and
  S12 (a leg from a place to itself).
- **S11 travel over limit:** was `UNVERIFIED` (`LIMIT_DATA`), now `INFEASIBLE`
  (`TRAVEL_LIMIT`), because the estimated minutes exceed the limit.
- **S19 invalid transport type:** now `422` as expected (fixed on main).
- **S07/S08 over budget:** `UNVERIFIED` instead of `INFEASIBLE`. Not an M4 change:
  the main data update marks most Hue prices as unverified, so known costs fall to
  100,000 VND, below the budget. The fixture on main already expects this.

## Still failing

- **S12 duplicate stop (M3/M4):** no check names the repeated stop.
- **S16 no destination generate (M3/M4):** returns `422 NO_DATA`; the scenario
  expects `200`.
- **S02 generate:** BLOCKED without a FreeModel key.
