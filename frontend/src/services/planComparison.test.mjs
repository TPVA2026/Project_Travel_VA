import assert from 'node:assert/strict'
import test from 'node:test'

import {
  assignPlanPersonas,
  buildCalmCheckNotes,
  candidateKey,
  compareCandidatePlans,
  planDayStats,
  planHighlights,
  planMix,
  planPaceLabel,
  planStops,
  planTotalActiveMinutes,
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

test('planTotalActiveMinutes sums positive day spans from HH:MM bounds', () => {
  const plan = candidate('hours', [
    {
      dayNumber: 1,
      activities: [
        { ...activity('P1', '08:00'), endTime: '09:30' },
        { ...activity('P2', '10:00'), endTime: '17:30' },
      ],
    },
    {
      dayNumber: 2,
      activities: [
        { ...activity('P3', '09:00'), endTime: '12:15' },
      ],
    },
  ]).plan
  assert.equal(planTotalActiveMinutes(plan), (17 * 60 + 30 - 8 * 60) + (12 * 60 + 15 - 9 * 60))
})

test('assignPlanPersonas orders equal-stop plans by active hours and assigns 1/2/3+ personas', () => {
  const makeTimed = (id, title, start, end, stopCount = 2) => {
    const acts = [
      { ...activity('P1', start, 'sightseeing'), endTime: '10:00' },
      { ...activity('P2', '11:00', 'sightseeing'), endTime: end },
    ]
    if (stopCount >= 3) {
      acts.push({ ...activity('P3', '19:00', 'dining'), endTime: end })
    }
    return {
      planId: id,
      status: 'UNVERIFIED',
      plan: { planId: id, destinationId: 'H', title, days: [{ dayNumber: 1, activities: acts }] },
    }
  }

  // 1 entry falls back to plan.title when present, or pace persona when empty
  const [singleNamed] = compareCandidatePlans([makeTimed('s1', 'Hue Classic', '08:00', '14:00')], placesById)
  assert.equal(singleNamed.personaTitle, 'Hue Classic')
  assert.match(singleNamed.bestForLine, /Best for a relaxed trip/)

  const [singleUntitled] = compareCandidatePlans([makeTimed('s2', '', '08:00', '14:00')], placesById)
  assert.equal(singleUntitled.personaTitle, 'Relaxed Explorer')

  // 2 entries with equal stops sorted by active minutes
  const longerTwo = makeTimed('l2', 'Long', '08:00', '20:00')
  const shorterTwo = makeTimed('s2', 'Short', '09:00', '15:00')
  const twoEntries = compareCandidatePlans([longerTwo, shorterTwo], placesById)
  assert.equal(twoEntries[0].personaTitle, 'Full Experience')
  assert.equal(twoEntries[0].bestForLine, 'Best for seeing more · Covers more ground')
  assert.equal(twoEntries[1].personaTitle, 'Relaxed Explorer')
  assert.equal(twoEntries[1].bestForLine, 'Best for a relaxed trip · Lighter daily schedule')

  // 3+ entries with equal stops sorted by active minutes
  const pMid = makeTimed('mid', 'Mid', '08:30', '16:30')
  const pLong = makeTimed('long', 'Long', '08:00', '20:00')
  const pShort = makeTimed('short', 'Short', '09:00', '14:00')
  const pExtra = makeTimed('extra', 'Extra', '07:30', '21:00')
  const fourEntries = compareCandidatePlans([pMid, pLong, pShort, pExtra], placesById)
  assert.equal(fourEntries[2].personaTitle, 'Relaxed Explorer')
  assert.equal(fourEntries[2].bestForLine, 'Best for a relaxed trip · Lighter daily hours')
  assert.equal(fourEntries[0].personaTitle, 'Balanced Highlights')
  assert.equal(fourEntries[0].bestForLine, 'Best overall balance · Mixes key sights and easy pacing')
  assert.equal(fourEntries[1].personaTitle, 'Full Experience')
  assert.equal(fourEntries[1].bestForLine, 'Best for seeing more · Longer sightseeing day')
  assert.equal(fourEntries[3].personaTitle, 'Curated Experience')

  assert.equal(assignPlanPersonas([]).length, 0)
})

test('planHighlights prioritizes uniqueNames, then sightseeing stops, then other named stops', () => {
  const entry = {
    uniqueNames: ['Unique Pagoda', 'Unique Pagoda'],
    routes: [
      {
        dayNumber: 1,
        stops: [
          { name: 'Unnamed stop', type: 'sightseeing' },
          { name: 'Bún bò Huế', type: 'dining' },
          { name: 'Imperial Citadel', type: 'sightseeing' },
          { name: 'Unique Pagoda', type: 'attraction' },
          { name: 'Perfume River', type: 'attraction' },
        ],
      },
    ],
  }
  assert.deepEqual(planHighlights(entry, 3), [
    'Unique Pagoda',
    'Imperial Citadel',
    'Perfume River',
  ])

  const withMealFallback = {
    uniqueNames: [],
    routes: [
      {
        dayNumber: 1,
        stops: [
          { name: 'Bún bò Huế', type: 'dining' },
          { name: 'Imperial Citadel', type: 'sightseeing' },
        ],
      },
    ],
  }
  assert.deepEqual(planHighlights(withMealFallback, 3), ['Imperial Citadel', 'Bún bò Huế'])

  const [compared] = compareCandidatePlans([candidateA], placesById)
  assert.deepEqual(compared.highlights, ['Place 1', 'Place 3', 'Place 4'])
})

test('buildCalmCheckNotes emits calm human notes without raw uppercase status codes', () => {
  const busyEntry = {
    dayStats: [{ dayNumber: 2, count: 5, firstStart: '08:00', lastEnd: '19:00' }],
  }
  const warnCand = {
    evaluation: {
      components: {
        schedule: { status: 'UNVERIFIED' },
        cost: { known_total: 200000, missing_costs: ['transport'], total_cost: null },
        routing: {
          routes: [
            { status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' },
            { status: 'UNVERIFIED', evidenceStatus: 'UNVERIFIED' },
          ],
        },
      },
    },
  }
  const notes = buildCalmCheckNotes(busyEntry, warnCand)
  assert.equal(notes.length, 4)
  assert.deepEqual(notes[0], {
    title: 'Busy day',
    detail: 'Day 2 has 5 activities. Remove one after choosing if you prefer a slower pace.',
    tone: 'warn',
  })
  assert.equal(notes[1].title, 'Limited flexibility')
  assert.equal(notes[1].tone, 'neutral')
  assert.equal(notes[2].title, 'Needs review')
  assert.match(notes[2].detail, /prices are unverified/)
  assert.equal(notes[3].title, 'Needs review')
  assert.match(notes[3].detail, /^Route: 1\/2 legs verified/)

  const failCand = {
    evaluation: {
      components: {
        schedule: { status: 'INFEASIBLE' },
        cost: { known_total: 400000, missing_costs: [], total_cost: 400000 },
        routing: { routes: [{ status: 'ROUTE_AVAILABLE', evidenceStatus: 'VERIFIED' }] },
      },
    },
  }
  const failNotes = buildCalmCheckNotes({ dayStats: [{ dayNumber: 1, count: 3 }] }, failCand)
  assert.equal(failNotes.length, 2)
  assert.equal(failNotes[0].tone, 'danger')
  assert.equal(failNotes[0].title, 'Limited flexibility')
  assert.deepEqual(failNotes[1], {
    title: 'Route verified',
    detail: 'Route: 1/1 legs verified.',
    tone: 'ok',
  })

  for (const note of [...notes, ...failNotes]) {
    assert.doesNotMatch(`${note.title} ${note.detail}`, /\b(FEASIBLE|INFEASIBLE|UNVERIFIED|FAIL|PASS)\b/)
  }
})

test('buildCalmCheckNotes says when a complete total uses estimated prices', () => {
  const estimated = {
    evaluation: {
      components: {
        schedule: { status: 'FEASIBLE' },
        cost: { known_total: 3000000, missing_costs: [], total_cost: 3000000, estimated: true },
      },
    },
  }
  const verified = structuredClone(estimated)
  verified.evaluation.components.cost.estimated = false
  const titles = (candidate) => buildCalmCheckNotes({ dayStats: [] }, candidate).map((note) => note.title)
  assert.ok(titles(estimated).includes('Estimated prices'))
  assert.ok(!titles(verified).includes('Estimated prices'))
  const details = buildCalmCheckNotes({ dayStats: [] }, estimated).map((note) => note.detail).join(' ')
  assert.ok(!details.includes('left out of known costs'))
})

// TPVA-94: labels follow the pace the traveller chose and the plan's real numbers.
function paced(id, sightsPerDay, { end = '17:00', cost = null, extraPlace = null } = {}) {
  const ids = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6'].slice(0, sightsPerDay)
  if (extraPlace) ids[ids.length - 1] = extraPlace
  const activities = ids.map((placeId, i) => ({
    ...activity(placeId, `${String(8 + i).padStart(2, '0')}:00`),
    endTime: i === ids.length - 1 ? end : `${String(8 + i).padStart(2, '0')}:45`,
  }))
  const result = candidate(id, [{ dayNumber: 1, activities }])
  if (cost != null) {
    result.evaluation = { components: { cost: { known_total: cost, total_cost: cost, missing_costs: [] } } }
  }
  return result
}

test('selectedPaceFromRequest reads the form note; no note means Balanced', async () => {
  const { selectedPaceFromRequest } = await import('./planComparison.js')
  assert.equal(selectedPaceFromRequest(null), null)
  assert.equal(selectedPaceFromRequest({ additionalRequirements: 'Trip pace: Relaxed (4 distinct...).' }), 'relaxed')
  assert.equal(selectedPaceFromRequest({ additionalRequirements: 'Trip pace: Packed.\nNo spicy food.' }), 'packed')
  assert.equal(selectedPaceFromRequest({ additionalRequirements: 'Vegetarian meals' }), 'balanced')
  assert.equal(selectedPaceFromRequest({ preferences: { pace: 'Relaxed' } }), 'relaxed')
})

test('planPaceLabel keeps the chosen pace inside its range and uses the form ranges outside it', () => {
  const four = paced('four', 4).plan
  const five = paced('five', 5).plan
  const three = paced('three', 3).plan
  const six = paced('six', 6).plan
  // Balanced is 4-5 sights a day on the form: both ends stay Balanced.
  assert.equal(planPaceLabel(four, 'balanced'), 'Balanced pace')
  assert.equal(planPaceLabel(five, 'balanced'), 'Balanced pace')
  assert.equal(planPaceLabel(three, 'balanced'), 'Relaxed pace')
  assert.equal(planPaceLabel(six, 'balanced'), 'Packed pace')
  // Relaxed is 4 sights a day; Packed 5-6.
  assert.equal(planPaceLabel(four, 'relaxed'), 'Relaxed pace')
  assert.equal(planPaceLabel(five, 'packed'), 'Packed pace')
  assert.equal(planPaceLabel(four, 'packed'), 'Balanced pace')
  // Without a chosen pace the older thresholds are unchanged.
  assert.equal(planPaceLabel(five), 'Packed pace')
})

test('Balanced choice: same-pace plans are not called Relaxed/Full; names come from real differences', () => {
  const request = { additionalRequirements: '' }
  const cheap = paced('cheap', 4, { end: '16:00', cost: 1500000 })
  const dear = paced('dear', 5, { end: '19:00', cost: 2400000, extraPlace: 'P6' })
  const entries = compareCandidatePlans([cheap, dear], placesById, request)

  assert.deepEqual(entries.map((e) => e.paceLabel), ['Balanced pace', 'Balanced pace'])
  assert.deepEqual(entries.map((e) => e.paceMatchesSelection), [true, true])
  assert.equal(entries[0].personaTitle, 'Balanced Highlights · Lowest cost')
  assert.equal(entries[1].personaTitle, 'Balanced Highlights · With Place 6')
  assert.match(entries[0].bestForLine, /^Matches your Balanced pace · Lowest known cost of these plans \(1,500,000 VND\)$/)
  assert.match(entries[1].bestForLine, /^Matches your Balanced pace · Only option with Place 6$/)
  for (const entry of entries) {
    assert.doesNotMatch(entry.personaTitle, /Relaxed Explorer|Full Experience/)
  }
})

test('a plan outside the chosen pace says so with its real numbers', () => {
  const request = { additionalRequirements: '' }
  const light = paced('light', 2, { end: '12:00' })
  const normal = paced('normal', 4)
  const entries = compareCandidatePlans([light, normal], placesById, request)
  assert.equal(entries[0].paceLabel, 'Relaxed pace')
  assert.equal(entries[0].paceMatchesSelection, false)
  assert.equal(entries[0].personaTitle, 'Relaxed Explorer')
  assert.equal(entries[0].bestForLine, 'Lighter than the Balanced pace you chose · 2 sights a day, ~4h out a day')
  assert.equal(entries[1].personaTitle, 'Balanced Highlights')
  assert.equal(entries[1].paceMatchesSelection, true)
})

test('same-pace plans with no difference in cost, stops or hours fall back to the option number', () => {
  const request = { additionalRequirements: 'Trip pace: Relaxed.' }
  const entries = compareCandidatePlans([paced('x', 4), paced('y', 4)], placesById, request)
  assert.deepEqual(entries.map((e) => e.personaTitle),
    ['Relaxed Explorer · Option 1', 'Relaxed Explorer · Option 2'])
})

test('a single plan keeps its own title when the pace is known', () => {
  const [entry] = compareCandidatePlans([paced('Hue Classic', 4)], placesById, { additionalRequirements: '' })
  assert.equal(entry.personaTitle, 'Hue Classic')
  assert.match(entry.bestForLine, /^Matches your Balanced pace/)
})