import assert from 'node:assert/strict'
import test from 'node:test'
import { getValidAlternatives, openingStatus } from './itineraryEdit.js'
import {
  assessDiningAlternatives,
  buildFeasibilityOverride,
  reviewReplacement,
  statusWithAcceptedTravel,
} from './stopReplacement.js'

const plan = {
  planId: 'p', destinationId: 'H',
  days: [{
    dayNumber: 1, date: '2026-12-20', // Sunday
    activities: [
      { activityId: 'A1', placeId: 'S1', type: 'sightseeing', startTime: '09:00', endTime: '11:00' },
      { activityId: 'A2', placeId: 'R0', type: 'dining', startTime: '18:00', endTime: '19:00' },
    ],
  }],
  evaluation: { status: 'FEASIBLE', reasons: [], components: { cost: { status: 'FEASIBLE', known_total: 100 } } },
}
const PATH = 'days.0.activities.1'
const gap = (to, status = 'INFEASIBLE', from = 'S1') => ({
  status, code: 'TRANSFER_GAP', path: 'days.0', fromPlaceId: from, toPlaceId: to, userMessage: 'About 45 minutes are needed.',
})
const result = (status, reasons = [], cost = {}) => ({
  status, reasons, components: { cost: { status: 'FEASIBLE', known_total: 100, missing_costs: [], ...cost } },
})

test('openingStatus reads split shifts, weekdays and whole visits; missing hours are unknown', () => {
  const at = (openingHours, startTime, endTime, date = '2026-12-20') =>
    openingStatus({ openingHours }, { date, startTime, endTime })
  assert.equal(at('11:00 - 14:00; 17:00 - 21:00', '18:00', '19:00'), 'open')
  assert.equal(at('11:00 - 14:00; 17:00 - 21:00', '15:00', '16:00'), 'closed')
  assert.equal(at('10:00 - 18:30', '18:00', '19:00'), 'closed')
  assert.equal(at('06:30 - 11:00; 15:00 - 03:00', '23:00', '23:59'), 'open')
  assert.equal(at('Mon-Sat 11:00-00:00; Sun 11:00-23:00', '22:30', '23:30'), 'closed')
  assert.equal(at('Mon-Sat 11:00-00:00; Sun 11:00-23:00', '22:30', '23:30', '2026-12-19'), 'open')
  assert.equal(at('Mon-Sat 11:00-22:00', '12:00', '13:00'), 'unknown')
  assert.equal(at(null, '12:00', '13:00'), 'unknown')
  assert.equal(at('Tue-Sun 08:30-17:30; closed during Lunar New Year', '20:00', '21:00'), 'unknown')
})

test('a restaurant open only in its second shift is offered for dinner', () => {
  const ids = getValidAlternatives(plan, 1, 'A2', [
    { id: 'R1', name: 'Two shifts', type: 'dining', openingHours: '11:00 - 14:00; 17:00 - 21:00' },
    { id: 'R2', name: 'Lunch only', type: 'dining', openingHours: '11:00 - 14:00' },
    { id: 'R3', name: 'No hours', type: 'dining' },
  ]).map((place) => place.id)
  assert.deepEqual(new Set(ids), new Set(['R1', 'R3']))
})

test('closed and over-budget restaurants are hidden, far and incomplete ones stay with a note', async () => {
  const outcomes = {
    FAR: result('INFEASIBLE', [gap('FAR')]),
    CLOSED: result('INFEASIBLE', [{ status: 'INFEASIBLE', code: 'OUTSIDE_OPENING_HOURS', path: PATH }]),
    COSTLY: result('INFEASIBLE', [{ status: 'INFEASIBLE', code: 'BUDGET', path: 'costs' }], { status: 'INFEASIBLE', known_total: 999 }),
    NOPRICE: result('UNVERIFIED', [], { status: 'UNVERIFIED', missing_costs: ['A2'] }),
    NOHOURS: result('UNVERIFIED', [{ status: 'UNVERIFIED', code: 'OPENING_HOURS', path: PATH }]),
    GOOD: result('FEASIBLE'),
  }
  const list = await assessDiningAlternatives({
    request: {}, plan, dayNumber: 1, activityId: 'A2',
    alternatives: [...Object.keys(outcomes), 'ERROR'].map((id) => ({ id, name: id, type: 'dining', nearCurrentStop: true })),
    evaluate: async (_, edited) => {
      const id = edited.days[0].activities[1].placeId
      if (!outcomes[id]) throw new Error('offline')
      return outcomes[id]
    },
  })
  const byId = Object.fromEntries(list.map((place) => [place.id, place.assessment]))
  assert.deepEqual(Object.keys(byId), ['GOOD', 'FAR', 'NOPRICE', 'NOHOURS', 'ERROR'])
  assert.deepEqual(byId.GOOD, { curated: true, notes: [] })
  assert.ok(Object.entries(byId).every(([id, value]) => id === 'GOOD' || (!value.curated && value.notes.length > 0)))
  assert.match(byId.FAR.notes[0], /Far from your route/)
  assert.match(byId.NOPRICE.notes[0], /Price not available/)
  assert.match(byId.NOHOURS.notes[0], /Opening hours not available/)
})

test('only places within 4 km of the replaced stop can be Curated; others stay listed', async () => {
  // 0.01 degree of latitude is about 1.11 km.
  const at = (id, latitude) => ({ id, name: id, type: 'dining', latitude, longitude: 107.58 })
  const catalog = [
    at('R0', 16.46), at('NEAR', 16.49), at('JUST_IN', 16.4959), at('JUST_OUT', 16.4961),
    { id: 'NOCOORDS', name: 'NOCOORDS', type: 'dining' },
  ]
  const run = async (places) => {
    const alternatives = getValidAlternatives(plan, 1, 'A2', places)
    const list = await assessDiningAlternatives({
      request: {}, plan, dayNumber: 1, activityId: 'A2', alternatives, evaluate: async () => result('FEASIBLE'),
    })
    return Object.fromEntries(list.map((place) => [place.id, place.assessment]))
  }
  const byId = await run(catalog)
  assert.deepEqual(Object.keys(byId).filter((id) => byId[id].curated).sort(), ['JUST_IN', 'NEAR'])
  assert.deepEqual(byId.JUST_OUT, { curated: false, notes: [] })
  assert.equal(byId.NOCOORDS.curated, false)
  // The replaced stop has no exact coordinates: distance cannot be confirmed.
  const unknownOrigin = await run([{ ...catalog[0], latitude: null }, ...catalog.slice(1)])
  assert.ok(Object.values(unknownOrigin).every((value) => !value.curated))
})

test('when the trip is already over budget, cheaper restaurants stay visible', async () => {
  const over = (known_total) => result('INFEASIBLE', [], { status: 'INFEASIBLE', known_total })
  const list = await assessDiningAlternatives({
    request: {}, plan: { ...plan, evaluation: over(500) }, dayNumber: 1, activityId: 'A2',
    alternatives: ['CHEAP', 'DEAR'].map((id) => ({ id, name: id, type: 'dining' })),
    evaluate: async (_, edited) => over(edited.days[0].activities[1].placeId === 'CHEAP' ? 400 : 600),
  })
  assert.deepEqual(list.map((place) => place.id), ['CHEAP'])
  assert.equal(list[0].assessment.curated, false)
})

function review(evaluation, acceptedKeys = []) {
  const editedPlan = structuredClone(plan)
  editedPlan.days[0].activities[1].placeId = 'FAR'
  return reviewReplacement({ evaluation, editedPlan, dayNumber: 1, placeId: 'FAR', acceptedKeys })
}

test('accepting a far restaurant makes the plan feasible', () => {
  const evaluation = result('INFEASIBLE', [gap('FAR')])
  const checked = review(evaluation)
  assert.equal(checked.status, 'INFEASIBLE')
  assert.equal(checked.statusIfAccepted, 'FEASIBLE')
  const override = buildFeasibilityOverride(evaluation, checked.newKeys)
  assert.deepEqual(override.acceptedTravel, ['S1>FAR'])
  assert.match(override.note, /45 minutes/)
  // The accepted leg survives a later edit, but not once the leg is gone.
  assert.equal(review(evaluation, ['S1>FAR']).status, 'FEASIBLE')
  assert.deepEqual(review(evaluation, ['S1>GONE']).carriedKeys, [])
})

test('accepting travel never hides other violations or missing data', () => {
  const closed = { status: 'INFEASIBLE', code: 'OUTSIDE_OPENING_HOURS', path: 'days.0.activities.0' }
  assert.equal(review(result('INFEASIBLE', [gap('FAR'), closed])).statusIfAccepted, 'INFEASIBLE')
  assert.equal(review(result('INFEASIBLE', [gap('FAR'), gap('S9', 'INFEASIBLE', 'S8')])).statusIfAccepted, 'INFEASIBLE')
  assert.equal(review(result('INFEASIBLE', [gap('FAR'), { status: 'UNVERIFIED', code: 'OPENING_HOURS' }])).statusIfAccepted, 'UNVERIFIED')
  assert.equal(statusWithAcceptedTravel({ status: 'INFEASIBLE', reasons: [] }), 'INFEASIBLE')
  assert.equal(statusWithAcceptedTravel(null), 'UNVERIFIED')
})
