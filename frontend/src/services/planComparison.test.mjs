import assert from 'node:assert/strict'
import test from 'node:test'

import {
  candidateKey,
  compareCandidatePlans,
  planDayStats,
  planMix,
  planPaceLabel,
  planStops,
  sharedDestination,
} from './planComparison.js'

const placesById = new Map(
  ['P1', 'P2', 'P3', 'P4', 'P5', 'P6'].map((id, index) => [
    id,
    { id, name: `Place ${index + 1}` },
  ])
)

function activity(placeId, startTime, type = 'sightseeing') {
  return {
    activityId: `${placeId}-${startTime}`,
    placeId,
    type,
    startTime,
    endTime: startTime,
  }
}

function candidate(planId, days, destinationId = 'H') {
  return {
    planId,
    status: 'UNVERIFIED',
    plan: { planId, destinationId, title: planId, days },
  }
}

const candidateA = candidate('a', [
  { dayNumber: 1, activities: [activity('P1', '08:00'), activity('P2', '10:00', 'dining'), activity('P3', '12:00')] },
  { dayNumber: 2, activities: [activity('P4', '08:00')] },
])
const candidateB = candidate('b', [
  { dayNumber: 1, activities: [activity('P1', '08:00'), activity('P3', '10:00'), activity('P2', '12:00', 'dining')] },
  { dayNumber: 2, activities: [activity('P4', '08:00')] },
])
const candidateC = candidate('c', [
  { dayNumber: 1, activities: [activity('P1', '08:00'), activity('P5', '10:00')] },
  { dayNumber: 2, activities: [activity('P4', '08:00'), activity('P6', '10:00', 'dining')] },
])

test('planStops keeps days and activities in schedule order', () => {
  const stops = planStops(candidateB.plan)
  assert.deepEqual(stops.map((stop) => stop.placeId), ['P1', 'P3', 'P2', 'P4'])
  assert.deepEqual(stops.map((stop) => stop.dayNumber), [1, 1, 1, 2])
})

test('planDayStats and planMix summarise the route shape', () => {
  assert.deepEqual(planDayStats(candidateA.plan), [
    { dayNumber: 1, count: 3, firstStart: '08:00', lastEnd: '12:00' },
    { dayNumber: 2, count: 1, firstStart: '08:00', lastEnd: '08:00' },
  ])
  assert.deepEqual(planMix(candidateA.plan), { sights: 3, meals: 1, total: 4 })
})

test('same stops in a different order are described as an order change', () => {
  const entries = compareCandidatePlans([candidateA, candidateB], placesById)
  assert.equal(entries[0].uniqueNames.length, 0)
  assert.equal(entries[1].uniqueNames.length, 0)
  assert.equal(
    entries[1].difference,
    'Uses the same stops as Option 1, but in a different order.'
  )
  assert.equal(entries[1].differenceType, 'order')
})

test('unique stops are named and flagged in the route preview', () => {
  const entries = compareCandidatePlans([candidateA, candidateB, candidateC], placesById)
  const third = entries[2]
  assert.deepEqual(third.uniqueNames, ['Place 5', 'Place 6'])
  assert.equal(
    third.difference,
    'Adds 2 stops no other plan includes: Place 5, Place 6.'
  )
  const uniqueStops = third.routes.flatMap((day) => day.stops).filter((stop) => stop.unique)
  assert.deepEqual(uniqueStops.map((stop) => stop.placeId), ['P5', 'P6'])
})

test('sharedDestination only returns one id when every plan matches', () => {
  assert.equal(sharedDestination(compareCandidatePlans([candidateA, candidateB], placesById)), 'H')
  const [single] = compareCandidatePlans([candidateA], placesById)
  assert.equal(single.difference, '')
  assert.deepEqual(single.uniqueNames, [])
  assert.ok(single.routes.flatMap((day) => day.stops).every((stop) => !stop.unique))

  const other = candidate('d', [{ dayNumber: 1, activities: [activity('P1', '08:00')] }], 'N')
  assert.equal(sharedDestination(compareCandidatePlans([candidateA, other], placesById)), '')
})

test('candidateKey accepts both candidate and legacy plan shapes', () => {
  assert.equal(candidateKey(candidateA), 'a')
  assert.equal(candidateKey({ plan: { planId: 'legacy' } }), 'legacy')
})

test('planRoutes uses activity.name fallback instead of raw placeId when catalog misses an id', () => {
  const planWithNames = candidate('named', [
    {
      dayNumber: 1,
      activities: [
        { activityId: 'a1', placeId: 'p1', name: 'Ngũ Hành Sơn', type: 'sightseeing', startTime: '08:30', endTime: '10:30' },
        { activityId: 'a2', placeId: 'p2', name: 'Mì Quảng Bà Mua', type: 'dining', startTime: '11:30', endTime: '12:30' },
      ],
    },
  ])
  const [entry] = compareCandidatePlans([planWithNames], new Map())
  assert.deepEqual(
    entry.routes[0].stops.map((stop) => stop.name),
    ['Ngũ Hành Sơn', 'Mì Quảng Bà Mua']
  )
  assert.equal(planPaceLabel(planWithNames.plan), 'Relaxed pace')
})

test('planPaceLabel counts sightseeing/attraction stops rather than meals, with untyped fallback', () => {
  const relaxedCulturalVisit = candidate('relaxed', [1, 2, 3].map((dayNumber) => ({
    dayNumber,
    activities: [
      activity(`S${dayNumber}1`, '08:00', 'sightseeing'),
      activity(`M${dayNumber}1`, '11:30', 'dining'),
      activity(`S${dayNumber}2`, '13:30', 'attraction'),
      activity(`S${dayNumber}3`, '16:00', 'sightseeing'),
      activity(`M${dayNumber}2`, '18:30', 'meal'),
    ],
  }))).plan
  assert.equal(planPaceLabel(relaxedCulturalVisit), 'Relaxed pace')

  const balancedPlan = candidate('balanced', [
    {
      dayNumber: 1,
      activities: [
        activity('S1', '08:00', 'sightseeing'),
        activity('S2', '10:00', 'sightseeing'),
        activity('M1', '12:00', 'dining'),
        activity('S3', '14:00', 'sightseeing'),
        activity('S4', '16:00', 'attraction'),
        activity('M2', '18:30', 'dining'),
      ],
    },
  ]).plan
  assert.equal(planPaceLabel(balancedPlan), 'Balanced pace')

  const packedPlan = candidate('packed', [
    {
      dayNumber: 1,
      activities: [
        activity('S1', '08:00', 'sightseeing'),
        activity('S2', '09:30', 'sightseeing'),
        activity('S3', '11:00', 'sightseeing'),
        activity('S4', '13:30', 'sightseeing'),
        activity('S5', '15:30', 'sightseeing'),
      ],
    },
  ]).plan
  assert.equal(planPaceLabel(packedPlan), 'Packed pace')

  const untypedPlan = candidate('untyped', [
    {
      dayNumber: 1,
      activities: [
        activity('A1', '08:00', 'activity'),
        activity('A2', '10:00', 'activity'),
        activity('A3', '12:00', 'dining'),
      ],
    },
  ]).plan
  assert.equal(planPaceLabel(untypedPlan), 'Relaxed pace')
})

test('compareCandidatePlans assigns distinct leadPlaceId and builds differenceBullets', () => {
  const c1 = {
    ...candidate('p1', [
      {
        dayNumber: 1,
        activities: [
          { ...activity('P1', '08:00', 'sightseeing'), endTime: '09:30' },
          { ...activity('P2', '11:00', 'dining'), endTime: '12:00' },
          { ...activity('P3', '14:00', 'sightseeing'), endTime: '19:30' },
        ],
      },
    ]),
    evaluation: {
      components: {
        cost: { known_total: 450000, missing_costs: [], total_cost: 450000 },
        routing: { routes: [{ status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' }] },
      },
    },
  }
  const c2 = {
    ...candidate('p2', [
      {
        dayNumber: 1,
        activities: [
          { ...activity('P1', '08:30', 'sightseeing'), endTime: '10:00' },
          { ...activity('P3', '10:30', 'sightseeing'), endTime: '12:00' },
          { ...activity('P2', '12:30', 'dining'), endTime: '18:00' },
        ],
      },
    ]),
    evaluation: {
      components: {
        cost: { known_total: 0, missing_costs: ['transport'], total_cost: null },
        routing: { routes: [] },
      },
    },
  }
  const c3 = {
    ...candidate('p3', [
      {
        dayNumber: 1,
        activities: [
          { ...activity('P1', '09:00', 'sightseeing'), endTime: '10:30' },
          { ...activity('P5', '11:00', 'sightseeing'), endTime: '17:00' },
        ],
      },
    ]),
    evaluation: {
      components: {
        cost: { known_total: 320000, missing_costs: ['accommodation'], total_cost: null },
        routing: {
          routes: [
            { status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' },
            { status: 'UNVERIFIED', evidenceStatus: 'UNVERIFIED' },
          ],
        },
      },
    },
  }

  const entries = compareCandidatePlans([c1, c2, c3], placesById)
  const leadIds = entries.map((entry) => entry.leadPlaceId)
  assert.equal(new Set(leadIds).size, 3)
  assert.equal(entries[2].leadPlaceId, 'P5')

  assert.equal(entries[0].differenceBullets.length, 3)
  assert.match(entries[0].differenceBullets[0], /Reorders stops vs Option 2/)
  assert.match(entries[0].differenceBullets[1], /2 sights · 1 meal · 08:00–19:30/)
  assert.match(entries[0].differenceBullets[2], /Total 450,000 VND · 1\/1 legs verified/)

  assert.doesNotMatch(entries[1].differenceBullets[2], /0 VND/)
  assert.match(entries[1].differenceBullets[2], /Costs unverified · Legs unverified/)

  assert.match(entries[2].differenceBullets[0], /Unique stops: Place 5/)
  assert.match(entries[2].differenceBullets[2], /Known 320,000 VND \(partial\) · 1\/2 legs verified/)
})
