import assert from 'node:assert/strict'
import test from 'node:test'
import {
  LOCAL_TRIPS_KEY,
  CURRENT_TRIP_ID_KEY,
  deriveTripTitle,
  getLocalTrips,
  getSavedLocalTrips,
  saveCurrentTripSnapshot,
  openLocalTrip,
  deleteLocalTrip,
  hasActiveDraftOrTrip,
  getSelectedPlanId,
  getSelectedPlan,
  setSelectedPlan,
  clearSelectedPlan,
  isPlanSelected,
} from './planSelection.js'

const localStore = new Map()
const sessionStore = new Map()
const dispatchedEvents = []

function makeStorage(map) {
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
    clear: () => map.clear(),
  }
}

function resetMocks() {
  localStore.clear()
  sessionStore.clear()
  dispatchedEvents.length = 0
  globalThis.window = {
    localStorage: makeStorage(localStore),
    sessionStorage: makeStorage(sessionStore),
    dispatchEvent: (event) => dispatchedEvents.push(event),
  }
}

test('planSelection - initial state is null', () => {
  resetMocks()
  assert.equal(getSelectedPlanId(), null)
  assert.equal(getSelectedPlan(), null)
  assert.equal(isPlanSelected('p1'), false)
  assert.deepEqual(getLocalTrips(), [])
  assert.equal(hasActiveDraftOrTrip(), false)
})

test('planSelection - set and get plan by ID', () => {
  resetMocks()
  setSelectedPlan('p2')
  assert.equal(getSelectedPlanId(), 'p2')
  assert.equal(isPlanSelected('p2'), true)
  assert.equal(isPlanSelected('p1'), false)
})

test('planSelection - set plan with object', () => {
  resetMocks()
  const planObj = { id: 'p1', destination: 'Ha Giang', title: 'Ha Giang Loop' }
  setSelectedPlan(planObj)
  assert.equal(getSelectedPlanId(), 'p1')
  assert.deepEqual(getSelectedPlan(), planObj)
  assert.equal(isPlanSelected('p1'), true)
  assert.equal(hasActiveDraftOrTrip(), true)
})

test('planSelection - clear selected plan', () => {
  resetMocks()
  setSelectedPlan('p3')
  assert.equal(isPlanSelected('p3'), true)
  clearSelectedPlan()
  assert.equal(getSelectedPlanId(), null)
  assert.equal(getSelectedPlan(), null)
  assert.equal(isPlanSelected('p3'), false)
})

test('deriveTripTitle formats destination, days, and date ranges cleanly', () => {
  assert.equal(
    deriveTripTitle({
      preferences: { destination: 'Huế' },
      durationDays: 3,
      travelPeriod: { startDate: '2026-12-14', endDate: '2026-12-16' },
    }),
    'Huế · 3 days (14 Dec – 16 Dec)'
  )
  assert.equal(
    deriveTripTitle({
      departureLocation: 'Hồ Chí Minh',
      durationDays: 3,
    }),
    'From Hồ Chí Minh · 3 days'
  )
  assert.equal(
    deriveTripTitle({
      preferences: { destination: 'Đà Nẵng' },
      durationDays: 1,
      travelPeriod: { startDate: '2026-12-14', endDate: '2026-12-14' },
    }),
    'Đà Nẵng · 1 day (14 Dec)'
  )
  assert.equal(
    deriveTripTitle({
      tripName: '  Hue Heritage Escape  ',
      preferences: { destination: 'Huế' },
      durationDays: 3,
      travelPeriod: { startDate: '2026-12-14', endDate: '2026-12-16' },
    }),
    'Hue Heritage Escape'
  )
  assert.equal(deriveTripTitle(null, 'Hội An'), 'Hội An')
  assert.equal(deriveTripTitle(null, ''), 'Untitled trip')
})

test('saveCurrentTripSnapshot reads session fallbacks, upserts, sorts, and dispatches event', () => {
  resetMocks()
  const request = {
    departureLocation: 'Hồ Chí Minh',
    preferences: { destination: 'Huế' },
    durationDays: 3,
    travelPeriod: { startDate: '2026-12-14', endDate: '2026-12-16' },
  }
  const pipeline = {
    pipelineStatus: 'COMPLETE',
    candidates: [{ planId: 'cand-1', status: 'FEASIBLE', plan: { planId: 'cand-1', title: 'Heritage Hue' } }],
  }
  const rawSessionPlan = {
    requestKey: JSON.stringify(request),
    identity: JSON.stringify([request, 'gen-1', null]),
    pipeline,
  }
  const chosen = { id: 'cand-1', planId: 'cand-1', title: 'Heritage Hue', destination: 'Huế' }

  sessionStore.set('tpva-travel-request', JSON.stringify(request))
  sessionStore.set('tpva-ai-plan', JSON.stringify(rawSessionPlan))
  sessionStore.set('tpva-generation-id', 'gen-1')
  setSelectedPlan(chosen)

  const saved = saveCurrentTripSnapshot()
  assert.ok(saved.id)
  assert.equal(sessionStore.get(CURRENT_TRIP_ID_KEY), saved.id)
  assert.equal(saved.title, 'Huế · 3 days (14 Dec – 16 Dec)')
  assert.deepEqual(saved.request, request)
  assert.deepEqual(saved.pipeline, pipeline)
  assert.deepEqual(saved.rawSessionPlan, rawSessionPlan)
  assert.equal(saved.generationId, 'gen-1')
  assert.deepEqual(saved.selectedPlan, chosen)
  assert.equal(
    dispatchedEvents.some((event) => event?.type === 'tpva-local-trips-changed'),
    true
  )

  const stored = JSON.parse(localStore.get(LOCAL_TRIPS_KEY))
  assert.equal(stored.length, 1)
  assert.equal(stored[0].id, saved.id)

  // Upsert preserves custom title when updated again with same session trip ID
  const custom = saveCurrentTripSnapshot({ id: saved.id, title: 'Hue Family Trip' })
  assert.equal(custom.title, 'Hue Family Trip')
  const updated = saveCurrentTripSnapshot()
  assert.equal(updated.id, saved.id)
  assert.equal(updated.title, 'Hue Family Trip')
  assert.equal(getLocalTrips().length, 1)
})

test('openLocalTrip restores sessionStorage (preferring rawSessionPlan or wrapping pipeline) and selectedPlan', () => {
  resetMocks()
  const requestA = { preferences: { destination: 'Huế' }, durationDays: 2 }
  const rawA = { requestKey: JSON.stringify(requestA), identity: 'custom-id', pipeline: { candidates: [{ planId: 'a1' }] } }
  const planA = { id: 'a1', planId: 'a1', title: 'Hue Relaxed', destination: 'Huế' }

  const tripA = saveCurrentTripSnapshot({
    id: 'trip-a',
    request: requestA,
    pipeline: rawA.pipeline,
    selectedPlan: planA,
  })
  // Inject explicit rawSessionPlan into localStorage for tripA to test raw preference
  const listWithRaw = getLocalTrips().map((t) =>
    t.id === tripA.id ? { ...t, rawSessionPlan: rawA, generationId: 'gen-a' } : t
  )
  localStore.set(LOCAL_TRIPS_KEY, JSON.stringify(listWithRaw))

  // Also save tripB without rawSessionPlan and without selectedPlan
  const requestB = { preferences: { destination: 'Đà Nẵng' }, durationDays: 3 }
  const pipelineB = { pipelineStatus: 'COMPLETE', candidates: [{ planId: 'b1' }] }
  saveCurrentTripSnapshot({
    id: 'trip-b',
    request: requestB,
    pipeline: pipelineB,
    selectedPlan: null,
  })

  // Open tripA -> restores rawSessionPlan & selectedPlan
  sessionStore.clear()
  clearSelectedPlan()
  dispatchedEvents.length = 0

  const openedA = openLocalTrip('trip-a')
  assert.equal(openedA.id, 'trip-a')
  assert.equal(sessionStore.get(CURRENT_TRIP_ID_KEY), 'trip-a')
  assert.deepEqual(JSON.parse(sessionStore.get('tpva-travel-request')), requestA)
  assert.equal(sessionStore.get('tpva-generation-id'), 'gen-a')
  assert.deepEqual(JSON.parse(sessionStore.get('tpva-ai-plan')), rawA)
  assert.deepEqual(getSelectedPlan(), planA)
  assert.equal(dispatchedEvents.some((e) => e?.type === 'tpva-trip-saved'), true)

  // Open tripB -> wraps pipelineB with matching requestKey/identity and clears selectedPlan
  const openedB = openLocalTrip('trip-b')
  assert.equal(openedB.id, 'trip-b')
  const restoredAiB = JSON.parse(sessionStore.get('tpva-ai-plan'))
  assert.equal(restoredAiB.requestKey, JSON.stringify(requestB))
  assert.equal(restoredAiB.identity, JSON.stringify([requestB, null, null]))
  assert.deepEqual(restoredAiB.pipeline, pipelineB)
  assert.equal(getSelectedPlan(), null)
})

test('deleteLocalTrip removes trip, clears active current trip id when matching, and dispatches event', () => {
  resetMocks()
  saveCurrentTripSnapshot({ id: 'trip-1', request: { preferences: { destination: 'Huế' }, durationDays: 2 } })
  saveCurrentTripSnapshot({ id: 'trip-2', request: { preferences: { destination: 'Hà Nội' }, durationDays: 3 } })
  sessionStore.set(CURRENT_TRIP_ID_KEY, 'trip-2')
  dispatchedEvents.length = 0

  deleteLocalTrip('trip-2')

  const remaining = getLocalTrips()
  assert.equal(remaining.length, 1)
  assert.equal(remaining[0].id, 'trip-1')
  assert.equal(sessionStore.has(CURRENT_TRIP_ID_KEY), false)
  assert.equal(dispatchedEvents.some((e) => e?.type === 'tpva-local-trips-changed'), true)
})

test('saveCurrentTripSnapshot prefers request.tripId and updates the same trip in place', () => {
  resetMocks()
  const request = {
    tripId: 'trip-abcd1234',
    tripName: 'Da Nang Escape',
    departureLocation: 'Hà Nội',
    preferences: { destination: 'Đà Nẵng' },
    durationDays: 2,
  }
  const first = saveCurrentTripSnapshot({ request })
  assert.equal(first.id, 'trip-abcd1234')
  assert.equal(first.title, 'Da Nang Escape')

  const second = saveCurrentTripSnapshot({
    request: { ...request, durationDays: 3 },
    selectedPlan: { id: 'plan-1', planId: 'plan-1', destination: 'Đà Nẵng' },
  })
  assert.equal(second.id, 'trip-abcd1234')
  assert.equal(getLocalTrips().length, 1)
})

test('getSavedLocalTrips excludes unchosen comparison drafts (TPVA-120)', () => {
  resetMocks()
  saveCurrentTripSnapshot({
    id: 'draft-only',
    request: { preferences: { destination: 'Huế' }, durationDays: 2 },
    pipeline: { candidates: [{ planId: 'c1' }] },
    selectedPlan: null,
  })
  saveCurrentTripSnapshot({
    id: 'saved-trip',
    request: { preferences: { destination: 'Đà Nẵng' }, durationDays: 2 },
    pipeline: { candidates: [{ planId: 'c2' }] },
    selectedPlan: { id: 'c2', planId: 'c2', destination: 'Đà Nẵng' },
  })
  assert.equal(getLocalTrips().length, 2)
  const saved = getSavedLocalTrips()
  assert.equal(saved.length, 1)
  assert.equal(saved[0].id, 'saved-trip')
})
