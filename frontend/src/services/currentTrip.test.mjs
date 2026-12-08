import assert from 'node:assert/strict'
import test from 'node:test'
import {
  LOCAL_TRIPS_KEY,
  CURRENT_TRIP_ID_KEY,
  resetCurrentTrip,
  setSelectedPlan,
  saveCurrentTripSnapshot,
  getLocalTrips,
  hasActiveDraftOrTrip,
} from './planSelection.js'

function setupMockWindow(local, session, events = []) {
  globalThis.window = {
    localStorage: {
      getItem: (key) => (local.has(key) ? local.get(key) : null),
      setItem: (key, value) => local.set(key, String(value)),
      removeItem: (key) => local.delete(key),
    },
    sessionStorage: {
      getItem: (key) => (session.has(key) ? session.get(key) : null),
      setItem: (key, value) => session.set(key, String(value)),
      removeItem: (key) => session.delete(key),
    },
    dispatchEvent: (event) => events.push(event.type),
  }
}

test('Start New Trip clears only draft state and never calls a history API', () => {
  const local = new Map()
  const session = new Map([
    ['tpva-travel-request', 'request'],
    ['tpva-ai-plan', 'generated'],
    ['tpva-generation-id', 'gen-1'],
    ['tpva-wizard-draft', '{"step":2}'],
    [CURRENT_TRIP_ID_KEY, 'local-trip-1'],
    ['unrelated-saved-trip-id', 'server-trip-1'],
  ])
  let fetchCalls = 0
  globalThis.fetch = async () => { fetchCalls += 1 }
  const events = []
  setupMockWindow(local, session, events)
  setSelectedPlan({ id: 'candidate-1' })

  resetCurrentTrip()

  assert.ok(events.includes('tpva-trip-reset'), 'New trip tells a mounted form to reset')
  assert.equal(session.has('tpva-travel-request'), false)
  assert.equal(session.has('tpva-ai-plan'), false)
  assert.equal(session.has('tpva-generation-id'), false)
  assert.equal(session.has('tpva-wizard-draft'), false)
  assert.equal(session.has(CURRENT_TRIP_ID_KEY), false)
  assert.equal(session.get('unrelated-saved-trip-id'), 'server-trip-1')
  assert.equal(local.has('tpva_selected_plan_id'), false)
  assert.equal(fetchCalls, 0)
  assert.equal(hasActiveDraftOrTrip(), false)
})

test('resetCurrentTrip never deletes browser-saved trips in tpva_local_trips', () => {
  const local = new Map()
  const session = new Map([
    ['tpva-travel-request', JSON.stringify({ preferences: { destination: 'Huế' }, durationDays: 3 })],
    ['tpva-wizard-draft', JSON.stringify({ step: 1 })],
  ])
  setupMockWindow(local, session)
  setSelectedPlan({ id: 'plan-1', title: 'Hue Heritage', destination: 'Huế' })

  const saved = saveCurrentTripSnapshot({ id: 'saved-hue-1' })
  assert.equal(getLocalTrips().length, 1)
  assert.equal(hasActiveDraftOrTrip(), true)

  resetCurrentTrip()

  assert.equal(hasActiveDraftOrTrip(), false)
  assert.equal(session.has('tpva-wizard-draft'), false)
  assert.equal(session.has(CURRENT_TRIP_ID_KEY), false)
  assert.equal(local.has(LOCAL_TRIPS_KEY), true)
  const tripsAfterReset = getLocalTrips()
  assert.equal(tripsAfterReset.length, 1)
  assert.equal(tripsAfterReset[0].id, saved.id)
})

test('hasActiveDraftOrTrip detects wizard draft, travel request, ai plan, or selected plan', () => {
  const local = new Map()
  const session = new Map()
  setupMockWindow(local, session)

  assert.equal(hasActiveDraftOrTrip(), false)

  session.set('tpva-wizard-draft', '{"step":0}')
  assert.equal(hasActiveDraftOrTrip(), true)

  session.delete('tpva-wizard-draft')
  session.set('tpva-travel-request', '{}')
  assert.equal(hasActiveDraftOrTrip(), true)

  session.delete('tpva-travel-request')
  session.set('tpva-ai-plan', '{}')
  assert.equal(hasActiveDraftOrTrip(), true)

  session.delete('tpva-ai-plan')
  setSelectedPlan({ id: 'plan-x' })
  assert.equal(hasActiveDraftOrTrip(), true)
})
