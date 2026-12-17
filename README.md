# Personalized Travel Planning Virtual Assistant (TPVA)

Course: Computational Thinking - Group 1. A prototype that collects travel requirements, asks an LLM
for candidate itineraries in selected areas of Vietnam, then checks cost, opening hours, schedule
and travel-time constraints with deterministic code. The LLM never decides whether a plan is
feasible.

**Project page:** https://tpva2026.github.io/Project_Travel_VA/ (overview and setup guide;
source in [site/](site/)).

## What it does

- **Plan a trip in a few steps.** Pick one of 11 destinations, dates, group size, budget, pace and
  interests. The budget must be at least 3,000,000 VND per traveler.
- **Get up to 3 itineraries.** Results stream in as each candidate is generated and checked.
- **Every plan is checked by code.** Cost, opening hours, daily schedule and travel time are checked
  by `backend/app/algorithms/`. A plan is `FEASIBLE`, `INFEASIBLE` or `UNVERIFIED`, with reasons.
- **Failed plans are repaired.** An `INFEASIBLE` plan goes back to the model with its violations,
  at most 2 times, and is checked again (TPVA-141).
- **Compare and choose.** Feasible plans are ranked and only the top one is marked Recommended.
  The selected plan has a day-by-day timeline, a map, cost details and a print view.
- **Change a stop.** Replace an attraction or restaurant with another place from the dataset. Closed
  and over-budget restaurants are hidden. A place is labelled Curated when it is within 4 km of the
  stop and costs at most 100,000 VND more per person.
- **Revise through the API.** `POST /itineraries/revise` applies a change to a plan and checks it
  again. The UI does not call it yet.
- **Keep your trips.** My Trips stores trips in the browser, or on the server after Google Sign-In.

## Team

| Module | Member | Responsibility | GitHub |
| --- | --- | --- | --- |
| M1 | Nguyễn Huy Khánh | Input validation and normalization, schemas; co-owns the frontend | [@DrakyNeUwU](https://github.com/DrakyNeUwU) |
| M2 | Nguyễn Ngọc Anh Thư | Dataset for 11 destinations, travel matrix | [@ThuAhn](https://github.com/ThuAhn) |
| M3 | Nguyễn Hiếu Thiện | AI generation, repair and revision | [@thienguyen0302-art](https://github.com/thienguyen0302-art) |
| M4 | Huỳnh Nhật Hạ | Feasibility checks, cost and ranking algorithms | [@sand012](https://github.com/sand012) |
| M5 | Lê Hữu Anh Thư | UI: trip form, plan comparison, itinerary, My Trips | [@thhuule](https://github.com/thhuule) |
| M6 | Nguyễn Minh Nhật | Pipeline orchestration, API, tests and docs | [@Zoto1](https://github.com/Zoto1) |

## Requirements

- Python 3.11 or newer (CI runs 3.12 and 3.14)
- Node.js 20 or newer, with npm
- Optional: a FreeModel API key, needed only to generate itineraries
- Optional: a Google OAuth Web client ID, needed only for Sign-In and server-side My Trips

## Quick start

### 1. Backend (FastAPI, port 3001)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then edit .env, see "Configuration"
python -m uvicorn app.main:app --reload --port 3001
```

- Health check: http://localhost:3001/health
- Interactive API docs (OpenAPI): http://localhost:3001/docs

The backend starts without an AI key. Validation, evaluation, ranking, places and trips work
normally. Generation endpoints answer with a `CONFIG` error until `FREEMODEL_API_KEY` is set.

### 2. Frontend (React + Vite, port 5173)

In a second terminal:

```bash
cd frontend
npm ci
cp .env.example .env               # optional, only for Google Sign-In
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` and `/itineraries` to
`http://localhost:3001`. Set `TRAVEL_API_ORIGIN` if the backend runs on another port.

## Configuration

Copy the example files. Both already contain the team's Google OAuth client ID, which is a public
identifier, not a secret. **Never commit `.env` files or real keys.** `.gitignore` already excludes
`.env` and `.env.*` (except `.env.example`), and CI fails on anything that looks like a Google API
key.

`backend/.env` (from `backend/.env.example`):

| Variable | Purpose |
| --- | --- |
| `FREEMODEL_API_KEY` | FreeModel key. Leave empty to run without generation. Server-side only. |
| `FREEMODEL_BASE_URL`, `FREEMODEL_MODEL` | Defaults: `https://freemodel.in/v1`, `gpt-6-luna` |
| `FREEMODEL_TIMEOUT_MS`, `FREEMODEL_MAX_RETRIES` | Request timeout; at most one retry for transient HTTP errors |
| `ALLOWED_ORIGIN` | Comma-separated frontend origins allowed by CORS |
| `GOOGLE_CLIENT_ID` | OAuth Web client ID used to verify Google ID tokens |
| `TRIPS_DATABASE_PATH` | SQLite file for saved trips (default `./data/travel-va.sqlite3`) |

`frontend/.env` (from `frontend/.env.example`):

| Variable | Purpose |
| --- | --- |
| `VITE_GOOGLE_CLIENT_ID` | Same client ID as the backend's `GOOGLE_CLIENT_ID` (public, not a secret) |
| `VITE_API_BASE` | Optional. Only when the API is not served behind the same origin |

### AI provider

The only AI provider is **FreeModel** with the model **`gpt-6-luna`**
(`backend/app/services/ai/freemodel_client.py`). There is no Gemini, OpenAI or external routing
service in the code. Travel times come from the dataset's `travel_matrix.json`. The browser never
sees the AI key. See [docs/m3-freemodel.md](docs/m3-freemodel.md).

### Google Sign-In and My Trips (optional)

1. In Google Cloud Console, create an OAuth 2.0 **Web application** client and add
   `http://localhost:5173` to Authorized JavaScript origins. The app uses no client secret.
2. Put the client ID in `backend/.env` (`GOOGLE_CLIENT_ID`) and `frontend/.env`
   (`VITE_GOOGLE_CLIENT_ID`), then restart both servers.

Without sign-in, chosen trips are saved in the browser's `localStorage` only. With sign-in, the
browser sends the Google ID token as `Authorization: Bearer <token>` to this API only. The backend
checks signature, issuer, expiry and audience, and keys ownership on Google's `sub` claim. Tokens
are not logged or stored.

## Running the tests

```bash
# Backend: every test under backend/tests (pytest.ini sets testpaths = tests)
cd backend
python -m pytest -q

# Frontend: unit tests (node --test) and a production build
cd frontend
npm test
npm run build
```

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the same commands on every push to
`main` and on every pull request, plus a secret scan. Tests never call the real LLM. The one
live-generation scenario is skipped without a key. Test scenarios and their latest results are in
[docs/test_scenarios.md](docs/test_scenarios.md) and [docs/e2e_checklist.md](docs/e2e_checklist.md).

## Project structure

```text
.
├── .github/workflows/
│   ├── ci.yml                   # Backend tests, frontend tests + build, secret scan
│   └── pages.yml                # Deploys site/ to GitHub Pages
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, /health, /api/v1/info
│   │   ├── auth.py              # Google ID token verification
│   │   ├── api/                 # Routes: itineraries, requests, destinations, places, trips
│   │   ├── algorithms/          # Deterministic checks (M4): cost, schedule, travel, feasibility, ranking, stop changes
│   │   ├── schemas/             # Pydantic models + JSON schemas (TravelRequest, CandidatePlan, revision)
│   │   ├── services/            # Input validation, dataset loading, planning orchestration, place replacement, trip store
│   │   │   └── ai/              # FreeModel client, context building, prompts, generation, repair, revision
│   │   ├── mocks/               # Sample itinerary used by tests
│   │   └── data/                # Curated dataset, one folder per destination (see below)
│   ├── scripts/                 # Acceptance runner and data helpers
│   ├── tests/                   # pytest suite and fixtures
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/               # Welcome, Home (trip form), Results (compare), Selected plan, My Trips, Sign-in
│   │   ├── components/          # Form wizard, comparison, itinerary timeline/map, common UI
│   │   ├── services/            # API client, pipeline stream session, plan selection, auth session
│   │   └── utils/               # Shared helpers (money formatting)
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
├── docs/                        # Architecture, API contract, rules, test scenarios
├── scripts/, reports/           # Huế opening-hours crawl and review helpers
└── site/                        # Project page, deployed to GitHub Pages by .github/workflows/pages.yml
```

## Data and its limits

- **11 destinations** in `backend/app/data/destinations.json`, each with its own folder (`Hue/`,
  `DaNang/`, `HaNoi/`, `HoChiMinh/`, `NhaTrang/`, `LamDong/`, `LaoCai/`, `NinhBinh/`, `QuangNinh/`,
  `QuangTri/`, `AnGiang/`). Each folder has `attractions/` (four category files),
  `restaurants.json`, `accomodation.json` and `transport.json`. See
  [backend/app/data/README.md](backend/app/data/README.md).
- **Size on 17 Dec 2026:** 6,165 places to visit (73 checked by the team, the rest from
  OpenTripMap), 83 restaurants, 284 hotel room options and 60 transport fares, across all 11
  destinations.
- **Huế** is the most complete MVP destination. Other destinations may have empty or partial
  collections (`[]`).
- **Prices and opening hours are estimates** compiled by the team from Google Maps, Booking.com,
  Traveloka and similar sites. Opening hours marked `ESTIMATED` are still checked like any other
  hours. Hours marked `UNVERIFIED`, `PENDING` or `SOURCE_REPORTED_*` make the result `UNVERIFIED`.
- **Travel times are estimates.** All 6,305 rows in `travel_matrix.json` are `estimated`, none
  `verified`. A plan that relies on them is reported as `UNVERIFIED` or flagged as estimated. It is
  never reported as fully verified.
- **Unknown data stays unknown.** Missing prices, opening hours or travel times are `null` and
  make the result `UNVERIFIED`. They are never treated as 0 or filled in by the LLM.
- Places outside the dataset are rejected by grounding checks, including places proposed by the
  LLM.

## How a plan is produced

```text
TravelRequest -> input validation -> scoped dataset + context
  -> FreeModel candidate (UNVERIFIED) -> schema + grounding checks
  -> deterministic feasibility (cost, hours, schedule, travel)
  -> if INFEASIBLE: repair with the violations, re-check (at most 2 times)
  -> ranking (only the top FEASIBLE plan is Recommended) -> UI
```

The model never sets a plan's status. The request is never changed during repair. The streaming
endpoint is `POST /itineraries/pipeline-stream`; `POST /itineraries/pipeline` returns the same
result in one response.

Details: [docs/architecture.md](docs/architecture.md), API: [docs/api_contract.md](docs/api_contract.md),
rules: [docs/feasibility_rules.md](docs/feasibility_rules.md).

## Team rules

- **Every new feature needs a Jira task** (project `TPVA`) and **a pull request reviewed by at
  least one other member** before it is merged into `main`.
- One branch per task, created from `main` and named after the Jira key, for example
  `tpva-101-docs-sync`. Commit messages start with the key, for example `TPVA-101: ...`.
- CI must be green before merge.
- Never commit `.env` files or API keys. The FreeModel key lives only in `backend/.env`.
- LLM output is a *candidate*: only the deterministic checks in `backend/app/algorithms/` can mark
  a plan `FEASIBLE`.
- Do not invent data (prices, opening hours, travel times). Leave it `null` / `UNVERIFIED`.

### Module owners

| Area | Owner |
| --- | --- |
| `frontend/` | Lê Hữu Anh Thư (M5), Nguyễn Huy Khánh (M1) |
| `backend/app/main.py`, `api/`, `services/planning_service.py` | Nguyễn Minh Nhật (M6) |
| `backend/app/schemas/`, `services/input_service.py` | Nguyễn Huy Khánh (M1) |
| `backend/app/services/data_service.py`, `backend/app/data/` | Nguyễn Ngọc Anh Thư (M2) |
| `backend/app/services/ai/` | Nguyễn Hiếu Thiện (M3) |
| `backend/app/algorithms/` | Huỳnh Nhật Hạ (M4) |
| `backend/tests/`, `docs/` | everyone, for their own module |
