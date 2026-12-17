import assert from 'node:assert/strict'
import test from 'node:test'
import {
  formatMissingCostItem,
  formatMissingCostList,
  getPlanEstimate,
  getTripChecklistItems,
} from './tripEstimate.js'

test('projected subtotal is the estimate and known partial costs are not added twice', () => {
  const plan = {
    evaluation: {
      components: {
        cost: {
          known_total: 100000,
          missing_costs: ['transport', 'accommodation'],
          budget: null,
          projection: {
            subtotalVnd: 3050476,
            totalVnd: null,
            uncovered: ['activities'],
            items: [
              { category: 'accommodation', amountVnd: 1190476 },
              { category: 'transport', amountVnd: 1000000 },
              { category: 'dining', name: 'Lunch', amountVnd: 360000 },
              { category: 'dining', name: 'Dinner', amountVnd: 400000 },
            ],
          },
        },
      },
    },
  }

  const estimate = getPlanEstimate(plan)
  assert.equal(estimate.estimatedTotal, 3050476)
  assert.equal(estimate.stay, 1190476)
  assert.equal(estimate.transport, 1000000)
  assert.equal(estimate.dining, 760000)
  assert.equal(estimate.diningLabel, 'Dining estimates')
  assert.equal(estimate.diningItems.length, 2)
  assert.equal(estimate.knownTotal, 100000)
  assert.equal(estimate.knownLabel, 'Known costs · partial')
  assert.deepEqual(estimate.missingCombined, ['activities'])
  assert.equal(estimate.complete, false)
  assert.equal(estimate.budget, null)
})

test('estimated hotel and transport items are included when absent from projection items', () => {
  const plan = {
    days: [],
    evaluation: {
      components: {
        cost: {
          known_total: 3380952,
          missing_costs: [],
          breakdown: { accommodation: 2380952, transport: 1000000 },
          projection: {
            subtotalVnd: 3380952,
            totalVnd: 3380952,
            uncovered: [],
            items: [],
          },
          estimatedItems: [
            {
              category: 'accommodation',
              hotelId: 'hotel-1',
              name: 'Selected Hotel',
              amountVnd: 2380952,
            },
            {
              category: 'transport',
              referenceId: 'transport-1',
              name: 'Coach',
              amountVnd: 1000000,
            },
          ],
        },
      },
    },
  }

  const estimate = getPlanEstimate(plan)
  assert.equal(estimate.stay, 2380952)
  assert.equal(estimate.transport, 1000000)
  assert.equal(estimate.estimatedTotal, 3380952)
  assert.equal(estimate.complete, true)
})

test('stay estimate multiplies nightly price by rooms and nights', () => {
  const estimate = getPlanEstimate({
    evaluation: {
      components: {
        cost: {
          known_total: 3000000,
          missing_costs: [],
          projection: {
            subtotalVnd: 3000000,
            totalVnd: 3000000,
            uncovered: [],
            items: [],
          },
          pricedItems: [{
            category: 'accommodation',
            unitPriceVnd: 500000,
            rooms: 2,
            nights: 3,
            amountVnd: 500000,
          }],
        },
      },
    },
  })

  assert.equal(estimate.stay, 3000000)
  assert.equal(estimate.estimatedTotal, 3000000)
})

test('missing costs stay null or excluded instead of becoming zero', () => {
  const plan = {
    evaluation: {
      components: {
        cost: {
          known_total: 500000,
          missing_costs: ['accommodation', 'dining'],
          total_cost: null,
        },
      },
    },
  }

  const estimate = getPlanEstimate(plan)
  assert.equal(estimate.estimatedTotal, null)
  assert.equal(estimate.stay, null)
  assert.equal(estimate.transport, null)
  assert.equal(estimate.dining, null)
  assert.equal(estimate.diningLabel, 'Dining')
  assert.equal(estimate.knownTotal, 500000)
  assert.equal(estimate.knownLabel, 'Known costs · partial')
  assert.deepEqual(estimate.missingCombined, ['accommodation', 'dining'])
})

test('missing cost labels resolve categories and activity names without internal ids', () => {
  assert.equal(formatMissingCostItem('accommodation'), 'Stay')
  assert.equal(formatMissingCostItem('transport[1]', () => null), 'Transport #2')
  assert.equal(
    formatMissingCostItem('act-001', (id) => (id === 'act-001' ? 'Bún bò mệ Kéo' : id)),
    'Bún bò mệ Kéo'
  )
  assert.equal(formatMissingCostItem('ATTR_UNKNOWN', () => null), 'An activity')
  assert.equal(formatMissingCostItem(null), null)
  assert.deepEqual(
    formatMissingCostList(['accommodation', 'ATTR_1', 'ATTR_2', 'ATTR_3'], () => null),
    ['Stay', '3 activities']
  )
  assert.deepEqual(formatMissingCostList(['ATTR_1'], () => null), ['1 activity'])
  assert.deepEqual(
    formatMissingCostList(
      ['act-1', 'act-2', 'act-1', 'dining'],
      (id) => (id === 'act-1' ? 'Chùa Thiên Mụ' : null)
    ),
    ['Chùa Thiên Mụ', 'Dining', '1 activity']
  )
})

test('checklist items follow the available stay, transport, and activity data', () => {
  assert.deepEqual(getTripChecklistItems(null), [])
  assert.deepEqual(getTripChecklistItems({ days: [] }), [])

  const stayOnly = {
    days: [{ activities: [{ activityId: 'a1' }] }],
    evaluation: {
      components: {
        cost: {
          projection: {
            items: [{ category: 'accommodation', amountVnd: 500000 }],
          },
        },
      },
    },
  }
  assert.deepEqual(
    getTripChecklistItems(stayOnly).map((item) => item.key),
    ['room-transport-prices', 'opening-hours']
  )
  assert.equal(getTripChecklistItems(stayOnly)[0].title, 'Confirm room price and availability')

  const transportOnly = {
    days: [{ activities: [{ activityId: 'a1' }, { activityId: 'a2' }] }],
    evaluation: {
      components: {
        cost: {
          projection: {
            items: [{ category: 'transport', amountVnd: 300000 }],
          },
        },
      },
    },
  }
  const transportItems = getTripChecklistItems(transportOnly)
  assert.deepEqual(
    transportItems.map((item) => item.key),
    ['room-transport-prices', 'opening-hours', 'travel-times']
  )
  assert.equal(transportItems[0].title, 'Confirm transport prices')
})

import { fmtMoney, roundVnd100k } from '../utils/money.js'

test('roundVnd100k rounds >= 50,000 up to 100,000 and < 50,000 down to 00,000', () => {
  assert.equal(roundVnd100k(4180952), 4200000)
  assert.equal(roundVnd100k(2380952), 2400000)
  assert.equal(roundVnd100k(1190476), 1200000)
  assert.equal(roundVnd100k(2350000), 2400000)
  assert.equal(roundVnd100k(2349999), 2300000)
  assert.equal(roundVnd100k(50000), 100000)
  assert.equal(roundVnd100k(49999), 0)
  assert.equal(roundVnd100k(0), 0)
  assert.equal(roundVnd100k(null), null)
  assert.equal(fmtMoney(4180952), '4,200,000 VND')
  assert.equal(fmtMoney(2340000), '2,300,000 VND')
  assert.equal(fmtMoney(null), 'Unverified')
  // 0 VND, also a small price rounded down to 0, reads Free.
  assert.equal(fmtMoney(0), 'Free')
  assert.equal(fmtMoney(30000), 'Free')
})

test('minimum estimate flag and uncounted local transport come from the backend (TPVA-95)', () => {
  const plan = {
    evaluation: {
      components: {
        cost: {
          known_total: 2000000,
          missing_costs: [],
          minimumEstimate: true,
          minimumEstimateReasons: [
            { code: 'CHEAPEST_FARE', message: 'Transport uses the cheapest matching fare in the dataset.' },
            { code: 'LOCAL_TRANSPORT_NOT_INCLUDED', message: 'Local transport in the destination is not included.' },
          ],
          uncountedCosts: [
            { category: 'localTransport', name: 'Local transport in the destination', amountVnd: null },
          ],
        },
      },
    },
  }

  const estimate = getPlanEstimate(plan)
  assert.equal(estimate.minimumEstimate, true)
  assert.equal(estimate.minimumEstimateReasons.length, 2)
  assert.deepEqual(estimate.uncounted, ['Local transport in the destination'])
  // Not counted is not the same as missing: the known total is still complete.
  assert.equal(estimate.complete, true)
  assert.equal(estimate.estimatedTotal, 2000000)
})

test('older cost results without the new fields are not called a minimum', () => {
  const estimate = getPlanEstimate({ evaluation: { components: { cost: { known_total: 1, missing_costs: [] } } } })
  assert.equal(estimate.minimumEstimate, false)
  assert.deepEqual(estimate.uncounted, [])
})
