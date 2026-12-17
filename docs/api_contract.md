# API Contract — Travel Planning Virtual Assistant (MVP v0.2)

- Status: checked against the FastAPI routes on `main` (OpenAPI at `/docs`) on 2026-12-14 (TPVA-101).
  The live schema at `http://localhost:3001/docs` is the source of truth for field-level details.
- Backend: Python / FastAPI / Pydantic v2
- Base URL (development): `http://localhost:3001`
- Media type: `application/json`
- Canonical input schemas: `backend/app/schemas/travel_request.py` and `travelRequest.schema.json`.

## 1. General Conventions

### 1.1 Naming Convention

`GET /api/v1/destinations` returns dataset fields directly in snake_case; no field-name mapping is required.

`POST /api/v1/requests/validate` continues to use camelCase according to the current shared TravelRequest schema. Changing the entire API to snake_case requires a coordinated update to the shared schema.

| Context | Field naming | Examples |
| --- | --- | --- |
| GET destinations response | snake_case | `city_name`, `best_time_to_visit` |
| TravelRequest request and response | camelCase | `departureLocation`, `durationDays` |

### 1.2 Data Types and Units

| Data | Format |
| --- | --- |
| Monetary values | Integer, VND |
| Distance | Kilometers (km) |
| Travel duration | Minutes |
| Dates | ISO 8601, YYYY-MM-DD |
| Month | YYYY-MM |
| Timestamps | ISO 8601 with timezone |
| Unknown optional data | null |

Unknown prices, travel durations, distances, or operating hours must never be represented as 0 unless zero is a verified value.

### 1.3 HTTP Status Codes

| Status | Meaning |
| --- | --- |
| 200 OK | Successful request |
| 400 Bad Request | Invalid request semantics, if explicitly defined |
| 404 Not Found | Requested specific resource does not exist |
| 422 Unprocessable Content | Request validation failure |
| 500 Internal Server Error | Internal backend failure |
| 502 Bad Gateway | Upstream AI service failure |
| 504 Gateway Timeout | Upstream AI service timeout |

### 1.4 API Versioning

New MVP endpoints are grouped under `/api/v1.`

Existing itinerary generation currently uses `/itineraries/generate`.

This endpoint must remain unchanged until Frontend and Backend agree on a coordinated versioning migration.

Travel times and distances come only from the dataset's `travel_matrix.json`.
There is no external routing service: OSRM enrichment and `components.routing`
were removed in commit `a9ae229`. All matrix rows are currently `estimated`, so
legs are flagged as estimates and never count as verified evidence.

## 2. Endpoint Overview

| Method | Endpoint | Owner | Status |
| --- | --- | --- | --- |
| GET | `/health` | M6 | Existing |
| GET | `/api/v1/info` | M6 | Existing |
| GET | `/api/v1/destinations` | M6/M2 | TPVA-33 — contract update |
| POST | `/api/v1/requests/validate` | M6/M1 | TPVA-33 — contract update |
| POST | `/itineraries/generate` | M3/M6 | Existing — candidate only |
| POST | `/itineraries/evaluate` | M4/M6 | Implemented — TPVA-34.3 |
| POST | `/itineraries/rank` | M4/M6 | Implemented — server evaluation required |
| POST | `/itineraries/revise` | M3/M6 | Implemented — request revision + re-evaluation |
| POST | `/itineraries/pipeline` | M6 | Implemented — generate, evaluate and rank in one call (§10.1) |
| POST | `/itineraries/pipeline-stream` | M6 | Implemented — NDJSON stream used by the UI (§10.1) |
| POST | `/itineraries/replace-place` | M3/M6 | Implemented — swap one place, retime and re-evaluate (TPVA-107/108) |
| GET | `/api/v1/requests/budget-suggestion` | M1/M2 | Implemented (§10.2) |
| GET | `/api/v1/places` | M2/M5 | Implemented — place names and display data (§10.3) |
| GET, POST | `/api/trips` | M6 | Implemented — Google Sign-In required (§9) |
| GET, PUT, PATCH, DELETE | `/api/trips/{trip_id}` | M6 | Implemented (§9) |
| PUT | `/api/trips/{trip_id}/draft` | M6 | Implemented (§9) |
| — | `/itineraries/select` | M6 | **No route.** Selection is browser-local without sign-in (§7.4) |

This table lists every route registered in `backend/app/main.py`.

## 3. GET `/api/v1/destinations`

### 3.1 Description

Retrieve the list of supported travel destinations from the curated dataset.

Data source: `backend/app/data/destinations.json`

The API must return values based on the actual dataset without hard-coded destination names, invented identifiers, or fabricated information.

### 3.2 Request

- **Method:** GET
- **Path:** `/api/v1/destinations`
- **Request Body:** None
- **Query Parameters:** None for MVP v0.2
- **Authentication:** Not required for MVP

### 3.3 Success Response — HTTP 200

Illustrative structure; descriptive strings are placeholders, not authoritative dataset values.

```json
{
  "total": 1,
  "destinations": [
    {
      "city_name": "Nha Trang",
      "description": "Coastal destination",
      "best_time_to_visit": null
    }
  ]
}
```

Rules:

- total equals the number of elements returned in destinations.
- destinations is always an array.
- Destination fields use snake_case and are returned directly from the service.
- city_name and description are required for each valid destination record.
- best_time_to_visit is always present.
- If travel-season information is unavailable, best_time_to_visit must be null.
- No synthetic destination IDs may be generated.

### 3.4 Field Definitions

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| total | integer | Yes | Number of returned destinations |
| destinations | array | Yes | List of supported destinations |
| city_name | string | Yes | Destination name |
| description | string | Yes | Destination description |
| best_time_to_visit | string or null | Yes | Recommended travel period or unknown |

city_name, description, and best_time_to_visit are fields of each object inside destinations.

### 3.5 Empty Dataset Response — HTTP 200

If the dataset loads successfully but contains no destinations:

```json
{
  "total": 0,
  "destinations": []
}
```

An empty collection is a valid successful response and must not automatically produce HTTP 404.

### 3.6 Server Error — HTTP 500

If the dataset cannot be loaded or parsed because of an internal failure, the proposed public response is:

```json
{
  "detail": {
    "code": "DATASET_ERROR",
    "message": "Unable to load destination data."
  }
}
```

Internal paths, stack traces, and sensitive details must not be exposed.

### 3.7 Dataset Fields (No Mapping)

| Dataset Field | Response Field |
| --- | --- |
| city_name | city_name |
| description | description |
| best_time_to_visit | best_time_to_visit |

No field-name mapping is required. The service must supply `best_time_to_visit` as JSON null when travel-season information is unavailable.

Records missing required name or description information must not be silently converted into fabricated records. Dataset validation and handling of incomplete records must be agreed upon before deployment.

## 4. POST `/api/v1/requests/validate`

### 4.1 Description

Validate and normalize travel requirements submitted by the user.

The endpoint verifies that mandatory inputs are present and satisfy the shared TravelRequest schema.

It does not generate itineraries.

### 4.2 Request

- **Method:** POST
- **Path:** `/api/v1/requests/validate`
- **Content-Type:** application/json

### 4.3 Required Fields

| Field | Type | Constraint |
| --- | --- | --- |
| travelPeriod | object | Dates or month |
| durationDays | integer | At least 1 |
| departureLocation | string | Non-empty |
| travelers.count | integer | At least 1 |
| budget.amount | integer | At least 0 |
| budget.currency | string | VND |
| budget.scope | enum | group or perPerson |

### 4.4 Optional Fields

| Field | Description |
| --- | --- |
| limits | Maximum distance or travel time |
| preferences.destination | Preferred destination |
| preferences.transportation | Transportation preferences |
| preferences.interests | Interest categories and priorities |
| preferences.dining | Dining preferences |
| travelers.characteristics | Traveler group characteristics |
| additionalRequirements | Optional free-text extra requirements, at most 500 characters after trimming. Empty or whitespace-only values are omitted. This is a search preference, not a mandatory constraint. Form-selected fields take precedence when the text conflicts with them. M3 should treat it as user preferences in the prompt and must not use it to override structured fields. |

The exact nested field constraints are defined by the canonical shared schemas.

### 4.5 Request Example

```json
{
  "travelPeriod": {
    "month": "2026-12"
  },
  "durationDays": 2,
  "departureLocation": "Ho Chi Minh City",
  "travelers": {
    "count": 2
  },
  "budget": {
    "amount": 3000000,
    "currency": "VND",
    "scope": "group"
  },
  "preferences": {
    "destination": "Nha Trang",
    "transportation": ["car"],
    "interests": [
      {
        "type": "nature",
        "priority": 1
      }
    ]
  },
  "additionalRequirements": "We prefer taxis and short walks, and would rather avoid spicy food."
}
```

### 4.6 Success Response — HTTP 200

```json
{
  "valid": true,
  "data": {
    "travelPeriod": {
      "month": "2026-12"
    },
    "durationDays": 2,
    "departureLocation": "Ho Chi Minh City",
    "travelers": {
      "count": 2,
      "characteristics": []
    },
    "budget": {
      "amount": 3000000,
      "currency": "VND",
      "scope": "group"
    },
    "limits": null,
    "preferences": {
      "destination": "Nha Trang",
      "transportation": ["car"],
      "interests": [
        {
          "type": "nature",
          "priority": 1
        }
      ],
      "dining": null
    },
    "additionalRequirements": "We prefer taxis and short walks, and would rather avoid spicy food."
  }
}
```

Validation behavior:

- Do not invent missing mandatory values.
- Preserve user-defined constraints.
- Normalize supported input values where the shared input service explicitly allows it.
- Return data using public camelCase field names.
- Validation success does not imply that a feasible itinerary exists.

### 4.7 Validation Error — HTTP 422

Proposed normalized error structure:

```json
{
  "detail": {
    "code": "VALIDATION_ERROR",
    "missing": ["budget"],
    "conflicts": [],
    "messages": [
      "Enter the budget amount and whether it is per person or for the group."
    ],
    "errors": [
      {
        "field": "budget",
        "type": "missing",
        "message": "Field required"
      }
    ]
  }
}
```

### 4.8 Validation Error Rules

| Field | Description |
| --- | --- |
| code | Machine-readable error code |
| missing | Missing required fields |
| conflicts | Conflicting constraints |
| messages | Human-readable feedback |
| errors | Detailed field validation errors |

For malformed request bodies, including invalid JSON, FastAPI may return its default validation error format unless the backend implements a consistent exception handler.

The normalized response above is a proposed target for TPVA-33 and must be verified against the implementation.

### 4.9 Business Constraints

The current shared schema requires durationDays >= 1.

The MVP problem formulation targets itineraries of 1–3 days. Before enforcing an upper limit, M1 and M6 must agree on the rule and update both the Pydantic model and JSON Schema.

A structurally valid travel request is not automatically a feasible trip.

Budget, travel time, distance, availability, and scheduling feasibility are checked separately in the deterministic validation pipeline.

### 4.10 Input rules verified on `main` (TPVA-53)

These are today's rules, covered by `backend/tests/test_travel_input_contract.py`
and `backend/tests/fixtures/travelInputCases.json`. They change nothing in the schema.

| Field | Current rule | Result when wrong |
| --- | --- | --- |
| `budget.scope` | `group` or `perPerson` only. Surrounding spaces are trimmed. `/validate` never multiplies the amount; M4 multiplies a `perPerson` budget by `travelers.count`. | 422. `missing: ["budget.scope"]` when absent. |
| `budget.amount` / `currency` | Integer ≥ 0, `VND` (upper-cased). | 422 |
| `travelers.count` | Integer ≥ 1. | 422 (`missing: ["travelers"]` when absent) |
| `travelPeriod` | `{startDate, endDate?}` or `{month}`, not both. | 422 with conflict "Choose travel dates or a month, not both." |
| `durationDays` | Integer ≥ 1. With `endDate` it must equal the inclusive day span. | 422 with a conflict message |
| `preferences.transportation` | List of non-empty strings ≤ 80 chars. Blank strings are dropped. A non-string item is rejected (TPVA-53; it used to be dropped silently). Values are free text with no enum. | 422 for a non-list or non-string item |
| `preferences.destination` | Optional. Sent as typed. Blank means "not chosen" and the key is removed. Nothing fills it in, including `additionalRequirements` text. | `/validate` returns 422 for an unsupported destination (M6). |
| Unknown keys (e.g. `transportCost`) | `extra="forbid"` everywhere. | 422. The proposed fields below are **not accepted** until the schema changes. |

Generation with no destination currently stops before the LLM with 422 `NO_DATA`. No city is picked automatically.

### 4.11 PROPOSED — trip cost input for transport and lodging (needs ZT/Sand sign-off)

> **Status: PROPOSED, not implemented.** The Pydantic model, `travelRequest.schema.json`
> and the M4 adapter stay unchanged until ZT and Sand approve this section. Tests for it
> are skipped in `test_travel_input_contract.py` with this reason.

Why: M4 keeps the budget `UNVERIFIED` whenever transport or accommodation costs are
missing (`Required costs are missing or invalid: transport, accommodation, dining`).
Today the request cannot carry them, so the backend would have to guess.

Proposed optional top-level field. The name does not clash with `budget` or `preferences.transportation`:

```json
"tripCosts": {
  "transport": {
    "status": "known",
    "amountVnd": 1200000,
    "scope": "group",
    "period": "entireTrip",
    "mode": "car",
    "source": "user"
  },
  "accommodation": {
    "status": "unknown",
    "amountVnd": null,
    "scope": null,
    "period": null,
    "source": null
  }
}
```

| Field | Values | Rule |
| --- | --- | --- |
| `status` | `known`, `estimated`, `unknown` | `unknown` ⇒ `amountVnd: null`. Never 0. |
| `amountVnd` | integer ≥ 0 or null | Required when `known` or `estimated`. `0` only when the user states it is free. |
| `scope` | `perPerson`, `group` | Same words as `budget.scope`. Required with an amount. |
| `period` | `entireTrip`, `perNight` (accommodation), `perDay` | Required with an amount. |
| `mode` | transport only; one of `preferences.transportation` | Optional |
| `source` | `user`, `dataset`, or `provider:<name>`, ≤ 200 chars | `user` for form input. |

Conversion to the M4 group/whole-trip VND total (M4 owns this; listed so the contract is unambiguous):
`perPerson` × `travelers.count`, `perNight` × (`durationDays` − 1), `perDay` × `durationDays`.
Missing `tripCosts`, or `status: unknown`, keeps today's behavior: the cost is unknown and the budget stays `UNVERIFIED`.

### 4.12 Destination confirmation — open decision

TPVA-53 asks that the user confirms the destination before `/itineraries/generate`.
On `main` (after PR #50) this step does not exist:

- The form sends the destination as typed, or omits it. There is no suggestion screen or confirmation step (product decision).
- PR #50 added `suggest_destinations()` (M3) and TPVA-39 added `filter_feasible_destinations()` (M4). Neither is called by any endpoint.
- A skipped destination ends in 422 `NO_DATA` from `/itineraries/generate`.

A confirmation step needs either a new UI step and a suggestion endpoint (contract change, M6/M3), or showing the AI-suggested `destinationId` on the result for the user to accept. M1 has not built either; the user and ZT/Sand must choose.

## 5. POST `/itineraries/generate`

### 5.1 Description

Generate one candidate itinerary with the FreeModel AI service (model `gpt-6-luna`).

Status: Existing route; integration behavior may still evolve.

### 5.2 Request

- **Method:** POST
- **Path:** `/itineraries/generate`

The intended input is a validated TravelRequest object.

### 5.3 Success Response — HTTP 200

```json
{
  "status": "UNVERIFIED",
  "plan": {}
}
```

The empty plan object above is a response-envelope illustration only, not a valid CandidatePlan.

For a real successful generation, plan must follow `backend/app/schemas/candidate_plan.py` and its associated JSON Schema.

### 5.4 Candidate Plan Rules

The candidate schema defines:

- planId
- title
- destinationId
- days
- missingData
- assumptions

Each day includes activities and travel legs.

Activity fields include:

- activityId
- placeId
- type
- startTime
- endTime
- estimatedCostVnd
- costStatus
- reason

Unknown cost values must be null with the appropriate costStatus.

Candidate generation must respect the supported dataset and must not invent valid-looking place identifiers.

### 5.5 Verification Requirement

LLM output is never automatically feasible.

The AI service produces a candidate, and the deterministic validation module must evaluate the candidate before it can be marked feasible.

Pipeline:

Travel Request → Dataset Context → FreeModel (`gpt-6-luna`) → Candidate Plan → Feasibility Validation → Ranking → Frontend

### 5.6 Upstream Errors

The generation endpoint may return:

- 422 — invalid candidate or request-related failure, as handled by the implementation
- 429 — `RATE_LIMIT`, the provider is limiting requests
- 500 — `CONFIG` (for example `FREEMODEL_API_KEY` is not set) or another server failure
- 502 — upstream generation failure
- 504 — upstream timeout

Error payloads must not expose API keys or internal secrets.

## 6. Candidate Itinerary Mock Data

### 6.1 Purpose

Mock itinerary responses allow the Frontend team to develop:

- Results pages
- Daily activity timelines
- Loading and empty states
- Cost displays
- Plan comparison components

without waiting for the complete AI and ranking pipeline.

### 6.2 Mock Requirements

Mock data must:

- Match the agreed candidate-plan schema.
- Use existing curated place identifiers where applicable.
- Preserve unknown costs, distances, and durations as null.
- Never claim an unverified candidate is feasible.
- Be explicitly marked as test data.
- Include representative successful and empty/error states.

The fixtures `backend/tests/fixtures/sample_response.json` and `generation_response.json` may be used for Frontend testing.

An empty-state fixture alone is insufficient to test a populated activity timeline. A populated fixture should be added after stable dataset identifiers are available.

### 6.3 Feasibility Status

Candidate generation returns UNVERIFIED.

Any final feasibility states must be defined and supplied by the deterministic validation module, not independently invented by the AI generation layer.

## 7. Itinerary Evaluation, Ranking and Revision

Evaluation, ranking and request revision are implemented below. Selection is
stored in browser `localStorage` for the no-account MVP and has no server route.

### 7.1 POST `/itineraries/evaluate`

Request body has exactly two required object fields:

- `request`: a TravelRequest, normalized by the existing input service.
- `plan`: a CandidatePlan, validated by its shared Pydantic schema.

No client dataset or supplemental costs are accepted. The server loads its dataset
once, builds the request context and runs the same grounding checks as generation
before calling M4 `evaluate_feasibility`. The full loaded dataset is passed to M4
so opening hours, price scopes and departure routes are retained.

HTTP 200 returns the M4 result directly, without a wrapper:

- `status`: `FEASIBLE`, `INFEASIBLE` or `UNVERIFIED`.
- `planId`: evaluated plan identifier.
- `checks`: array of `{status, code, path, message}`; see 7.6 for the M4 fields
  `userMessage`, `fixSuggestion` and `estimated`.
- `reasons`: checks whose status is not `FEASIBLE`.
- `components`: `{cost, schedule, travel}`, preserving the validator output.
  `components.cost.costRange` and `components.travel.dailyTotals[].estimated`
  are described in 7.6.
- `estimated` (M4-1): `true` when any check used estimated travel data.
- `notes` (M4-1): `[{code: "ESTIMATED_TRAVEL", message}]` when `estimated` is true.

Travel legs use, in order: verified rows, `travel_matrix.json` rows marked
`estimated`, then a coordinate estimate (M4-2). Only a leg with none of these
stays unknown (`UNSUPPORTED_LEG`). Costs are never synthesized.
Without trusted transport/accommodation costs, the cost result stays `UNVERIFIED`
unless known costs already prove a budget violation.

HTTP 422 service errors have `{error, message, details}` with codes
`VALIDATION_ERROR`, `INVALID_PLAN` or `NO_DATA`. Missing/invalid envelope fields or
malformed JSON use FastAPI's default `{detail: [...]}` response.

Dataset loading failures return HTTP 500 with
`{"error": "DATASET_ERROR", "message": "Unable to load planning data.", "details": null}`.
Malformed dataset containers return HTTP 500 with `DATASET_ERROR` and the safe
message `Invalid planning data structure.` Unexpected context-building or
evaluator failures return HTTP 500 with `{"error": "INTERNAL"}`.
Internal exception text is never included.

### 7.2 POST `/itineraries/rank`

Request body:

```json
{
  "request": {},
  "plans": []
}
```

`request` must satisfy TravelRequest and `plans` must contain 1–20 distinct
CandidatePlan objects. The server loads the dataset, validates and grounds every
plan, calls `rank_candidates()` and recomputes feasibility. Client-provided
status, score or other extra CandidatePlan fields fail schema validation.

HTTP 200 returns `ranked`, `unscored`, and `excluded` separately. `ranked` is
limited to the top three results; `totalRanked` reports the count before that
limit. Feasible plans missing a score component stay in `unscored`; infeasible
or unverified plans stay in `excluded`. No missing component is invented.

M4 additions (see 7.6): each `ranked`/`unscored` item has `travelMinutes` and
`travelEstimated`, and the response has `diversity`.

**Optional sign-in (TPVA-140).** `Authorization: Bearer <Google ID token>` is
optional. When it is present and valid, the server reads that account's saved
trips (status `selected`, same destination) and passes them to ranking as
`selected_history`. This only changes `components.P_history`, `components.alpha`
(0 / 0.1 / 0.2 for 0 / 1–2 / ≥3 usable trips), `components.P_personalized`, the
score and so the order. Feasibility, `excluded` and `C` do not change. Without a
token, or when the account has no usable trip, `alpha` is 0 and the result is the
same as before TPVA-140. An invalid token is 401, as on other routes.
`/itineraries/pipeline` and `/itineraries/pipeline-stream` use the same history,
so a user gets the same scores from both pipelines and from `/rank`. History, tags
and alpha are never read from the body: extra fields such as `selectedHistory` or
`alpha` fail with 422. Rules: `docs/ranking_rules.md` ("Lịch sử và alpha").
Tests: `backend/tests/test_ranking_history.py`.

**Shared evaluation (TPVA-46).** `/evaluate` and `/rank` run the same two steps in
`planning_service.py`: `_prepare_evaluation_inputs` (TravelRequest validation,
CandidatePlan schema, grounding against one dataset snapshot) and
`_evaluate_prepared_plans` (server-side trusted transport/accommodation quotes,
then M4 `evaluate_feasibility`). For the same request and candidate, the status
and `reasons` from `/evaluate` equal the `excluded` entry in `/rank`, and a plan
`/evaluate` calls FEASIBLE appears in `ranked` or `unscored`. Travel times come
only from `travel_matrix.json`; no routing service is called. Missing data gives
`UNVERIFIED`; a dataset or evaluator failure gives HTTP 500, never FEASIBLE.
Client-sent `status`, `score`, `evaluation` or cost fields are rejected with 422
before M4 runs (stricter than ignoring them). Regression tests:
`backend/tests/test_evaluate_rank_consistency.py`.

### 7.3 POST `/itineraries/revise`

Request body has `request`, `plan`, and `revision`. `revision` follows
`RevisionRequest`, changes exactly one TravelRequest field, and its `planId`
must match the CandidatePlan. The server validates the revised TravelRequest and
runs the complete grounding and feasibility pipeline again.

HTTP 200 returns `{request, plan, evaluation}`. The unchanged CandidatePlan is
not regenerated and its previous feasibility state is never retained.

### 7.4 POST `/itineraries/select`

No backend endpoint is implemented. The no-account MVP saves the selected plan
in the current browser's `localStorage`. It is not synchronized across devices
and clearing browser storage removes it.

### 7.5 Internal M4 destination prefilter (TPVA-39)

`filter_feasible_destinations()` supplies `feasibleDestinationIds` to M3 and
verified travel/cost information per eligible city. It keeps unverified cities
separate and does not change user constraints. This is a Python service contract,
not a new HTTP endpoint or a replacement for the M6 destination-suggestion API
decision. See [destination_feasibility.md](destination_feasibility.md) for the
server evidence schema, limits, missing-data handling and integration example.

### 7.6 M4 feasibility and ranking fields (M4-1 … M4-7)

All fields are additive. Existing fields keep their meaning; `code` and
`message` stay for developers and logs.

**Checks** (`checks[]`, `reasons[]` in evaluate, and `evaluation` in pipeline
candidates):

| Field | Type | Meaning |
|---|---|---|
| `userMessage` | string | Plain-English explanation with concrete numbers and place names. Present on every non-`FEASIBLE` check. Show this to users instead of `message`. |
| `fixSuggestion` | string, optional | What to change, with numbers, e.g. `"Start Dong Ba Market 15 minutes later."` M3 uses it to repair a plan. |
| `fixOptions` | array, optional | `BUDGET` check when `INFEASIBLE` only (TPVA-88): the structured choices behind `fixSuggestion`, see below. |
| `estimated` | boolean, optional | `true` when the check relied on an estimated travel leg. A limit exceeded on estimated minutes is still `INFEASIBLE`. |

Example:

```json
{
  "status": "INFEASIBLE",
  "code": "TRANSFER_GAP",
  "path": "days.0",
  "message": "Thời gian giữa act-001 và act-002.",
  "userMessage": "20 minutes are needed to travel from Hue Imperial City to Dong Ba Market, but there are only 5 minutes between them.",
  "fixSuggestion": "Start Dong Ba Market 15 minutes later.",
  "estimated": true
}
```

**Budget fix options** (`fixOptions` on an `INFEASIBLE` `BUDGET` check, TPVA-88).
Options that cover the overrun come first; `RAISE_BUDGET` is always last. Only
costs the check counted as known are used.

```json
"fixSuggestion": "Switch from Hotel One to Hotel Two (300,000 VND per room night), or drop Museum, Boat (saves 1.4 million VND).",
"fixOptions": [
  {"action": "CHEAPER_HOTEL", "hotelId": "H1", "hotelName": "Hotel One",
   "currentPerNightVnd": 1000000, "maxPerNightVnd": 600000, "savingVnd": 1200000,
   "coversOverBudget": true,
   "alternatives": [{"hotelId": "H2", "name": "Hotel Two", "pricePerRoomNightVnd": 300000, "stayCostVnd": 1800000}]},
  {"action": "DROP_ACTIVITIES", "savingVnd": 1400000, "coversOverBudget": true,
   "activities": [{"activityId": "a1", "placeId": "P1", "name": "Museum", "savingVnd": 800000}]},
  {"action": "DROP_NIGHT", "hotelId": "H1", "hotelName": "Hotel One", "nights": 3,
   "savingVnd": 1000000, "coversOverBudget": false},
  {"action": "RAISE_BUDGET", "budgetIncreaseVnd": 1200000, "savingVnd": null, "coversOverBudget": true}
]
```

- `DROP_NIGHT` needs 2+ nights; `CHEAPER_HOTEL` lists up to 2 hotels at the same
  destination whose stay (same rooms and nights) fits, dearest first.
- `*PerNightVnd` and `stayCostVnd` are for the whole group.

**Estimated travel** (`components.travel.dailyTotals[]`): each day has
`estimated: true` when any of its legs is an estimate. A new `ESTIMATED_LEG`
check (status `FEASIBLE`) is added for each estimated leg.

**Minimum estimate** (`components.cost`, TPVA-95): the trip total is a lower bound.

- `minimumEstimate: true`.
- `minimumEstimateReasons: [{code, message}]`, where `code` is one of `CHEAPEST_FARE`,
  `ROOM_PRICE_FROM` or `LOCAL_TRANSPORT_NOT_INCLUDED`.
- `uncountedCosts: [{category: "localTransport", name, amountVnd: null, reason}]`.

Uncounted costs are not in `missing_costs` and do not change `status`.

**Cost range** (`components.cost.costRange`, M4-7):

```json
{
  "min": 3180952, "max": null, "currency": "VND", "complete": false,
  "free": ["d1b"], "unknown": ["transport"],
  "items": [
    {"name": "d1b", "category": "activities", "min": 0, "max": 0, "priceStatus": "FREE"},
    {"name": "transport", "category": "transport", "min": null, "max": null, "priceStatus": "UNKNOWN"}
  ]
}
```

- `priceStatus`: `KNOWN`, `FREE` (price 0), `RANGE`, `ESTIMATED` or `UNKNOWN`.
  `FREE` (0) and `UNKNOWN` (null) are never merged.
- `max` is `null` when any item has no upper bound; show "From `min` VND".
- `status`, `total_cost` and `known_total` are unchanged. The UI shows the range
  as the main figure and the total as a secondary line.

**Presentation** (pipeline candidates, `/itineraries/pipeline` and its stream,
M4-5):

```json
{"display": "HIDDEN", "hiddenReason": "INFEASIBLE", "repairable": true,
 "fixes": [{"code": "TRANSFER_GAP", "path": "days.0",
            "userMessage": "...", "fixSuggestion": "..."}]}
```

A fix copies `fixOptions` from its check when present (budget).

`FEASIBLE` and `UNVERIFIED` candidates get `{"display": "MAIN"}`. An `INFEASIBLE`
candidate is never listed next to passing plans: M3 repairs it with the
`fixSuggestion` values or it is `HIDDEN`. The top-level `plan`/`status`/
`evaluation` of the pipeline is the first candidate that is not hidden.

**Ranking** (`/itineraries/rank`, `ranking` in the pipeline):

- `travelMinutes` (number or null) and `travelEstimated` (boolean) on each
  `ranked` and `unscored` item (M4-6). They are information only: since TPVA-93
  the score is `S = 0.6 * P_personalized + 0.4 * C` and `components` has no `T`.
  Missing travel minutes no longer put a plan in `unscored`.
- `excluded[].reasons[]` with code `TRIP_TIME_LIMIT` has `estimated: true` when
  based on estimated minutes.
- `diversity` (M4-4), Jaccard similarity of each pair's placeIds:

```json
{
  "threshold": 0.6, "tooSimilar": true,
  "pairs": [{"planIds": ["p1", "p2"], "jaccard": 0.6, "status": "TOO_SIMILAR",
             "sharedPlaceIds": ["ATTR_H_01", "ATTR_H_03", "ATTR_H_05"]}],
  "plans": {"p1": {"placeIds": ["..."], "uniquePlaceIds": ["ATTR_H_02"], "tooSimilarTo": ["p2"]}}
}
```

**Distinct candidates** (pipeline, TPVA-88): a generated plan whose Jaccard
similarity with an earlier candidate is at or above `0.6` is generated again.
If the attempts run out, it is kept to reach the requested count and
`warnings[]` gets `{"code": "TOO_SIMILAR_CANDIDATES", "planId", "message"}`
(`pipelineStatus` is then `PARTIAL`).

Owners: M5 (UI) shows `userMessage`, `fixSuggestion`, the estimated-travel note,
the cost range and the hidden-plans note. M6 keeps these fields in API responses
and tests. Rules: [feasibility_rules.md](feasibility_rules.md),
[ranking_rules.md](ranking_rules.md).

### 7.7 No feasible plan: `constraintConflict` (M4-10)

`POST /itineraries/pipeline` and the streaming `complete` event add two fields
when **every** candidate is `INFEASIBLE` (so nothing is shown in the main list):

- `primaryHidden: true`. The legacy `status`/`plan`/`evaluation` fields still
  point to the first candidate for old clients, but the UI must not show it as
  the recommended plan.
- `constraintConflict`:

```json
{
  "status": "NO_FEASIBLE_PLAN",
  "askUser": true,
  "userMessage": "No plan fits all your requirements: the cheapest plan costs 3.4 million VND, above your budget of 3 million VND. Choose which requirement you would like to relax.",
  "conflicts": [
    {"constraint": "BUDGET", "requested": 3000000, "closestPlanValue": 3400000,
     "closestPlanId": "p2", "gap": 400000, "atLeast": false, "plansAffected": 3},
    {"constraint": "TRAVEL_LIMIT", "field": "maxTravelTimeMinutes", "requested": 20,
     "closestPlanValue": 33, "closestPlanId": "p1", "gap": 13, "estimated": true,
     "plansAffected": 1}
  ],
  "adjustOptions": [
    {"planId": "p2", "resolvesPlan": true, "changes": [
      {"constraint": "BUDGET", "field": "budget.amount", "from": 3000000,
       "to": 3400000, "atLeast": false}]}
  ],
  "planIssues": [
    {"planId": "p3", "codes": ["OUTSIDE_OPENING_HOURS"], "fixes": [{"code": "...",
     "path": "...", "userMessage": "...", "fixSuggestion": "..."}]}
  ]
}
```

- `conflicts`: one row per user constraint that some plan breaks, with the
  closest value any plan reached. `atLeast: true` means that plan still has
  unknown costs, so the real gap may be larger.
- `adjustOptions`: per plan, the exact changes to request fields. `resolvesPlan`
  is `false` when the plan also has other confirmed violations (listed in
  `planIssues`). Those are repaired by M3, not by asking the user. Options are
  sorted: plans fully fixed by the change first, then fewer changes.
- `askUser: false` means there is nothing for the user to relax (only
  `planIssues`).
- The backend never relaxes a constraint on its own. M5 shows the options; the
  user's choice is sent back as a normal revised request.
- `reasons[]` items with code `TRAVEL_LIMIT` now also carry `limitField`,
  `measured` and `limit`.

## 8. Frontend–Backend Integration Rules

### 8.1 Response Consistency

Frontend and Backend must agree on:

- HTTP methods and endpoint paths.
- Request and response field names.
- Required and optional fields.
- Nullable fields.
- Validation error responses.
- HTTP status codes.

### 8.2 Unknown Data Handling

Unknown data must not be converted into invented values.

For GET `/api/v1/destinations`, the field best_time_to_visit must always appear and must contain either a string or null.

Frontend must handle nullable values explicitly.

### 8.3 Dataset Identifiers

Destination records expose their curated `id`. At runtime the data adapter maps
places to that ID only through an exact, unambiguous city/name match. It also
flattens the nested route matrix without changing the source JSON. Ambiguous
prices and unverified route measurements remain null.

### 8.4 Backend Documentation

FastAPI must expose:

- `/docs`
- `/openapi.json`

Generated OpenAPI documentation should match the implemented endpoint behavior and this agreed contract.

## 9. Google Sign-In and My Trips (TPVA-66, TPVA-89)

All `/api/trips` routes require a Google ID token in
`Authorization: Bearer <id-token>`. The API verifies the token against
`GOOGLE_CLIENT_ID` and derives the owner from the verified `sub` claim; no owner
identifier is accepted in request bodies. A missing or invalid token returns
401. Access to another owner's ID is returned as 404 on every route below,
including writes; the other owner's data is never changed.

### 9.1 Trip object

| Field | Type | Notes |
|---|---|---|
| `id` | string | `^[A-Za-z0-9_-]{1,100}$`. The form's `tripId` (e.g. `trip-1a2b3c4d`) or a server UUID. |
| `name` | string | User-editable, 1–120 chars. Default `"<destination> · MM/YYYY"`, e.g. `"Huế · 12/2026"`; `tripName` from the form wins. |
| `title` | string | Same value as `name`, kept for clients written before TPVA-89. |
| `destination` | string \| null | |
| `status` | `draft` \| `planned` \| `selected` | Rows saved before TPVA-89 read as `selected`. |
| `hasDraft`, `hasPlans`, `hasItinerary` | boolean | Which payloads are stored. |
| `resume` | `{view, step}` | Where to reopen: `{view: "form", step: <int>}` for a draft, `{view: "results", step: null}` for planned, `{view: "selected", step: null}` for selected. |
| `createdAt`, `updatedAt` | ISO 8601 string | |
| `draft` | `{form, step}` \| null | Detail only. `form` is the wizard's own value object; `step` is 0–10 (the wizard uses 0–4). |
| `plans` | object \| null | Detail only. `{request, candidates, result, complete}`; see 9.3. |
| `itinerary` | object \| null | Detail only. The chosen plan snapshot. |

Summaries (list) omit `draft`, `plans` and `itinerary`.

Status rules: a new draft is `draft`; saving generated plans moves `draft` to
`planned`; saving a chosen itinerary makes it `selected`. Saving a draft again
(the user pressed Back to edit the form) never changes the status and never
drops stored plans or itinerary.

### 9.2 Routes

- `GET /api/trips` returns `{ "trips": TripSummary[] }`, newest `updatedAt` first.
  Without a query it lists only `selected` trips (unchanged behaviour). Use
  `?status=all` for My Trips with drafts, or a comma list such as
  `?status=draft,planned`. Unknown values return 422.
- `GET /api/trips/{trip_id}` returns `{ "trip": Trip }` with `draft`, `plans`, `itinerary`.
- `PUT /api/trips/{trip_id}/draft` with `{ "form": {...}, "step": 2, "name"?: "..." }`
  creates the trip under that id (HTTP 201) or updates its draft (HTTP 200).
  Returns `{ "trip": Trip }`. Replaces the single sessionStorage draft: one
  draft per trip id.
- `PATCH /api/trips/{trip_id}` with `{ "name"?: "...", "status"?: "draft"|"planned"|"selected" }`
  (at least one) renames and/or moves the trip. `planned` without stored plans
  returns 409 `{error: "NO_PLANS"}`; `selected` without an itinerary returns 409
  `{error: "NO_ITINERARY"}`.
- `POST /api/trips` with `{ "itinerary": {...}, "name"?: "..." }` saves a chosen
  plan and returns HTTP 201 `{ "trip": Trip }` with `status: "selected"`. If
  `itinerary.request.tripId` names a trip this account already has, that trip is
  completed in place (same `id`, plans and draft kept) instead of duplicated.
- `PUT /api/trips/{trip_id}` with the same body replaces the chosen itinerary;
  the trip becomes `selected`. A user-set name is kept.
- `DELETE /api/trips/{trip_id}` returns 204.

### 9.3 Plans saved by the pipeline

When the caller is signed in and `request.tripId` is set, `/itineraries/pipeline-stream`
and `/itineraries/pipeline` store server-evaluated plans under that trip id
(creating a `planned` trip if needed; `tripName` names it). If the id belongs to
another account they answer 404 `{error: "TRIP_NOT_FOUND"}` before generating.
Without sign-in nothing is stored and responses are unchanged.
The stored candidates are the final plans after repair (§10.1), never an original that a
repair replaced.

- Stream: each `candidate` event gains `tripId` and `tripSaved` (boolean); the
  plans are saved after every candidate, so Back or a reload mid-stream keeps
  what has arrived. `plans.complete` is `false` until the end.
- `complete` (stream) and the `/pipeline` response gain `savedTripId`, or
  `tripSaveError: "TRIP_SAVE_FAILED"` if storage failed. A storage failure does
  not fail generation and does not change `pipelineStatus`.
- Stored shape: `plans = {request, candidates, result, complete}`; the full
  pipeline result is `{...plans.result, request: plans.request, candidates: plans.candidates}`.
  Stored statuses are a snapshot: re-check with `/itineraries/rank` before
  trusting them after data changes.

SQLite storage is configured by `TRIPS_DATABASE_PATH`. Opening an existing
database adds the TPVA-89 columns (`name`, `status`, `draft_json`, `plans_json`)
only when missing; existing rows are kept.

## 10. Other endpoints

### 10.1 POST `/itineraries/pipeline` and `/itineraries/pipeline-stream`

Body: `{ "request": TravelRequest, "count": 1..3 }` (`count` defaults to 3, extra keys → 422).
The server generates up to `count` distinct candidates, evaluates each one on the shared
evaluation path (§7.1), then ranks them (§7.2). `presentation` and `constraintConflict` are
described in §7.6 and §7.7. Trip saving for signed-in users is described in §9.3.

- `/itineraries/pipeline` returns a single JSON body with `pipelineStatus`, `request`,
  `candidates`, `ranking` and `warnings`.
- `/itineraries/pipeline-stream` returns `application/x-ndjson`, one JSON object per line:
  `progress` (`candidateIndex`, `requestedCount`), `candidate` (one evaluated candidate),
  `complete` (`result` = the `/pipeline` body) and `error` (`code`, `message`). Candidates that
  arrive before an `error` are still valid. The UI keeps them as a `PARTIAL` result.

Errors before streaming starts follow §5.6. A request with fewer distinct candidates than
`count` adds a warning instead of failing.

**Repair after M4 (TPVA-141).** A candidate that M4 rates `INFEASIBLE` is sent back to the AI
with its violations and evaluated again, at most `MAX_REPAIRS` (2) times, always with the
original request. Only the final plan is returned; its `status` and `evaluation` are M4's verdict
on that plan, and it keeps the original `planId`. Both endpoints apply the same rules.

- `progress` may carry `phase: "repairing"` with `candidateIndex`, `requestedCount` and
  `planId`, sent before the repaired candidate. Without `phase`, `progress` means generating.
  Clients that ignore unknown fields need no change.
- `candidate.repair` (on the candidate envelope, never inside `plan`, which `CandidatePlan`
  would reject) is present only when the first evaluation was `INFEASIBLE`:

  ```json
  {
    "initialStatus": "INFEASIBLE",
    "repairsUsed": 1,
    "repairExhausted": false,
    "fixedCodes": ["OUTSIDE_OPENING_HOURS"],
    "remainingCodes": [],
    "failure": {"code": "TIMEOUT", "message": "..."},
    "discardedDuplicate": true
  }
  ```

  `fixedCodes` are the INFEASIBLE check codes of the first evaluation that the final plan no
  longer has; `remainingCodes` are those of the final plan. `repairExhausted` is true when the
  final plan is still `INFEASIBLE` after `MAX_REPAIRS` repairs. `failure` appears only after an
  error and `discardedDuplicate` only when the repair was discarded (below).
- New `warnings[]` entries:
  - `{"code": "REPAIR_FAILED", "planId", "errorCode", "message"}`: an AI error (`TIMEOUT`,
    `NETWORK`, `API_ERROR`, `MALFORMED`, `INVALID_PLAN`, …), an evaluation error or an
    unexpected error (`INTERNAL`) stopped the repair. The last evaluated plan is kept (the
    original if no repair succeeded).
  - `{"code": "REPAIR_DUPLICATE", "planId", "message"}`: the repaired plan matched another
    candidate (same places, too similar, or same theme). The original `INFEASIBLE` plan is kept
    (hidden, see §7.6) so no plan appears twice.
- Plans that are `FEASIBLE` or `UNVERIFIED` at first evaluation are never repaired.
- `/itineraries/rank` with the same request and the final plans gives the same statuses and
  order as the pipelines (TPVA-46).

### 10.2 GET `/api/v1/requests/budget-suggestion`

Query: `destination`, `departure` (optional strings), `durationDays` (1–30, default 2),
`travelers` (1–99, default 2). Out-of-range values → 422.

HTTP 200 returns `{basis, destinationId, currency, durationDays, travelers,
recommendedAmountVnd, minAmountVnd, maxAmountVnd, tiers, note}`. `basis` says whether the
suggestion came from dataset prices or a reference band. The suggestion is a starting value for
the form only. It is not evidence for feasibility. Dataset load failure → 500
`{detail: {code: "DATASET_ERROR"}}`.

**Form budget floor (frontend only).** The input form requires a total budget of at least
`MIN_BUDGET_VND` × travelers = 3,000,000 VND per traveler (`frontend/src/components/input/travelRequest.js`)
and raises suggested tiers below that floor (`clampBudgetSuggestionToMin`). This endpoint
returns unclamped values. The backend does not enforce the floor: `budget.amount` only has to be an
integer ≥ 0 (§4.3), so API clients and tests can still send small budgets such as 100 VND.

### 10.3 GET `/api/v1/places`

Query: `ids` (repeatable, at most 500), `destination`, `catalog` (boolean).

- With `ids`: returns `{places: [...]}` for the requested place IDs, scoped to `destination` when
  given. Unknown IDs are omitted.
- With `catalog=true`: returns every place of `destination` (required, otherwise 422).
- With neither: `{places: []}`.

Each place carries display fields only (`id`, `name`, `nameEn`, `destinationId`, `city`,
`address`, `openingHours`, `priceDisplay`, `description`, `intro`, `images`, and source
metadata). Missing values stay `null`. Dataset load failure → 500.

## TPVA-107 — Replace one itinerary place

### Endpoint
`POST /itineraries/replace-place`

Replace one activity with a supported place, rebuild travel legs, retime the schedule, and revalidate feasibility. No LLM is called.

### Request
- `request`: complete TravelRequest
- `plan`: complete CandidatePlan
- `dayNumber`: positive integer
- `activityId`: activity to replace
- `newPlaceId`: replacement place ID

### Response — HTTP 200
Returns `request`, updated `plan`, `status`, `evaluation`, `ranking`, `warnings`, and `replacedPlace`.

### Validation
The replacement must exist in the dataset, match the activity type, belong to the selected destination, and not duplicate another scheduled place. Prices and travel evidence must come from the dataset; missing values remain null. M4 revalidates the edited plan.

### Errors
- HTTP 404: DAY_NOT_FOUND, ACTIVITY_NOT_FOUND, PLACE_NOT_FOUND.
- HTTP 422: INVALID_INPUT, INVALID_SELECTION, SAME_PLACE, DUPLICATE_PLACE, DESTINATION_MISMATCH.

### Frontend integration
M5 should use the returned plan and evaluation rather than stale frontend calculations. The endpoint does not save changes to My Trips automatically.

## TPVA-108 — Editing candidates in Compare

### Available endpoints

GET /api/v1/places?catalog=true&destination=H

Returns available places for the selected destination.
The frontend filters alternatives by activity type, destination,
duplicate usage and other UI selection rules.

POST /itineraries/replace-place

### Request fields

- request: complete TravelRequest
- plan: complete CandidatePlan being edited
- dayNumber: day containing the selected activity
- activityId: ID of the activity being replaced
- newPlaceId: replacement place ID
- candidatePlans: optional array of 1 to 3 complete CandidatePlans

When candidatePlans is supplied:
- Candidate planIds must be unique.
- The edited plan must appear exactly once.
- The matching candidate must equal the supplied plan.
- The selected candidate is updated and all candidates are reranked.
- Other candidate plans remain unchanged.
- Invalid collections return HTTP 422 with INVALID_CANDIDATES.

### Response

The response contains:
- plan: updated selected CandidatePlan
- status: updated feasibility status
- evaluation: updated feasibility evaluation
- ranking: recalculated ranking
- warnings: unresolved issues
- replacedPlace: previous and replacement place IDs

### M5 integration notes

Send the complete candidatePlans array from the current comparison
state. Use the returned plan to replace only the edited candidate.

Refresh the comparison ranking from the response.

Do not assume a changed candidate is FEASIBLE.
Display backend warnings and feasibility status.

candidatePlans is optional for backward compatibility with TPVA-107.

The endpoint does not save edited plans automatically.
