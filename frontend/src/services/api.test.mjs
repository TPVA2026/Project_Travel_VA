import assert from 'node:assert/strict'
import test from 'node:test'

test('estimated lodging remains separate from verified candidate totals', () => {
  const projection = { subtotalVnd: 2500000, totalVnd: null, uncovered: ['transport'],
    items: [{ category: 'accommodation', amountVnd: 2000000, nights: 2, rooms: 1 }] }
  const cost = getCandidateCost({ evaluation: { components: { cost: {
    known_total: 100000, total_cost: null, missing_costs: ['transport', 'accommodation'], projection,
  } } } })
  assert.equal(cost.knownTotal, 100000)
  assert.equal(cost.complete, false)
  assert.deepEqual(cost.projection, projection)
})

import {
  candidateStatusLabel,
  collectActivitySources,
  collectPlaceIds,
  collectTravelLegs,
  createNameResolver,
  displayPlaceName,
  evaluateItinerary,
  fetchBudgetSuggestion,
  fetchDestinations,
  fetchPlaceCatalog,
  formatCostRange,
  formatReason,
  generateItinerary,
  getCostItems,
  getCandidateCost,
  getCandidateRanking,
  getCandidateWarnings,
  getCheckStatus,
  getPlanServiceItems,
  getRoutingEvidence,
  groupEvaluationReasons,
  displayConflictReasons,
  indexPlaces,
  normalizeCandidateStatus,
  planSignature,
  safeSourceUrl,
  rankItineraries,
  runItineraryPipeline,
  persistEditedCandidateInSession,
  VERIFICATION_CHECKS,
} from './api.js'

const request = {
  travelPeriod: { month: '2026-12' }, durationDays: 1,
  departureLocation: 'Hue', travelers: { count: 1 },
  budget: { amount: 1000000, currency: 'VND', scope: 'group' },
}
const plan = {
  planId: 'p1', title: 'Trip', destinationId: 'H', days: [],
  missingData: [], assumptions: [],
}

test('persisted user feasibility override keeps FEASIBLE plan status and INFEASIBLE evaluation', () => {
  const previousWindow = globalThis.window
  const cache = new Map([
    ['tpva-ai-plan', JSON.stringify({
      pipeline: {
        candidates: [{
          planId: 'p1',
          plan: { planId: 'p1' },
          status: 'INFEASIBLE',
          evaluation: { status: 'INFEASIBLE' },
        }],
      },
    })],
  ])
  globalThis.window = {
    sessionStorage: {
      getItem: (key) => cache.get(key) || null,
      setItem: (key, value) => cache.set(key, String(value)),
    },
  }

  try {
    const evaluation = {
      status: 'INFEASIBLE',
      reasons: [{ status: 'INFEASIBLE', code: 'TRANSFER_GAP' }],
    }
    const updatedPlan = {
      planId: 'p1',
      status: 'FEASIBLE',
      evaluation,
      feasibilityOverride: { source: 'user_confirmation', evaluatorStatus: 'INFEASIBLE' },
    }

    assert.equal(persistEditedCandidateInSession('p1', updatedPlan, evaluation), true)
    const saved = JSON.parse(cache.get('tpva-ai-plan'))
    assert.equal(saved.pipeline.candidates[0].status, 'FEASIBLE')
    assert.equal(saved.pipeline.candidates[0].plan.feasibilityOverride.source, 'user_confirmation')
    assert.equal(saved.pipeline.candidates[0].evaluation.status, 'INFEASIBLE')
  } finally {
    if (previousWindow === undefined) delete globalThis.window
    else globalThis.window = previousWindow
  }
})

function candidatePlan(planId, placeId, placeIds = null) {
  const ids = Array.isArray(placeIds) ? placeIds : [placeId]
  return {
    planId,
    title: `Trip ${planId}`,
    destinationId: 'H',
    missingData: [],
    assumptions: [],
    days: [{
      dayNumber: 1,
      date: '2026-12-01',
      activities: ids.map((id, index) => ({
        activityId: `${planId}-a${index + 1}`,
        placeId: id,
        type: index === 1 ? 'dining' : 'sightseeing',
        startTime: `${String(9 + index).padStart(2, '0')}:00`,
        endTime: `${String(10 + index).padStart(2, '0')}:00`,
        estimatedCostVnd: 0,
        costStatus: 'KNOWN',
        reason: 'Visit',
      })),
      travelLegs: [],
    }],
  }
}

function evaluation(planId, status = 'UNVERIFIED', reasons = []) {
  return {
    planId,
    status,
    reasons,
    components: {
      cost: {
        status,
        known_total: 100000,
        missing_costs: status === 'FEASIBLE' ? [] : ['transport'],
        total_cost: status === 'FEASIBLE' ? 100000 : null,
      },
      routing: { enabled: true, routes: [] },
    },
  }
}

test('activity sources and trip services are read from backend fields safely', () => {
  assert.equal(safeSourceUrl('javascript:alert(1)'), null)
  assert.equal(safeSourceUrl('not a url'), null)
  assert.equal(safeSourceUrl('https://example.com/a'), 'https://example.com/a')

  const plan = {
    days: [
      {
        dayNumber: 1,
        activities: [{ activityId: 'a1', placeId: 'ATTR_H_01' }],
        travelLegs: [{ fromPlaceId: 'ATTR_H_01', toPlaceId: 'REST_H_01', durationMin: 12, distanceKm: 3.4 }],
      },
      { dayNumber: 2, activities: [], travelLegs: [{}] },
    ],
    evaluation: {
      components: {
        cost: {
          costEvidence: [{ activityId: 'a1', source: 'https://example.com/place' }],
          projection: {
            items: [
              { category: 'accommodation', name: 'Hotel demo — Deluxe', rooms: 1, nights: 2 },
              { category: 'transport', name: 'Hà Nội → Huế (bus)', travelers: 2 },
            ],
          },
        },
      },
    },
  }

  const sources = collectActivitySources(plan)
  assert.equal(sources.get('a1').url, 'https://example.com/place')
  assert.equal(sources.get('a1').label, 'example.com')

  const services = getPlanServiceItems(plan)
  assert.equal(services.stay.name, 'Hotel demo — Deluxe')
  assert.equal(services.transport.name, 'Hà Nội → Huế (bus)')

  const legs = collectTravelLegs(plan)
  assert.equal(legs.length, 2)
  assert.equal(legs[0].dayNumber, 1)
  assert.equal(legs[1].dayNumber, 2)
})

test('trip services read selected hotel and transport from pricedItems when projection omits them', () => {
  const services = getPlanServiceItems({
    evaluation: {
      components: {
        cost: {
          projection: { items: [] },
          pricedItems: [
            {
              category: 'accommodation',
              referenceId: 'HOTEL_VN_68_SLEEP_BOX_DALAT',
              name: 'Sleep Box Dalat',
              amountVnd: 200000,
              unitPriceVnd: 200000,
              rooms: 1,
              nights: 1,
              source: 'User-provided table',
            },
            {
              category: 'transport',
              referenceId: 'TPVA83_LAMDONG_TRANSPORT_01',
              name: 'Ho Chi Minh City → Da Lat (bus, round trip)',
              amountVnd: 996000,
              perPersonOneWayVnd: 249000,
              travelers: 2,
              source: 'https://example.com/fare',
            },
          ],
        },
      },
    },
  })

  assert.equal(services.stay.name, 'Sleep Box Dalat')
  assert.equal(services.stay.amountVnd, 200000)
  assert.equal(services.stay.unitPriceVnd, 200000)
  assert.equal(services.transport.name, 'Ho Chi Minh City → Da Lat (bus, round trip)')
  assert.equal(services.transport.amountVnd, 996000)
  assert.equal(services.transport.perPersonOneWayVnd, 249000)
})

test('cost items do not double-count an estimate also present in the projection', () => {
  const hotel = {
    category: 'accommodation',
    hotelId: 'hotel-1',
    name: 'Selected Hotel',
    amountVnd: 2380952,
  }
  const cost = {
    projection: { items: [hotel] },
    pricedItems: [hotel, {
      category: 'transport',
      referenceId: 'transport-1',
      amountVnd: 1000000,
    }],
  }

  assert.deepEqual(getCostItems(cost), [hotel, cost.pricedItems[1]])
})

test('accommodation total uses rooms and nights instead of the nightly amount field', () => {
  const stay = {
    category: 'accommodation',
    unitPriceVnd: 500000,
    rooms: 2,
    nights: 3,
    amountVnd: 500000,
  }

  assert.equal(getCostItems({ pricedItems: [stay] })[0].amountVnd, 3000000)
})

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

test('runItineraryPipeline delegates counts 1-3 to the backend pipeline', async () => {
  const calls = []
  const plans = [
    candidatePlan('p1', 'ATTR_H_01'),
    candidatePlan('p2', 'ATTR_H_03'),
    candidatePlan('p3', 'ATTR_H_09'),
  ]
  globalThis.fetch = async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) })
    const count = calls.at(-1).body.count
    const candidates = plans.slice(0, count).map((candidate) => ({
      planId: candidate.planId,
      plan: candidate,
      status: 'UNVERIFIED',
      evaluation: evaluation(candidate.planId),
    }))
    return jsonResponse({
      pipelineStatus: 'COMPLETE',
      generator: 'ai',
      candidates,
      ranking: {
        ranked: [{ planId: 'p1', score: 0.9, score100: 90 }],
        unscored: [],
        excluded: [],
      },
      warnings: [],
      status: 'UNVERIFIED',
      plan: candidates[0].plan,
      evaluation: candidates[0].evaluation,
    })
  }

  for (const count of [1, 2, 3]) {
    const result = await runItineraryPipeline(request, { count })
    assert.equal(result.candidates.length, count)
    assert.equal(result.pipelineStatus, 'COMPLETE')
    assert.equal(result.candidates[0].evaluation.components.cost.status, 'UNVERIFIED')
    assert.equal(result.ranking.ranked.length, 1)
    assert.equal(result.plan.planId, 'p1')
  }
  assert.deepEqual(calls.map(({ url }) => url), [
    '/itineraries/pipeline',
    '/itineraries/pipeline',
    '/itineraries/pipeline',
  ])
  assert.deepEqual(calls.map(({ body }) => body), [
    { request, count: 1 },
    { request, count: 2 },
    { request, count: 3 },
  ])
})

test('runItineraryPipeline surfaces zero candidates and never falls back to mock data', async () => {
  const calls = []
  globalThis.fetch = async (url) => {
    calls.push(url)
    return jsonResponse({ error: 'NO_CANDIDATES', message: 'AI returned no candidates' }, 502)
  }

  await assert.rejects(() => runItineraryPipeline(request, { count: 3 }), (error) => {
    assert.equal(error.status, 502)
    assert.equal(error.code, 'NO_CANDIDATES')
    assert.equal(error.message, 'AI returned no candidates')
    return true
  })
  assert.deepEqual(calls, ['/itineraries/pipeline'])
})

test('runItineraryPipeline maps a timeout to a retryable TIMEOUT code', async () => {
  globalThis.fetch = async () =>
    jsonResponse({ error: 'TIMEOUT', message: 'Assistant timed out' }, 504)

  await assert.rejects(() => runItineraryPipeline(request), (error) => {
    assert.equal(error.code, 'TIMEOUT')
    assert.equal(error.status, 504)
    return true
  })
})

test('runItineraryPipeline preserves the provider rate-limit code', async () => {
  globalThis.fetch = async () =>
    jsonResponse({ error: 'RATE_LIMIT', message: 'AI rate limit reached' }, 429)

  await assert.rejects(() => runItineraryPipeline(request), (error) => {
    assert.equal(error.code, 'RATE_LIMIT')
    assert.equal(error.status, 429)
    assert.match(error.message, /rate limit/i)
    return true
  })
})

test('runItineraryPipeline keeps backend partial results and legacy single-plan responses', async () => {
  const candidate = candidatePlan('p1', 'ATTR_H_01')
  globalThis.fetch = async () => jsonResponse({
    pipelineStatus: 'PARTIAL',
    candidates: [{
      planId: candidate.planId,
      plan: candidate,
      status: 'FEASIBLE',
      evaluation: evaluation(candidate.planId, 'FEASIBLE'),
    }],
    ranking: { ranked: [], unscored: [{ planId: 'p1' }], excluded: [] },
    warnings: [{ code: 'INSUFFICIENT_CANDIDATES', message: 'Only one candidate.' }],
  })
  const partial = await runItineraryPipeline(request)
  assert.equal(partial.pipelineStatus, 'PARTIAL')
  assert.equal(partial.candidates.length, 1)
  assert.equal(partial.candidates[0].status, 'FEASIBLE')
  assert.equal(partial.warnings[0].code, 'INSUFFICIENT_CANDIDATES')
  assert.equal(partial.plan.planId, 'p1')

  globalThis.fetch = async () => jsonResponse({
    status: 'UNVERIFIED',
    plan: candidate,
    evaluation: evaluation(candidate.planId),
  })
  const legacy = await runItineraryPipeline(request)
  assert.equal(legacy.candidates.length, 1)
  assert.equal(legacy.candidates[0].status, 'UNVERIFIED')
})

test('planSignature treats duplicate visits as the same candidate', () => {
  const a = candidatePlan('p1', 'ATTR_H_01')
  const b = candidatePlan('p2', 'ATTR_H_01')
  b.days[0].activities[0].startTime = '10:00'
  assert.equal(planSignature(a), planSignature(b))
  assert.notEqual(planSignature(a), planSignature(candidatePlan('p3', 'ATTR_H_03')))
})

test('comparison helpers separate known vs unknown costs and routing evidence', () => {
  const feasible = {
    planId: 'p1',
    status: 'FEASIBLE',
    evaluation: evaluation('p1', 'FEASIBLE'),
    ranking: { excluded: [] },
  }
  feasible.evaluation.components.routing.routes = [
    { status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' },
    { status: 'ROUTE_REVIEW_REQUIRED', evidenceStatus: 'UNVERIFIED' },
  ]
  const cost = getCandidateCost(feasible)
  assert.equal(cost.complete, true)
  assert.equal(cost.knownTotal, 100000)
  assert.deepEqual(cost.missing, [])

  const unverified = {
    planId: 'p2',
    status: 'UNVERIFIED',
    evaluation: evaluation('p2', 'UNVERIFIED', [{ code: 'UNSUPPORTED_LEG', status: 'UNVERIFIED', message: 'Missing leg' }]),
    ranking: { excluded: [] },
  }
  const unverifiedCost = getCandidateCost(unverified)
  assert.equal(unverifiedCost.complete, false)
  assert.deepEqual(unverifiedCost.missing, ['transport'])
  assert.equal(getRoutingEvidence(unverified).available, true)
  assert.equal(getRoutingEvidence(unverified).total, 0)

  const routing = getRoutingEvidence(feasible)
  assert.equal(routing.total, 2)
  assert.equal(routing.verified, 1)
  assert.equal(routing.unverified, 1)

  assert.equal(candidateStatusLabel('SUCCESS'), 'Unverified')
  assert.equal(normalizeCandidateStatus('FEASIBLE'), 'FEASIBLE')
  assert.equal(normalizeCandidateStatus('nope'), 'UNVERIFIED')

  const ranking = {
    ranked: [{ planId: 'p1', score: 0.5, score100: 50 }],
    unscored: [{ planId: 'p2' }],
    excluded: [{ planId: 'p3', reasons: [] }],
  }
  assert.equal(getCandidateRanking(ranking, 'p1').kind, 'ranked')
  assert.equal(getCandidateRanking(ranking, 'p1').position, 1)
  assert.equal(getCandidateRanking(ranking, 'p2').kind, 'unscored')
  assert.equal(getCandidateRanking(ranking, 'p3').kind, 'excluded')

  const warnings = getCandidateWarnings(unverified, ranking)
  assert.deepEqual(warnings.map((warning) => warning.code), ['UNSUPPORTED_LEG'])
})

test('API helpers use their individual endpoint contracts', async () => {
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, body: JSON.parse(options.body) })
    return new Response(JSON.stringify({ ok: true }), {
      status: 200, headers: { 'content-type': 'application/json' },
    })
  }
  await generateItinerary(request)
  await evaluateItinerary(request, plan)
  await rankItineraries(request, [plan])
  assert.deepEqual(calls.map((item) => item.url), [
    '/itineraries/generate', '/itineraries/evaluate', '/itineraries/rank',
  ])
  assert.deepEqual(calls[1].body, { request, plan })
  assert.deepEqual(calls[2].body, { request, plans: [plan] })
})

test('rankItineraries sends the Google token so ranking can use trip history', async () => {
  const claims = { sub: 'google-sub-a', exp: Math.floor(Date.now() / 1000) + 3600 }
  const token = `x.${Buffer.from(JSON.stringify(claims)).toString('base64url')}.y`
  const store = new Map([['tpva-google-id-token', token]])
  const previous = globalThis.sessionStorage
  globalThis.sessionStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  }
  const headers = []
  globalThis.fetch = async (url, options) => {
    headers.push([url, options.headers.Authorization || null])
    return new Response(JSON.stringify({ ok: true }), {
      status: 200, headers: { 'content-type': 'application/json' },
    })
  }
  try {
    await rankItineraries(request, [plan])
    await evaluateItinerary(request, plan)
    store.clear()
    await rankItineraries(request, [plan])
  } finally {
    globalThis.sessionStorage = previous
  }
  assert.deepEqual(headers, [
    ['/itineraries/rank', `Bearer ${token}`],
    ['/itineraries/evaluate', null],
    ['/itineraries/rank', null],
  ])
})

test('HTTP status without a message gets a useful user-facing error', async () => {
  globalThis.fetch = async () => new Response('', { status: 501 })
  await assert.rejects(() => rankItineraries(request, [plan]), (error) => {
    assert.equal(error.status, 501)
    assert.match(error.message, /not available/i)
    return true
  })
})

test('fetchDestinations returns the backend-supported destination list', async () => {
  const destinations = [{ id: 'H', city: 'Huế' }, { id: 'NT', city: 'Nha Trang' }]
  globalThis.fetch = async (url, options) => {
    assert.equal(url, '/api/v1/destinations')
    assert.equal(options, undefined)
    return new Response(JSON.stringify({ total: 2, destinations }), {
      status: 200, headers: { 'content-type': 'application/json' },
    })
  }

  assert.deepEqual(await fetchDestinations(), destinations)
})

test('fetchBudgetSuggestion sends query params and returns suggestion JSON or throws on error', async (t) => {
  const originalFetch = globalThis.fetch
  t.after(() => { globalThis.fetch = originalFetch })
  const controller = new AbortController()
  const mockSuggestion = {
    basis: 'reference_band',
    currency: 'VND',
    durationDays: 3,
    travelers: 4,
    recommendedAmountVnd: 10000000,
    tiers: [],
  }
  globalThis.fetch = async (url, options) => {
    const parsed = new URL(url, 'http://localhost')
    assert.equal(parsed.pathname, '/api/v1/requests/budget-suggestion')
    assert.equal(parsed.searchParams.get('destination'), 'Huế')
    assert.equal(parsed.searchParams.get('departure'), 'Hà Nội')
    assert.equal(parsed.searchParams.get('durationDays'), '3')
    assert.equal(parsed.searchParams.get('travelers'), '4')
    assert.equal(options?.signal, controller.signal)
    return Response.json(mockSuggestion)
  }
  const result = await fetchBudgetSuggestion({
    destination: ' Huế ',
    departure: ' Hà Nội ',
    durationDays: 3,
    travelers: 4,
    signal: controller.signal,
  })
  assert.deepEqual(result, mockSuggestion)

  globalThis.fetch = async () => Response.json({ detail: 'Invalid parameters.' }, { status: 400 })
  await assert.rejects(() => fetchBudgetSuggestion({ durationDays: 2, travelers: 2 }), (error) => {
    assert.equal(error.status, 400)
    assert.equal(error.message, 'Invalid parameters.')
    return true
  })
})


test('fetchPlaceCatalog loads canonical names from backend including imported places', async (t) => {
  const originalFetch = globalThis.fetch
  t.after(() => { globalThis.fetch = originalFetch })
  globalThis.fetch = async (url) => {
    const parsed = new URL(url, 'http://localhost')
    assert.equal(parsed.pathname, '/api/v1/places')
    assert.deepEqual(parsed.searchParams.getAll('ids'), ['ATTR_H_03', 'REST_H_05', 'OTM_VN_48_X', 'ATTR_UNKNOWN'])
    return Response.json({ places: [
      { id: 'ATTR_H_03', name: 'Đại Nội', openingHours: '07:00 - 17:30' },
      { id: 'REST_H_05', name: 'Bún bò mệ Kéo', openingHours: '06:00 - 10:00' },
      { id: 'OTM_VN_48_X', name: 'Địa điểm Đà Nẵng' },
    ] })
  }
  const places = await fetchPlaceCatalog({
    ids: ['ATTR_H_03', 'REST_H_05', 'OTM_VN_48_X', 'ATTR_UNKNOWN'],
  })

  assert.deepEqual(places.map((place) => place.name), ['Đại Nội', 'Bún bò mệ Kéo', 'Địa điểm Đà Nẵng'])
  assert.equal(places[0].openingHours, '07:00 - 17:30')
  assert.equal(places[1].openingHours, '06:00 - 10:00')
})

test('place lookup sends the selected destination to avoid loading other folders', async (t) => {
  const originalFetch = globalThis.fetch
  t.after(() => { globalThis.fetch = originalFetch })
  globalThis.fetch = async (url) => {
    const parsed = new URL(url, 'http://localhost')
    assert.equal(parsed.searchParams.get('destination'), 'H')
    assert.deepEqual(parsed.searchParams.getAll('ids'), ['ATTR_H_03'])
    return Response.json({ places: [{ id: 'ATTR_H_03', name: 'Đại Nội' }] })
  }
  assert.equal((await fetchPlaceCatalog({ ids: ['ATTR_H_03'], destination: 'H' }))[0].name, 'Đại Nội')
})


test('Results helpers group backend reasons into topics', () => {
  const evaluation = {
    reasons: [
      { status: 'UNVERIFIED', code: 'BUDGET', message: 'Known costs exceed budget.' },
      { status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG', path: 'days.0.travelLegs', message: 'Missing leg.' },
      { status: 'INFEASIBLE', code: 'DESTINATION_ID', message: 'Unknown destination.' },
    ],
    components: {
      cost: { reasons: ['Required costs are missing or invalid: transport, accommodation.'] },
      travel: { reasons: [{ status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG', path: 'days.0.travelLegs', message: 'Missing leg.' }] },
    },
  }
  const ranking = {
    excluded: [{ planId: 'p1', reasons: [{ status: 'UNVERIFIED', code: 'TRIP_TIME_LIMIT', message: 'Too long.' }] }],
  }

  const groups = groupEvaluationReasons(evaluation, ranking, 'p1')

  assert.deepEqual(groups.map((group) => group.key), ['budget', 'travelTime', 'routing', 'plan'])
  assert.deepEqual(groups.map((group) => group.label), ['Budget', 'Travel time', 'Unverified route', 'Trip details'])
  assert.equal(groups[2].reasons.length, 1)
})

test('Results helpers map ids to names, resolve activity ids and keep unknown ids', () => {
  const placesById = indexPlaces([
    { id: 'ATTR_H_03', name: 'Đại Nội', openingHours: '07:00 - 17:30' },
    { id: 'REST_H_05', name: 'Bún bò mệ Kéo', openingHours: '06:00 - 10:00' },
  ])
  const plan = {
    days: [{
      activities: [
        { activityId: 'act-001', placeId: 'ATTR_H_03' },
        { activityId: 'act-002', placeId: 'REST_H_05' },
      ],
      travelLegs: [{ fromPlaceId: 'ATTR_H_03', toPlaceId: 'REST_H_05' }],
    }],
  }

  assert.deepEqual(collectPlaceIds(plan).sort(), ['ATTR_H_03', 'REST_H_05'])
  assert.equal(displayPlaceName('ATTR_H_03', placesById), 'Đại Nội')
  assert.equal(displayPlaceName('ATTR_UNKNOWN', placesById), 'ATTR_UNKNOWN')
  assert.equal(createNameResolver(plan, placesById)('act-002'), 'Bún bò mệ Kéo')
  assert.equal(
    formatReason({ code: 'TRANSFER_GAP', status: 'INFEASIBLE', message: 'Thời gian giữa act-001 và act-002.' }, { plan, placesById }),
    'Not enough travel time between Đại Nội and Bún bò mệ Kéo.'
  )
})

test('Evaluation checks use clear labels and never invent a status', () => {
  assert.deepEqual(VERIFICATION_CHECKS.map((check) => check.label), ['Budget', 'Schedule', 'Travel'])
  assert.equal(getCheckStatus({ components: { cost: { status: 'UNVERIFIED' } } }, 'cost'), 'UNVERIFIED')
  assert.equal(getCheckStatus({ components: { cost: { status: 'SUCCESS' } } }, 'cost'), null)
  assert.equal(getCheckStatus(null, 'cost'), null)
})

async function renderCandidateComparison(candidates, ranking, selectedPlan = null) {
  const { JSDOM, VirtualConsole } = await import('jsdom')
  const { build } = await import('esbuild')
  const { mkdtemp, rm } = await import('node:fs/promises')
  const { join } = await import('node:path')
  const { fileURLToPath, pathToFileURL } = await import('node:url')

  const virtualConsole = new VirtualConsole()
  const dom = new JSDOM('<div id="root"></div>', { url: 'http://localhost/', virtualConsole })
  const replacements = {
    window: dom.window,
    document: dom.window.document,
    navigator: dom.window.navigator,
    HTMLElement: dom.window.HTMLElement,
    IS_REACT_ACT_ENVIRONMENT: true,
  }
  const authToken = 'eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJ0ZXN0LXVzZXIiLCJuYW1lIjoiVGVzdCBVc2VyIiwiZW1haWwiOiJ0ZXN0QGV4YW1wbGUuY29tIiwiZXhwIjoxNzk1Njg2OTM5fQ.'
  dom.window.sessionStorage.setItem('tpva-google-id-token', authToken)
  if (selectedPlan) {
    dom.window.localStorage.setItem('tpva_selected_plan_id', selectedPlan.planId)
    dom.window.localStorage.setItem('tpva_selected_plan_data', JSON.stringify(selectedPlan))
    replacements.fetch = async (url, options = {}) => {
      const href = String(url)
      if (href.includes('/api/v1/places?')) {
        assert.equal(new URL(url, 'http://localhost').searchParams.get('destination'), selectedPlan.destinationId)
        return Response.json({ places: [
          { id: 'OTM_VN_48_X', name: 'Địa điểm Đà Nẵng', city: 'Đà Nẵng', destinationId: 'VN_48' },
        ] })
      }
      if (href.includes('/api/trips')) {
        const method = String(options.method || 'GET').toUpperCase()
        const body = options.body ? JSON.parse(options.body) : {}
        const itinerary = body.itinerary || selectedPlan
        return Response.json({ trip: { id: itinerary.savedTripId || 'trip-test', itinerary } }, { status: method === 'POST' ? 201 : 200 })
      }
      return Response.json({}, { status: 404 })
    }
  }
  const originals = new Map(Object.keys(replacements).map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]))
  for (const [key, value] of Object.entries(replacements)) {
    Object.defineProperty(globalThis, key, { configurable: true, writable: true, value })
  }

  const temp = await mkdtemp(fileURLToPath(new URL('../../node_modules/.candidate-comparison-test-', import.meta.url)))
  const output = join(temp, 'CandidateComparison.mjs')

  async function cleanup() {
    for (const [key, descriptor] of originals) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor)
      else delete globalThis[key]
    }
    await rm(temp, { recursive: true, force: true })
  }

  try {
    await build({
      entryPoints: [fileURLToPath(new URL(selectedPlan ? '../pages/SelectedPlanPage.jsx' : '../components/comparison/CandidateComparison.jsx', import.meta.url))],
      outfile: output,
      bundle: true,
      format: 'esm',
      platform: 'node',
      jsx: 'automatic',
      packages: 'external',
      loader: { '.jpg': 'empty', '.png': 'empty' },
      define: { 'import.meta.env.VITE_API_BASE': 'undefined' },
    })
    const React = (await import('react')).default
    const { act } = await import('react')
    const { createRoot } = await import('react-dom/client')
    const { MemoryRouter } = await import('react-router-dom')
    const { default: CandidateComparison } = await import(pathToFileURL(output).href)
    const root = createRoot(dom.window.document.querySelector('#root'))
    await act(async () => {
      root.render(
        React.createElement(
          MemoryRouter,
          null,
          React.createElement(CandidateComparison, {
            candidates,
            ranking,
            selectedPlanId: null,
            placesById: new Map([
              ['ATTR_H_01', { id: 'ATTR_H_01', name: 'lăng Khải Định', city: 'Huế', destinationId: 'H' }],
            ]),
            onSelectPlan: () => {},
          })
        )
      )
      await new Promise((resolve) => setTimeout(resolve, 10))
    })
    return {
      dom,
      root,
      async cleanup() {
        await act(async () => {
          root.unmount()
        })
        dom.window.close()
        await cleanup()
      },
    }
  } catch (error) {
    await cleanup()
    throw error
  }
}

test('SelectedPlanPage resolves saved place IDs from the backend after reopening', async () => {
  const selected = { ...candidatePlan('saved-plan', 'OTM_VN_48_X'), destinationId: 'VN_48', status: 'UNVERIFIED', missing: [] }
  const { dom, cleanup } = await renderCandidateComparison([], {}, selected)
  try {
    const { act } = await import('react')
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)) })
    assert.equal(dom.window.document.querySelector('.activity-name')?.textContent, 'Địa điểm Đà Nẵng')
    assert.equal(dom.window.document.querySelector('.activity-card')?.getAttribute('data-place-id'), 'OTM_VN_48_X')
  } finally {
    await cleanup()
  }
})

test('CandidateComparison keeps projected estimates off the compact card without promoting status', async () => {
  const result = evaluation('hotel-demo')
  result.components.cost.projection = {
    subtotalVnd: 2400000, totalVnd: null, uncovered: ['transport'],
    items: [{ category: 'accommodation', name: 'Hotel demo', rooms: 1, nights: 2, amountVnd: 2200000 }],
  }
  const { dom, cleanup } = await renderCandidateComparison([
    { planId: 'hotel-demo', status: 'UNVERIFIED', plan: candidatePlan('hotel-demo', 'ATTR_H_01'), evaluation: result },
  ], { ranked: [], unscored: [], excluded: [] })
  try {
    const body = dom.window.document.body.textContent
    assert.doesNotMatch(body, /Estimated total/)
    assert.doesNotMatch(body, /Unverified 1 cost item/)
    assert.equal(dom.window.document.querySelector('[data-testid="candidate-recommended-hotel-demo"]'), null)
  } finally {
    await cleanup()
  }
})

test('CandidateComparison keeps transport projection details for the detail page', async () => {
  const result = evaluation('transport-demo')
  result.components.cost.projection = {
    subtotalVnd: 800000, totalVnd: null, uncovered: [],
    items: [{ category: 'transport', name: 'Hà Nội → Huế (bus)', travelers: 2,
      perPersonVnd: 400000, amountVnd: 800000, status: 'ESTIMATED', sourceUrl: null }],
  }
  const { dom, cleanup } = await renderCandidateComparison([
    { planId: 'transport-demo', status: 'UNVERIFIED', plan: candidatePlan('transport-demo', 'ATTR_H_01'), evaluation: result },
  ], { ranked: [], unscored: [], excluded: [] })
  try {
    const body = dom.window.document.body.textContent
    assert.doesNotMatch(body, /2 people/)
    assert.doesNotMatch(body, /One way/)
    assert.doesNotMatch(body, /Unverified 1 cost item/)
  } finally { await cleanup() }
})

test('SelectedPlanPage shows projections and verification details for a plan', async () => {
  const result = evaluation('hotel-detail', 'UNVERIFIED', [
    { code: 'BUDGET', status: 'UNVERIFIED', message: 'Budget is missing or invalid.' },
  ])
  result.components.cost.costEvidence = [
    { activityId: 'hotel-detail-a1', category: 'activities', source: 'https://example.com/place' },
  ]
  result.components.cost.projection = {
    subtotalVnd: 3200000, totalVnd: null, uncovered: [],
    items: [
      {
        category: 'accommodation', name: 'Hotel demo — Deluxe', rooms: 1, nights: 2,
        unitPriceVnd: 1100000, amountVnd: 2200000, status: 'ESTIMATED',
        sourceUrl: 'https://example.com/hotel',
      },
      {
        category: 'transport', name: 'Hà Nội → Huế (bus)', travelers: 2,
        perPersonVnd: 400000, amountVnd: 800000, status: 'ESTIMATED',
        sourceUrl: 'https://example.com/bus',
      },
    ],
  }
  const selected = {
    ...candidatePlan('hotel-detail', 'ATTR_H_01'),
    days: [
      ...candidatePlan('hotel-detail', 'ATTR_H_01').days,
      {
        dayNumber: 2,
        date: '2026-12-02',
        activities: [{
          activityId: 'hotel-detail-a2',
          placeId: 'ATTR_H_02',
          type: 'sightseeing',
          startTime: '09:00',
          endTime: '10:00',
        }],
        travelLegs: [],
      },
    ],
    id: 'hotel-detail',
    status: 'UNVERIFIED',
    evaluation: result,
    missing: [],
  }
  const { dom, cleanup } = await renderCandidateComparison([], {}, selected)
  try {
    const body = dom.window.document.body.textContent
    assert.match(body, /Estimated trip total/)
    assert.match(body, /3,200,000/)
    assert.match(body, /Stay/)
    assert.match(body, /1 room/)
    assert.match(body, /2 nights/)
    assert.match(body, /Hotel demo/)
    assert.match(body, /Transport/)
    assert.match(body, /Hà Nội → Huế/)
    assert.match(body, /2 people/)
    assert.match(body, /800,000 VND/)
    assert.doesNotMatch(body, /Travel legs by day/)
    const serviceSources = dom.window.document.querySelectorAll('.service-card .source-name-link')
    assert.equal(serviceSources.length, 2)
    assert.equal(serviceSources[0].getAttribute('href'), 'https://example.com/hotel')
    assert.equal(serviceSources[1].getAttribute('href'), 'https://example.com/bus')
    const activitySource = dom.window.document.querySelector('.activity-card .source-name-link')
    assert.equal(activitySource.getAttribute('href'), 'https://example.com/place')
    assert.equal(activitySource.getAttribute('target'), '_blank')
    assert.match(activitySource.getAttribute('rel'), /noopener/)
    const mapsLinks = dom.window.document.querySelectorAll('.activity-card .activity-maps-link')
    assert.equal(mapsLinks.length, 2)
    assert.match(mapsLinks[0].getAttribute('href'), /^https:\/\/www\.google\.com\/maps\/search\/\?api=1&query=/)
    assert.equal(mapsLinks[0].getAttribute('target'), '_blank')
    assert.equal(dom.window.document.querySelector('.activity-name-row .source-link'), null)
    assert.equal(dom.window.document.querySelector('.cost-row .source-link'), null)
    assert.doesNotMatch(body, /Request a change/)
    assert.match(body, /Verification checks/)
    assert.match(body, /Budget/)
    assert.equal(dom.window.document.querySelectorAll('.intro-actions button').length, 2)
    assert.ok(dom.window.document.querySelector('.selected-summary-actions'))
    assert.ok(dom.window.document.querySelector('.selected-summary-back'))
    assert.equal(dom.window.document.querySelectorAll('.chosen-header-tools button').length, 0)
    const { act } = await import('react')
    assert.equal(dom.window.document.querySelectorAll('.timeline-day-group').length, 2)
    await act(async () => {
      dom.window.document.querySelector('[data-testid="schedule-day-2"]').click()
    })
    assert.equal(dom.window.document.querySelectorAll('.timeline-day-group').length, 1)
    assert.match(dom.window.document.querySelector('.timeline-day-group').textContent, /Day 2/)
    await act(async () => {
      dom.window.document.querySelector('[data-testid="schedule-day-all"]').click()
    })
    assert.equal(dom.window.document.querySelectorAll('.timeline-day-group').length, 2)
    const checklistInput = dom.window.document.querySelector('.trip-checklist .checklist-input')
    assert.ok(checklistInput)
    assert.equal(dom.window.localStorage.getItem('tpva_trip_checklist:hotel-detail'), null)
    await act(async () => {
      checklistInput.click()
    })
    assert.deepEqual(
      JSON.parse(dom.window.localStorage.getItem('tpva_trip_checklist:hotel-detail')),
      { 'room-transport-prices': true }
    )

    assert.equal(dom.window.document.querySelector('.chosen-header-banner'), null)
    const removeButton = dom.window.document.querySelector('.selected-summary-actions .btn-remove')
    assert.match(removeButton.textContent, /Remove from your trip/)
    assert.match(
      dom.window.document.querySelector('.chosen-notice').textContent,
      /Saved as your trip\. Find it again under Your itinerary\./
    )
    await act(async () => {
      removeButton.click()
    })
    assert.equal(dom.window.document.querySelector('.chosen-notice'), null)
    assert.match(
      dom.window.document.querySelector('.chosen-header-banner').textContent,
      /Removed from your trip/
    )
    const saveButton = dom.window.document.querySelector('.selected-summary-actions .btn-choose')
    assert.match(saveButton?.textContent || '', /Save to My Trips/)
    await act(async () => {
      saveButton?.click()
    })
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 80)) })
    assert.ok(dom.window.document.body.textContent)
  } finally {
    await cleanup()
  }
})

test('CandidateComparison renders 0-3 candidates and compares same-destination plans', async () => {
  for (const count of [0, 1, 2, 3]) {
    const routeSets = [
      ['ATTR_H_01', 'ATTR_H_02', 'ATTR_H_03'],
      ['ATTR_H_01', 'ATTR_H_03', 'ATTR_H_02'],
      ['ATTR_H_01', 'ATTR_H_04', 'ATTR_H_05'],
    ]
    const candidates = Array.from({ length: count }, (_, index) => {
      const id = `p-${count}-${index + 1}`
      const plan = candidatePlan(
        id,
        'ATTR_H_01',
        count === 3 ? routeSets[index] : null
      )
      if (count === 3) {
        plan.days.push({
          dayNumber: 2,
          date: '2026-12-02',
          activities: [{
            activityId: `${id}-day-2`,
            placeId: 'ATTR_H_06',
            type: 'sightseeing',
            startTime: '09:00',
            endTime: '10:00',
          }],
        })
      }
      return {
        planId: id,
        status: 'UNVERIFIED',
        plan,
        evaluation: evaluation(id),
      }
    })
    const { dom, cleanup } = await renderCandidateComparison(candidates, {
      ranked: [],
      unscored: [],
      excluded: [],
    })
    try {
      const cards = dom.window.document.querySelectorAll('.plan-card')
      assert.equal(cards.length, count)
      if (count === 0) {
        assert.match(dom.window.document.body.textContent, /No itineraries to compare/)
      } else {
        const sectionHeading = dom.window.document.querySelector('#candidate-results-heading')
        assert.equal(sectionHeading.textContent.trim(), 'Find the plan that feels like you')
        assert.equal(
          sectionHeading.nextElementSibling.textContent.trim(),
          'Compare recommended destinations, stops, and daily pace to find your best fit. Tap a card to flip and see what is different.'
        )
        assert.doesNotMatch(dom.window.document.body.textContent, /3 plan comparison/i)

        if (count === 1) {
          assert.equal(dom.window.document.querySelector('.compare-matrix'), null)
          assert.equal(dom.window.document.querySelector('.route-compare'), null)
          assert.equal(dom.window.document.querySelector('.same-destination-note'), null)
          assert.equal(dom.window.document.querySelector('.card-difference'), null)
          assert.doesNotMatch(
            dom.window.document.body.textContent,
            /1 itineraries|unique stop|Only here|Only in this plan|different mix of stops/i
          )
        }

        if (count === 3) {
          const doc = dom.window.document
          assert.match(doc.body.textContent, /3 plans · Huế/)
          assert.match(doc.body.textContent, /Same destination, different plans/)
          assert.deepEqual(
            [...doc.querySelectorAll('.card-plan-name')].map((node) => node.textContent),
            ['Relaxed Explorer', 'Balanced Highlights', 'Full Experience']
          )
          assert.match(doc.body.textContent, /View details/)
          assert.match(doc.body.textContent, /Choose plan/)
          assert.match(
            doc.body.textContent,
            /Adds 2 stops no other plan includes: ATTR_H_04, ATTR_H_05\./
          )
          assert.match(
            doc.body.textContent,
            /Uses the same stops as Option 1, but in a different order\./
          )
          assert.ok(doc.querySelector('.plan-comparison-grid'))
          assert.ok(doc.querySelectorAll('.plan-card').length >= 3)

          const highlightLinks = [...doc.querySelectorAll('.card-highlight-link')]
          assert.ok(highlightLinks.length >= 3)
          for (const link of highlightLinks) {
            assert.equal(link.getAttribute('target'), '_blank')
            assert.match(link.getAttribute('href') || '', /^https:\/\//)
          }
          const { act } = await import('react')
          await act(async () => {
            highlightLinks[0].click()
          })
          assert.equal(doc.querySelectorAll('.plan-flip-card.is-flipped').length, 0)

          const flipCard = doc.querySelector('[data-testid="plan-card-1"]')
          await act(async () => {
            doc.querySelector('[data-testid="card-flip-1"]').click()
          })
          assert.ok(flipCard.classList.contains('is-flipped'))
          const backFace = flipCard.querySelector('.plan-face-back')
          assert.equal(backFace.getAttribute('aria-hidden'), 'false')
          assert.ok(backFace.querySelector('.plan-back-media'))
          assert.ok(backFace.querySelector('.plan-back-body'))
          assert.match(backFace.textContent, /What’s different/)
          assert.match(
            backFace.textContent,
            /Uses the same stops as Option 2, but in a different order\./
          )
          assert.match(backFace.textContent, /Route at a glance/)
          assert.ok(backFace.querySelector('.plan-back-route'))
          await act(async () => {
            doc.querySelector('[data-testid="compare-flip-all"]').click()
          })
          assert.equal(doc.querySelectorAll('.plan-flip-card.is-flipped').length, 3)
          await act(async () => {
            doc.querySelector('[data-testid="card-flip-back-1"]').click()
          })
          assert.equal(doc.querySelectorAll('.plan-flip-card.is-flipped').length, 2)
          await act(async () => {
            flipCard.querySelector('.card-destination').click()
          })
          assert.equal(doc.querySelectorAll('.plan-flip-card.is-flipped').length, 3)
        }
      }
    } finally {
      await cleanup()
    }
  }
})

test('CandidateComparison UI separates FEASIBLE, UNVERIFIED and INFEASIBLE candidates', async () => {
  const feasiblePlan = candidatePlan('p-feasible', 'ATTR_H_01')
  const unverifiedPlan = candidatePlan('p-unverified', 'ATTR_H_01')
  const infeasiblePlan = candidatePlan('p-infeasible', 'ATTR_H_01')
  const candidates = [
    {
      planId: 'p-feasible',
      status: 'FEASIBLE',
      plan: feasiblePlan,
      evaluation: {
        planId: 'p-feasible',
        status: 'FEASIBLE',
        reasons: [],
        components: {
          cost: { status: 'FEASIBLE', known_total: 500000, missing_costs: [], total_cost: 500000, budget: 1000000 },
          schedule: { status: 'FEASIBLE', reasons: [] },
          travel: { status: 'FEASIBLE', reasons: [] },
          routing: { enabled: true, routes: [
            { status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' },
            { status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' },
          ] },
        },
      },
    },
    {
      planId: 'p-unverified',
      status: 'UNVERIFIED',
      plan: unverifiedPlan,
      evaluation: {
        planId: 'p-unverified',
        status: 'UNVERIFIED',
        reasons: [{ code: 'UNSUPPORTED_LEG', status: 'UNVERIFIED', message: 'Chặng đi chưa được xác minh.' }],
        components: {
          cost: { status: 'UNVERIFIED', known_total: 200000, missing_costs: ['transport'], total_cost: null, budget: 1000000 },
          schedule: { status: 'UNVERIFIED', reasons: [] },
          travel: { status: 'UNVERIFIED', reasons: [] },
          routing: { enabled: true, routes: [] },
        },
      },
    },
    {
      planId: 'p-infeasible',
      status: 'INFEASIBLE',
      plan: infeasiblePlan,
      evaluation: {
        planId: 'p-infeasible',
        status: 'INFEASIBLE',
        reasons: [{ code: 'BUDGET', status: 'INFEASIBLE', message: 'Known costs exceed budget.' }],
        components: {
          cost: { status: 'INFEASIBLE', known_total: 900000, missing_costs: [], total_cost: 900000, budget: 500000 },
          schedule: { status: 'FEASIBLE', reasons: [] },
          travel: { status: 'FEASIBLE', reasons: [] },
          routing: { enabled: true, routes: [] },
        },
      },
    },
  ]
  const ranking = {
    ranked: [{ planId: 'p-feasible', score: 0.8, score100: 80 }],
    unscored: [{ planId: 'p-unverified' }],
    excluded: [{ planId: 'p-infeasible', status: 'INFEASIBLE', reasons: [] }],
  }

  const { dom, cleanup } = await renderCandidateComparison(candidates, ranking)
  const doc = dom.window.document
  try {
    assert.equal(doc.querySelector('[data-testid="candidate-status-p-feasible"]').textContent, 'Feasible')
    assert.equal(doc.querySelector('[data-testid="candidate-status-p-unverified"]').textContent, 'Unverified')
    assert.equal(doc.querySelector('[data-testid="candidate-status-p-infeasible"]').textContent, 'Not feasible')

    // Only the ranked FEASIBLE candidate carries a verified recommendation tag.
    assert.ok(doc.querySelector('[data-testid="candidate-recommended-p-feasible"]'))
    assert.equal(doc.querySelector('[data-testid="candidate-recommended-p-unverified"]'), null)
    assert.equal(doc.querySelector('[data-testid="candidate-recommended-p-infeasible"]'), null)
    // Numeric rank and score are never shown in comparison cards.
    assert.equal(doc.querySelector('.card-why-rank'), null)
    assert.doesNotMatch(doc.body.textContent, /Rank #\d+/)
    assert.doesNotMatch(doc.body.textContent, /80\.0\/100/)

    // Known vs unknown costs are never conflated.
    assert.match(doc.body.textContent, /Total cost/)
    assert.match(doc.body.textContent, /Known costs · partial/)
    assert.doesNotMatch(doc.body.textContent, /Unverified 1 cost item/)

    // Check note alerts (Busy day / Limited flexibility / Needs review boxes) are hidden in comparison cards.
    assert.equal(doc.querySelector('.card-calm-notes'), null)
    assert.doesNotMatch(doc.body.textContent, /Busy day:|Limited flexibility:/)

    // INFEASIBLE cannot be selected and is never called verified/recommended.
    const infeasibleCard = [...doc.querySelectorAll('.plan-card')].find((node) => node.textContent.includes('Not feasible'))
    const selectButton = [...infeasibleCard.querySelectorAll('button')].find((node) => node.textContent.includes('Choose plan'))
    assert.equal(selectButton.disabled, true)
    assert.equal(infeasibleCard.textContent.includes('Recommended'), false)
    assert.match(infeasibleCard.textContent, /Breaks trip constraints/)
  } finally {
    await cleanup()
  }
})

test('CandidateComparison marks only the #1 ranked FEASIBLE card as Recommended and avoids Recommended option on single UNVERIFIED card', async () => {
  const feasible1 = candidatePlan('p1', 'ATTR_H_01')
  const feasible2 = candidatePlan('p2', 'ATTR_H_02')
  const makeFeasibleCandidate = (id, plan) => ({
    planId: id,
    status: 'FEASIBLE',
    plan,
    evaluation: {
      planId: id,
      status: 'FEASIBLE',
      reasons: [],
      components: {
        cost: { status: 'FEASIBLE', known_total: 500000, missing_costs: [], total_cost: 500000, budget: 1000000 },
        schedule: { status: 'FEASIBLE', reasons: [] },
        travel: { status: 'FEASIBLE', reasons: [] },
        routing: { enabled: true, routes: [] },
      },
    },
  })

  const multiCandidates = [
    makeFeasibleCandidate('p1', feasible1),
    makeFeasibleCandidate('p2', feasible2),
  ]
  const multiRanking = {
    ranked: [
      { planId: 'p1', rank: 1, score: 0.9, score100: 90 },
      { planId: 'p2', rank: 2, score: 0.75, score100: 75 },
    ],
    unscored: [],
    excluded: [],
  }

  const multi = await renderCandidateComparison(multiCandidates, multiRanking)
  try {
    const doc = multi.dom.window.document
    assert.ok(doc.querySelector('[data-testid="candidate-recommended-p1"]'))
    assert.equal(doc.querySelector('[data-testid="candidate-recommended-p2"]'), null)
    assert.equal(doc.querySelectorAll('.badge-suggested').length, 1)
  } finally {
    await multi.cleanup()
  }

  const singleUnverified = await renderCandidateComparison(
    [
      {
        planId: 'p-only-unverified',
        status: 'UNVERIFIED',
        plan: candidatePlan('p-only-unverified', 'ATTR_H_01'),
        evaluation: {
          planId: 'p-only-unverified',
          status: 'UNVERIFIED',
          reasons: [],
          components: {
            cost: { status: 'UNVERIFIED', known_total: 400000, missing_costs: ['lodging'] },
            schedule: { status: 'UNVERIFIED', reasons: [] },
            travel: { status: 'UNVERIFIED', reasons: [] },
            routing: { enabled: true, routes: [] },
          },
        },
      },
    ],
    { ranked: [], unscored: [{ planId: 'p-only-unverified' }], excluded: [] }
  )
  try {
    const doc = singleUnverified.dom.window.document
    assert.equal(doc.querySelector('.badge-suggested'), null)
    assert.equal(doc.querySelector('.card-option-kicker')?.textContent, 'Option 1')
    assert.equal(doc.body.textContent.includes('Recommended option'), false)
  } finally {
    await singleUnverified.cleanup()
  }
})

test('formatReason prefers the backend userMessage over the developer message', () => {
  assert.equal(
    formatReason({
      code: 'OUTSIDE_OPENING_HOURS',
      status: 'INFEASIBLE',
      message: 'Hoạt động act-001 ngoài giờ mở cửa.',
      userMessage: 'Khai Dinh Tomb opens at 07:00, but this visit starts at 06:30.',
    }),
    'Khai Dinh Tomb opens at 07:00, but this visit starts at 06:30.'
  )
})

test('formatCostRange keeps an open max and tells free from unknown', () => {
  assert.equal(formatCostRange({ min: 260000, max: null }), 'From 300,000 VND')
  assert.equal(formatCostRange({ min: 260000, max: 340000 }), '300,000 VND')
  assert.equal(formatCostRange({ min: 260000, max: 460000 }), '300,000 – 500,000 VND')
  assert.equal(formatCostRange({ min: 0, max: 0 }), '0 VND')
  assert.equal(formatCostRange({ min: null, max: null }), null)
  assert.equal(formatCostRange(null), null)
})

test('getCandidateCost exposes the backend cost range', () => {
  const costRange = { min: 100, max: null, free: ['a1'], unknown: ['transport'] }
  const cost = getCandidateCost({ evaluation: { components: { cost: { known_total: 100, costRange } } } })
  assert.deepEqual(cost.range, costRange)
})

test('CandidateComparison renders Price unverified instead of 0 VND when known_total is 0 and cost is incomplete', async () => {
  const result = evaluation('zero-known', 'UNVERIFIED')
  result.components.cost = {
    status: 'UNVERIFIED',
    known_total: 0,
    missing_costs: ['tickets', 'transport'],
    total_cost: null,
  }
  const { dom, cleanup } = await renderCandidateComparison(
    [
      { planId: 'zero-known-1', status: 'UNVERIFIED', plan: candidatePlan('zero-known-1', 'ATTR_H_01'), evaluation: result },
      { planId: 'zero-known-2', status: 'UNVERIFIED', plan: candidatePlan('zero-known-2', 'ATTR_H_02'), evaluation: result },
    ],
    { ranked: [], unscored: [], excluded: [] }
  )
  try {
    const body = dom.window.document.body.textContent
    assert.match(body, /Price unverified/)
    assert.doesNotMatch(body, /0 VND/)
    assert.match(body, /View details/)
    assert.match(body, /Choose plan/)
  } finally {
    await cleanup()
  }
})


test('NETWORK errors retain their backend error code', async () => {
  const { normalizePipelineError } = await import('./api.js')

  const error = normalizePipelineError({
    status: 502,
    message: 'Connection failed',
    body: {
      error: 'NETWORK',
    },
  })

  assert.equal(error.code, 'NETWORK')
  assert.equal(error.status, 502)
  assert.equal(error.message, 'Connection failed')
})

test('post-edit missing travel time is shown once per directed leg', () => {
  const first = 'No travel time is available from Mỹ Khê Beach to Bep Cuon.'
  const second = 'No travel time is available from Bep Cuon to Cau Thuan Phuoc Bridge.'
  const groups = [
    { key: 'travelTime', label: 'Travel time', reasons: [
      { status: 'UNVERIFIED', code: 'TRANSFER_GAP', userMessage: first },
      { status: 'UNVERIFIED', code: 'TRANSFER_GAP', userMessage: second },
    ] },
    { key: 'routing', label: 'Unverified route', reasons: [
      { status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG', userMessage: first },
      { status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG', userMessage: second },
    ] },
  ]
  const displayed = displayConflictReasons(groups)
  assert.equal(displayed.length, 2)
  assert.deepEqual(displayed.map(({ reason }) => reason.userMessage), [first, second])
  assert.equal(groups[1].reasons.length, 2) // Underlying checks remain unchanged.
})

test('post-edit warnings preserve other route failures and distinct legs', () => {
  const groups = [
    { key: 'travelTime', label: 'Travel time', reasons: [
      { status: 'UNVERIFIED', code: 'TRANSFER_GAP',
        userMessage: 'No travel time is available from A to B.' },
      { status: 'INFEASIBLE', code: 'TRANSFER_GAP',
        userMessage: 'Not enough travel time between B and C.' },
    ] },
    { key: 'routing', label: 'Unverified route', reasons: [
      { status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG',
        userMessage: 'No travel time is available from A to B.' },
      { status: 'UNVERIFIED', code: 'UNSUPPORTED_LEG',
        userMessage: 'No travel time is available from B to A.' },
    ] },
  ]
  const displayed = displayConflictReasons(groups)
  assert.equal(displayed.length, 3)
  assert.equal(displayed[1].reason.status, 'INFEASIBLE')
  assert.match(displayed[2].reason.userMessage, /from B to A/)
})
