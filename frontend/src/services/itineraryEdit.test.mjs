import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applyStopChange,
  buildStopKey,
  getAlternativeRouteDistance,
  getValidAlternatives,
  isCuratedPlace,
  isNoisyPlace,
  isPlaceOpenAt,
  toCanonicalCandidatePlan,
} from './itineraryEdit.js'

function makePlan() {
  return {
    planId: 'plan-hue-edit',
    destinationId: 'H',
    days: [
      {
        dayNumber: 1,
        date: '2026-12-19',
        travelLegs: [null, { durationMin: 10 }],
        activities: [
          {
            activityId: 'A1',
            placeId: 'ATTR_H_03',
            type: 'sightseeing',
            startTime: '08:00',
            endTime: '10:00',
            estimatedCostVnd: 200000,
            costStatus: 'KNOWN',
            reason: 'original stop',
          },
          {
            activityId: 'A2',
            placeId: 'REST_H_02',
            type: 'dining',
            startTime: '12:00',
            endTime: '13:00',
            estimatedCostVnd: 50000,
            costStatus: 'UNVERIFIED',
            reason: 'original lunch',
          },
        ],
      },
      {
        dayNumber: 2,
        date: '2026-12-20',
        travelLegs: [null],
        activities: [
          {
            activityId: 'A3',
            placeId: 'ATTR_H_01',
            type: 'sightseeing',
            startTime: '09:00',
            endTime: '11:00',
            estimatedCostVnd: 150000,
            costStatus: 'UNVERIFIED',
          },
        ],
      },
    ],
  }
}

const CATALOG = [
  { id: 'ATTR_H_03', name: 'Đại Nội', type: 'sightseeing', destinationId: 'H', openingHours: '07:00 - 17:30', priceVnd: 200000, costStatus: 'KNOWN' },
  { id: 'ATTR_H_04', name: 'Bến Xưa Vỹ Dạ', type: 'sightseeing', destinationId: 'H', openingHours: 'tự do', priceVnd: 0, costStatus: 'KNOWN' },
  { id: 'ATTR_H_05', name: 'chợ Đông Ba', type: 'sightseeing', destinationId: 'H', openingHours: '07:00 - 19:00', priceVnd: 0, costStatus: 'KNOWN' },
  { id: 'ATTR_H_06', name: 'làng nón Tây Hồ', type: 'sightseeing', destinationId: 'H', openingHours: '09:00 - 11:00', priceVnd: 0, costStatus: 'KNOWN' },
  { id: 'ATTR_H_01', name: 'lăng Khải Định', type: 'sightseeing', destinationId: 'H', openingHours: '07:00 - 17:30', priceVnd: 150000, costStatus: 'KNOWN' },
  { id: 'REST_H_02', name: 'Huyền Anh', type: 'dining', destinationId: 'H', priceVnd: null, priceDisplay: '35.000 VND', costStatus: 'NO_DATA' },
  { id: 'REST_H_05', name: 'Bún bò mệ Kéo', type: 'dining', destinationId: 'H', openingHours: '06:00 - 10:00', priceVnd: null, priceDisplay: '20.000 VND', costStatus: 'NO_DATA' },
  { id: 'ATTR_X_01', name: 'Place in another city', type: 'sightseeing', destinationId: 'X', priceVnd: 0, costStatus: 'KNOWN' },
]

test('isPlaceOpenAt reads time ranges and treats flexible hours as open', () => {
  assert.equal(isPlaceOpenAt({ openingHours: '07:00 - 17:30' }, '08:00'), true)
  assert.equal(isPlaceOpenAt({ openingHours: '07:00 - 17:30' }, '18:00'), false)
  assert.equal(isPlaceOpenAt({ openingHours: '24/7' }, '03:00'), true)
  assert.equal(isPlaceOpenAt({ openingHours: null }, '03:00'), true)
  assert.equal(isPlaceOpenAt({ openingHours: '22:00 - 02:00' }, '01:00'), true)
  assert.equal(isPlaceOpenAt({ openingHours: '22:00 - 02:00' }, '12:00'), false)
})

test('alternative route distance measures the closest itinerary stop and excludes non-OTM places', () => {
  const plan = {
    destinationId: 'H',
    days: [{ activities: [{ placeId: 'ATTR_H_03', name: 'Đại Nội' }] }],
  }
  const alternative = {
    id: 'OTM_H_5',
    latitude: 16.4637,
    longitude: 107.5909,
  }
  const distance = getAlternativeRouteDistance(plan, new Map(), alternative)

  assert.ok(distance)
  assert.ok(distance.distanceKm > 0)
  assert.equal(distance.referenceName, 'Đại Nội')
  assert.equal(
    getAlternativeRouteDistance(plan, new Map(), { id: 'ATTR_H_04' }),
    null
  )
})

test('valid alternatives keep the same type and destination, skip used and closed places', () => {
  const plan = makePlan()
  const ids = getValidAlternatives(plan, 1, 'A1', CATALOG).map((place) => place.id).sort()
  assert.deepEqual(ids, ['ATTR_H_04', 'ATTR_H_05'])
})

test('noisy OSM POIs are filtered out and curated/rich places sort ahead of OTM entries', () => {
  const plan = makePlan()
  const noisyAndMixedCatalog = [
    ...CATALOG,
    { id: 'OTM_H_1', name: 'Gate closed', type: 'sightseeing', destinationId: 'H' },
    { id: 'OTM_H_2', name: 'Road ends?', type: 'sightseeing', destinationId: 'H' },
    { id: 'OTM_H_3', name: 'Old Hotel!!', type: 'sightseeing', destinationId: 'H' },
    { id: 'OTM_H_4', name: '10 May 1969 Battle for Hamburger Hill', type: 'sightseeing', destinationId: 'H' },
    { id: 'OTM_H_5', name: 'A Clean Bridge Viewpoint', type: 'sightseeing', destinationId: 'H' },
    { id: 'OTM_H_6', name: 'B Rich OTM Pagoda', type: 'sightseeing', destinationId: 'H', openingHours: '06:00 - 18:00', images: [{ url: '/x.jpg' }] },
  ]
  const alts = getValidAlternatives(plan, 1, 'A1', noisyAndMixedCatalog)
  const ids = alts.map((p) => p.id)

  assert.equal(isNoisyPlace({ name: 'Gate closed' }), true)
  assert.equal(isNoisyPlace({ name: 'An Dinh Palace' }), false)
  assert.equal(isCuratedPlace({ id: 'ATTR_H_04' }), true)
  assert.equal(isCuratedPlace({ id: 'OTM_H_5' }), false)
  assert.equal(isCuratedPlace({ id: 'OTM_H_7', routeDistanceKm: 1.9 }), true)
  assert.equal(isCuratedPlace({ id: 'OTM_H_8', routeDistanceKm: 2 }), true)
  assert.equal(isCuratedPlace({ id: 'OTM_H_9', routeDistanceKm: 4 }), true)
  assert.equal(isCuratedPlace({ id: 'OTM_H_10', routeDistanceKm: 4.1 }), false)

  assert.equal(ids.includes('OTM_H_1'), false)
  assert.equal(ids.includes('OTM_H_2'), false)
  assert.equal(ids.includes('OTM_H_3'), false)
  assert.equal(ids.includes('OTM_H_4'), false)

  // Curated ATTR_H_* entries appear before OTM_* entries, and richer OTM_H_6 beats bare OTM_H_5.
  assert.ok(ids.indexOf('ATTR_H_04') < ids.indexOf('OTM_H_6'))
  assert.ok(ids.indexOf('ATTR_H_05') < ids.indexOf('OTM_H_6'))
  assert.ok(ids.indexOf('OTM_H_6') < ids.indexOf('OTM_H_5'))
})

test('a stop with no open alternative returns an empty list', () => {
  const plan = makePlan()
  assert.deepEqual(getValidAlternatives(plan, 1, 'A2', CATALOG), [])
})

test('changing one stop updates only that activity and leaves other days untouched', () => {
  const plan = makePlan()
  const snapshot = JSON.parse(JSON.stringify(plan))
  const alternative = CATALOG.find((place) => place.id === 'ATTR_H_04')

  const result = applyStopChange(plan, 1, 'A1', alternative)

  assert.equal(result.ok, true)
  assert.equal(result.plan.days.length, 2)
  assert.equal(result.plan.days[0].activities[0].placeId, 'ATTR_H_04')
  assert.equal(result.plan.days[0].activities[0].name, 'Bến Xưa Vỹ Dạ')

  // The other activity in the edited day is untouched.
  assert.equal(result.plan.days[0].activities[1], plan.days[0].activities[1])
  // Day 2 is exactly the same object reference, so nothing outside the edit scope moved.
  assert.equal(result.plan.days[1], plan.days[1])
  assert.deepEqual(result.plan.days[1], snapshot.days[1])

  // The source plan is not mutated.
  assert.deepEqual(plan, snapshot)
})

test('TPVA-122: editing stop #3 preserves position #3, stopKey, coords, and syncs travelLegs', () => {
  const fourStopPlan = {
    planId: 'plan-four-stops',
    title: 'Four Stops Day',
    destinationId: 'H',
    missingData: [],
    assumptions: [],
    days: [
      {
        dayNumber: 1,
        date: '2026-12-19',
        activities: [
          { activityId: 'S1', placeId: 'P1', type: 'sightseeing', startTime: '08:00', endTime: '09:30', estimatedCostVnd: 0, costStatus: 'KNOWN', reason: 'Stop 1' },
          { activityId: 'S2', placeId: 'P2', type: 'dining', startTime: '10:00', endTime: '11:00', estimatedCostVnd: 50000, costStatus: 'KNOWN', reason: 'Stop 2' },
          { activityId: 'DUP', placeId: 'P3', type: 'sightseeing', startTime: '11:30', endTime: '13:00', estimatedCostVnd: 100000, costStatus: 'KNOWN', reason: 'Stop 3' },
          { activityId: 'S4', placeId: 'P4', type: 'sightseeing', startTime: '14:00', endTime: '15:30', estimatedCostVnd: 0, costStatus: 'KNOWN', reason: 'Stop 4' },
        ],
        travelLegs: [
          { fromPlaceId: 'P1', toPlaceId: 'P2', durationMin: 10, distanceKm: 1.5 },
          { fromPlaceId: 'P2', toPlaceId: 'P3', durationMin: 12, distanceKm: 2.0 },
          { fromPlaceId: 'P3', toPlaceId: 'P4', durationMin: 15, distanceKm: 2.5 },
        ],
      },
      {
        dayNumber: 2,
        date: '2026-12-20',
        activities: [
          { activityId: 'DUP', placeId: 'P9', type: 'sightseeing', startTime: '09:00', endTime: '11:00', estimatedCostVnd: 0, costStatus: 'KNOWN', reason: 'Day 2 same activityId' },
        ],
        travelLegs: [],
      },
    ],
  }

  const alt = {
    id: 'ATTR_H_99',
    name: 'Thien Mu Pagoda',
    type: 'sightseeing',
    destinationId: 'H',
    priceVnd: 0,
    costStatus: 'KNOWN',
    latitude: 16.4534,
    longitude: 107.5454,
  }

  const beforeKey = buildStopKey(1, 3)
  const result = applyStopChange(fourStopPlan, 1, 'DUP', alt, { stopIndex: 3 })
  assert.equal(result.ok, true)
  assert.equal(result.stopIndex, 3)
  assert.equal(buildStopKey(1, result.stopIndex), beforeKey)
  assert.equal(result.plan.days[0].activities[2].placeId, 'ATTR_H_99')
  assert.equal(result.plan.days[0].activities[2].lat, 16.4534)
  assert.equal(result.plan.days[0].activities[2].lng, 107.5454)
  assert.deepEqual(
    result.plan.days[0].activities.map((a) => a.placeId),
    ['P1', 'P2', 'ATTR_H_99', 'P4']
  )
  assert.deepEqual(
    result.plan.days[0].travelLegs.map((l) => [l.fromPlaceId, l.toPlaceId]),
    [
      ['P1', 'P2'],
      ['P2', 'ATTR_H_99'],
      ['ATTR_H_99', 'P4'],
    ]
  )
  assert.equal(result.plan.days[0].travelLegs[0].durationMin, 10)
  assert.equal(result.plan.days[0].travelLegs[1].durationMin, null)

  const canonical = toCanonicalCandidatePlan({ ...result.plan, status: 'FEASIBLE', savedTripId: 't-1', evaluation: {} })
  assert.equal('status' in canonical, false)
  assert.equal('savedTripId' in canonical, false)
  assert.equal('lat' in canonical.days[0].activities[2], false)
  assert.equal(canonical.days[0].activities[2].placeId, 'ATTR_H_99')
})

test('invalid changes are rejected and the itinerary is left unchanged', () => {
  const plan = makePlan()
  const snapshot = JSON.parse(JSON.stringify(plan))

  const wrongType = applyStopChange(plan, 1, 'A1', CATALOG.find((p) => p.id === 'REST_H_05'))
  assert.equal(wrongType.ok, false)
  assert.match(wrongType.error, /valid replacement/i)

  const alreadyUsed = applyStopChange(plan, 1, 'A1', CATALOG.find((p) => p.id === 'ATTR_H_01'))
  assert.equal(alreadyUsed.ok, false)
  assert.match(alreadyUsed.error, /already in your itinerary/i)

  const wrongCity = applyStopChange(plan, 1, 'A1', CATALOG.find((p) => p.id === 'ATTR_X_01'))
  assert.equal(wrongCity.ok, false)
  assert.match(wrongCity.error, /destination/i)

  const noChoice = applyStopChange(plan, 1, 'A1', null)
  assert.equal(noChoice.ok, false)

  const missingStop = applyStopChange(plan, 1, 'NOPE', CATALOG[1])
  assert.equal(missingStop.ok, false)
  assert.match(missingStop.error, /not found/i)

  assert.deepEqual(plan, snapshot)
})
