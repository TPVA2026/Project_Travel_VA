# Architecture

Owner: M6 (all review). Matches the code on `main` (TPVA-101). Endpoint details are in
[api_contract.md](api_contract.md), feasibility rules in [feasibility_rules.md](feasibility_rules.md).

## Principles

- The LLM only proposes **candidates** (`UNVERIFIED`). Only the deterministic checks in
  `backend/app/algorithms/` can return `FEASIBLE`, `INFEASIBLE` or `UNVERIFIED`.
- `/evaluate`, `/rank` and the pipelines share one evaluation path
  (`planning_service._prepare_evaluation_inputs` → `_evaluate_prepared_plans`). A status or score
  sent by the client or the AI is never trusted (TPVA-46).
- Unknown prices, hours or travel times stay `null` and make the result `UNVERIFIED`.
- Every revision runs validation, grounding and feasibility again. No earlier result is reused.

## Modules

```mermaid
flowchart LR
  subgraph FE[frontend · React + Vite]
    Form[TravelForm wizard<br/>HomePage]
    Results[ResultsPage<br/>compare candidates]
    Selected[SelectedPlanPage<br/>timeline, map, edits]
    Trips[MyTripsPage]
    Api[services/api.js<br/>pipelineSession.js<br/>planSelection.js]
  end

  subgraph BE[backend · FastAPI]
    Routes[api/: requests, destinations,<br/>places, itineraries, trips]
    Input[services/input_service<br/>schemas/]
    Data[services/data_service<br/>app/data/]
    Plan[services/planning_service]
    AI[services/ai/<br/>context, prompts, generator,<br/>repair, revision]
    Algo[algorithms/<br/>cost, schedule, travel,<br/>feasibility, ranking]
    Store[services/trip_store<br/>SQLite]
    Auth[auth.py<br/>Google ID token]
  end

  LLM[(FreeModel<br/>gpt-6-luna)]

  Form & Results & Selected & Trips --> Api
  Api -- "/api/*, /itineraries/*" --> Routes
  Routes --> Input
  Routes --> Plan
  Routes --> Auth
  Routes --> Store
  Plan --> Data
  Plan --> AI
  Plan --> Algo
  AI --> LLM
```

| Module | Code | Team |
| --- | --- | --- |
| Input validation & normalization | `services/input_service.py`, `schemas/` | M1 |
| Dataset (11 destinations, travel matrix) | `services/data_service.py`, `app/data/` | M2 |
| AI generation, repair, revision | `services/ai/` | M3 |
| Feasibility, cost, ranking | `algorithms/` | M4 |
| UI: form, comparison, itinerary, My Trips | `frontend/src/` | M5 |
| Orchestration, API, tests, docs | `api/`, `services/planning_service.py`, `tests/`, `docs/` | M6 |

## Main flow: generate and compare (`POST /itineraries/pipeline-stream`)

The UI uses the streaming pipeline. `POST /itineraries/pipeline` runs the same steps and returns
one JSON body.

```mermaid
sequenceDiagram
  actor U as User
  participant FE as Frontend
  participant API as itineraries.py
  participant PS as planning_service
  participant AI as services/ai
  participant M4 as algorithms

  U->>FE: fill in TravelForm
  FE->>API: POST /api/v1/requests/validate
  API-->>FE: 200 normalized request or 422 field errors
  FE->>API: POST /itineraries/pipeline-stream {request, count ≤ 3}
  loop until count distinct candidates or attempts run out
    API->>AI: generate candidate (scoped dataset context)
    AI-->>API: CandidatePlan (UNVERIFIED), repaired if needed
    API->>PS: evaluate_plan(request, plan)
    PS->>PS: schema + grounding against dataset
    PS->>M4: evaluate_feasibility
    M4-->>PS: FEASIBLE / INFEASIBLE / UNVERIFIED + reasons
    opt INFEASIBLE: repair after M4 (TPVA-141), at most MAX_REPAIRS = 2 times
      API-->>FE: event progress {phase: "repairing"}
      API->>AI: generate_repaired_candidate(original request, plan, M4 violations)
      AI-->>API: repaired CandidatePlan (UNVERIFIED, same planId)
      API->>PS: evaluate_plan(original request, repaired plan)
      PS-->>API: M4 verdict; stop when not INFEASIBLE or repairs run out
      API->>API: duplicate of another candidate? keep the original (hidden)
    end
    API-->>FE: event candidate (final plan + evaluation + repair)
  end
  API->>PS: rank_candidate_plans(request, plans)
  PS->>M4: re-evaluate on the same path, then rank FEASIBLE plans
  API-->>FE: event complete {ranking, presentation, constraintConflict?}
  FE->>FE: cache in sessionStorage (tpva-ai-plan)
```

Stream events: `progress`, `candidate`, `complete`, `error`. Near-duplicate candidates are rejected
by diversity checks and generated again. If the caller is signed in and the request has a
`tripId`, plans are saved after each candidate (see api_contract §9.3).

Repair after M4 (TPVA-141). When M4 rates a candidate `INFEASIBLE`, the server sends M4's
violations (`select_repair_feedback`) to the AI, evaluates the repaired plan again with the
original request, and repeats at most `MAX_REPAIRS` (2) times. The user only receives the final
plan. Both pipelines use the same functions in `services/ai/repair_service.py`:
`repair_until_feasible` (the bounded loop) and `settle_repair` (duplicate check against the other
candidates). The stream runs the repair in a pool worker, so other candidates keep arriving; the
main thread then evaluates the final plan with M4 once more before it emits it. Rules:

- The request is never changed: no budget, day, destination or travel-limit edits. If every plan
  is still over budget, `constraintConflict` (`NO_FEASIBLE_PLAN`, `askUser`) asks the user.
- Only M4 sets the status. An AI or evaluation error during a repair keeps the last evaluated plan
  and adds a `REPAIR_FAILED` warning; the stream still ends with `complete`.
- LLM calls: `/pipeline-stream` allows at most `count·4` generation attempts (raised from `count·3`
  in #157), plus one extra attempt per `INVALID_PLAN` recovery (at most `count`). `/pipeline` and
  `/generate` keep `count·3`. Repairs add at most `count·MAX_REPAIRS` calls.

## Revision flow

- **Change a request field** (`POST /itineraries/revise`): validate the revised request, then run
  grounding and feasibility again on the same plan.
- **Edit or swap a stop** (frontend `itineraryEdit.js` → `POST /itineraries/evaluate`): the edited
  plan is checked again from scratch, then `/itineraries/rank` reorders the candidates.
  `POST /itineraries/replace-place` does the same swap on the server (api_contract §TPVA-107).

## Results and Change UI

- **Recommended badge** (`CandidateComparison.jsx`): only one plan gets it, the first `FEASIBLE`
  plan in `/rank`'s `ranked` order. `UNVERIFIED` and `INFEASIBLE` plans never get it.
- **Change a stop** (`StopAlternativesDialog.jsx`, `itineraryEdit.js` `getValidAlternatives`):
  alternatives have the same category (sightseeing or dining) and destination, are not already in
  the plan, have no noisy OpenTripMap name and are open at the stop's time. They are sorted by data
  richness.
- **Curated label** ("Recommend" in the dialog): a place is Curated when it is within
  `CURATED_MAX_DISTANCE_KM` = 4 km (straight line) of the stop being replaced and costs at most
  `CURATED_MAX_EXTRA_PRICE_VND` = 100,000 VND more per person. Both need exact coordinates and a
  known price, otherwise the place is not Curated. Curated places are listed first.
- **M4 check for restaurants** (`stopReplacement.js` `assessDiningAlternatives`): each restaurant
  is swapped into a copy of the plan and sent to `POST /itineraries/evaluate`. Restaurants with
  `OUTSIDE_OPENING_HOURS`, or that push the trip over budget (or further over it), are hidden.
  The rest get notes: opening hours, price or travel time not available, far from the route.
  If the evaluator fails, the place stays with "Could not be checked". Too-far legs the traveler
  accepts are saved as a `feasibilityOverride` (`source: user_confirmation`).

## State and storage

| Where | What |
| --- | --- |
| Browser `sessionStorage` | Current request (`tpva-travel-request`), pipeline cache (`tpva-ai-plan`), generation id, wizard draft |
| Browser memory | Active pipeline stream (`pipelineSession.js`) |
| Browser `localStorage` | Selected plan, trips saved without sign-in |
| SQLite (`TRIPS_DATABASE_PATH`) | Signed-in users' trips: draft, plans, chosen itinerary |
| `backend/app/data/` | Read-only curated dataset |
