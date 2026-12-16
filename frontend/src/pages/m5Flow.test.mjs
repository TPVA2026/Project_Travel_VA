import test from 'node:test'
import assert from 'node:assert/strict'
import { JSDOM, VirtualConsole } from 'jsdom'
import { build } from 'esbuild'
import { mkdtemp, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import React, { act } from 'react'

async function loadBundledModule(entryPath) {
  const outDir = await mkdtemp(join(fileURLToPath(new URL('.', import.meta.url)), '.m5-bundle-'))
  const outfile = join(outDir, 'bundle.mjs')
  try {
    await build({
      entryPoints: [fileURLToPath(new URL(entryPath, import.meta.url))],
      bundle: true,
      format: 'esm',
      platform: 'browser',
      jsx: 'automatic',
      define: { 'import.meta.env': '{}' },
      loader: { '.png': 'dataurl', '.jpg': 'dataurl', '.webp': 'dataurl' },
      outfile,
      external: ['react', 'react-dom', 'react-router-dom', 'react/jsx-runtime', 'leaflet'],
      logLevel: 'silent',
    })
    return { mod: await import(pathToFileURL(outfile).href), outDir }
  } catch (err) {
    await rm(outDir, { recursive: true, force: true })
    throw err
  }
}

function setupDom(url = 'http://localhost/') {
  const virtualConsole = new VirtualConsole()
  const dom = new JSDOM('<div id="root"></div>', { url, virtualConsole })
  globalThis.window = dom.window
  globalThis.document = dom.window.document
  Object.defineProperty(globalThis, 'navigator', {
    value: dom.window.navigator,
    configurable: true,
    writable: true,
  })
  globalThis.localStorage = dom.window.localStorage
  globalThis.sessionStorage = dom.window.sessionStorage
  globalThis.HTMLElement = dom.window.HTMLElement
  globalThis.Node = dom.window.Node
  globalThis.Event = dom.window.Event
  globalThis.CustomEvent = dom.window.CustomEvent
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  dom.window.scrollIntoView = () => {}
  if (dom.window.HTMLElement) {
    dom.window.HTMLElement.prototype.scrollIntoView = () => {}
  }
  return dom
}

test('TPVA-120: MyTripsPage excludes drafts and shows only Open itinerary + Delete', async () => {
  const dom = setupDom('http://localhost/my-trips')
  dom.window.localStorage.setItem(
    'tpva_local_trips',
    JSON.stringify([
      {
        id: 'draft-1',
        title: 'Unsaved Hue Draft',
        destination: 'Huế',
        pipeline: { candidates: [{ planId: 'c1', plan: { planId: 'c1', destinationId: 'H', days: [] } }] },
        selectedPlan: null,
        updatedAt: '2026-12-13T10:00:00Z',
      },
      {
        id: 'saved-1',
        title: 'Hue Heritage Trip',
        destination: 'Huế',
        selectedPlan: {
          id: 'c2',
          planId: 'c2',
          title: 'Heritage Hue',
          destinationId: 'H',
          days: [{ dayNumber: 1, activities: [] }],
        },
        updatedAt: '2026-12-13T11:00:00Z',
      },
    ])
  )

  const [{ createRoot }, { MemoryRouter }, authLoaded, loaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../auth/AuthContext.jsx'),
    loadBundledModule('./MyTripsPage.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(
            MemoryRouter,
            { initialEntries: ['/my-trips'] },
            React.createElement(loaded.mod.default)
          )
        )
      )
    })

    const text = dom.window.document.body.textContent
    assert.ok(text.includes('Hue Heritage Trip'))
    assert.equal(text.includes('Unsaved Hue Draft'), false)
    assert.equal(text.includes('Compare options'), false)
    assert.equal(text.includes('Trip draft'), false)

    const actionButtons = [...dom.window.document.querySelectorAll('.my-trip-action-btn')].map((b) =>
      b.textContent.trim()
    )
    assert.deepEqual(actionButtons, ['Open itinerary', 'Delete'])

    const returnLink = dom.window.document.querySelector('.current-trip-bar-link')
    assert.ok(returnLink)
    assert.ok(returnLink.textContent.includes('Back to your current trip'))
    assert.equal(returnLink.getAttribute('href'), '/')

    dom.window.sessionStorage.setItem('tpva-ai-plan', JSON.stringify({ plans: [] }))
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(
            MemoryRouter,
            { initialEntries: ['/my-trips'] },
            React.createElement(loaded.mod.default)
          )
        )
      )
    })
    assert.equal(
      dom.window.document.querySelector('.current-trip-bar-link')?.getAttribute('href'),
      '/results'
    )

    // Opening a saved Hue itinerary from My Trips must NOT overwrite the active Da Nang session
    dom.window.sessionStorage.setItem(
      'tpva-travel-request',
      JSON.stringify({ preferences: { destination: 'Đà Nẵng' } })
    )
    dom.window.sessionStorage.setItem(
      'tpva-ai-plan',
      JSON.stringify({ pipeline: { generator: 'ai', candidates: [{ planId: 'dn-1' }] } })
    )
    const openBtn = dom.window.document.querySelector('.my-trip-action-btn--primary')
    assert.ok(openBtn)
    await act(async () => {
      openBtn.click()
    })
    assert.match(
      dom.window.sessionStorage.getItem('tpva-ai-plan') || '',
      /dn-1/
    )
  } finally {
    await act(async () => root.unmount())
    await rm(authLoaded.outDir, { recursive: true, force: true })
    await rm(loaded.outDir, { recursive: true, force: true })
  }
})

test.skip('TPVA-121..123: SelectedPlanPage puts Checklist beside map, fixes stop #3 jump, revalidates & persists', async () => {
  const dom = setupDom('http://localhost/selected?id=plan-1')
  const plan = {
    planId: 'plan-1',
    id: 'plan-1',
    title: 'Hue 1-Day Explorer',
    destinationId: 'H',
    status: 'FEASIBLE',
    missingData: [],
    assumptions: [],
    request: {
      departureLocation: 'Hồ Chí Minh',
      travelPeriod: { startDate: '2026-12-20', endDate: '2026-12-20' },
      durationDays: 1,
      travelers: { count: 2 },
      budget: { amount: 5000000, currency: 'VND', scope: 'group' },
      preferences: { destination: 'Huế' },
    },
    evaluation: {
      status: 'FEASIBLE',
      reasons: [],
      components: { cost: { status: 'FEASIBLE', known_total: 400000, missing_costs: [], total_cost: 400000 } },
    },
    days: [
      {
        dayNumber: 1,
        date: '2026-12-20',
        activities: [
          { activityId: 'a1', placeId: 'ATTR_H_03', name: 'Hue Imperial City', type: 'sightseeing', startTime: '08:00', endTime: '09:30', estimatedCostVnd: 200000, costStatus: 'KNOWN', reason: 'Morning' },
          { activityId: 'a2', placeId: 'REST_H_01', name: 'O Le Cakes', type: 'dining', startTime: '10:00', endTime: '11:00', estimatedCostVnd: 50000, costStatus: 'KNOWN', reason: 'Snack' },
          { activityId: 'a3', placeId: 'ATTR_H_02', name: 'An Dinh Palace', type: 'sightseeing', startTime: '11:30', endTime: '13:00', estimatedCostVnd: 150000, costStatus: 'KNOWN', reason: 'Stop 3' },
          { activityId: 'a4', placeId: 'ATTR_H_01', name: 'Tomb of Khai Dinh', type: 'sightseeing', startTime: '14:00', endTime: '15:30', estimatedCostVnd: 150000, costStatus: 'KNOWN', reason: 'Stop 4' },
        ],
        travelLegs: [
          { fromPlaceId: 'ATTR_H_03', toPlaceId: 'REST_H_01', durationMin: 10, distanceKm: 2 },
          { fromPlaceId: 'REST_H_01', toPlaceId: 'ATTR_H_02', durationMin: 12, distanceKm: 3 },
          { fromPlaceId: 'ATTR_H_02', toPlaceId: 'ATTR_H_01', durationMin: 15, distanceKm: 4 },
        ],
      },
    ],
  }

  dom.window.sessionStorage.setItem('tpva-travel-request', JSON.stringify(plan.request))
  dom.window.sessionStorage.setItem('tpva-generation-id', 'gen-test')
  dom.window.sessionStorage.setItem(
    'tpva-ai-plan',
    JSON.stringify({
      requestKey: JSON.stringify(plan.request),
      identity: JSON.stringify([plan.request, 'gen-test', null]),
      pipeline: {
        pipelineStatus: 'COMPLETE',
        candidates: [{ planId: 'plan-1', status: 'FEASIBLE', plan, evaluation: plan.evaluation }],
        ranking: { ranked: [{ planId: 'plan-1', score: 0.9 }], unscored: [], excluded: [] },
      },
    })
  )

  const evaluateCalls = []
  globalThis.fetch = async (url, init = {}) => {
    const str = String(url)
    if (str.startsWith('/api/v1/places')) {
      return {
        ok: true,
        json: async () => ({
          places: [
            { id: 'ATTR_H_03', name: 'Hue Imperial City', type: 'sightseeing', destinationId: 'H', priceVnd: 200000, costStatus: 'KNOWN' },
            { id: 'REST_H_01', name: 'O Le Cakes', type: 'dining', destinationId: 'H', priceVnd: 50000, costStatus: 'KNOWN' },
            { id: 'ATTR_H_02', name: 'An Dinh Palace', type: 'sightseeing', destinationId: 'H', priceVnd: 150000, costStatus: 'KNOWN' },
            { id: 'ATTR_H_01', name: 'Tomb of Khai Dinh', type: 'sightseeing', destinationId: 'H', priceVnd: 150000, costStatus: 'KNOWN' },
            { id: 'ATTR_H_09', name: 'Thien Mu Pagoda', type: 'sightseeing', destinationId: 'H', priceVnd: 0, costStatus: 'KNOWN', openingHours: '07:00 - 18:00', latitude: 16.4534, longitude: 107.5454 },
            { id: 'ATTR_H_10', name: 'Bao Vinh Ancient Town', type: 'sightseeing', destinationId: 'H', priceVnd: 0, costStatus: 'KNOWN', openingHours: '07:00 - 18:00' },
            { id: 'OTM_H_11', name: 'OpenTripMap stop', type: 'sightseeing', destinationId: 'H', priceVnd: 0, costStatus: 'KNOWN' },
          ],
        }),
      }
    }
    if (str === '/itineraries/evaluate') {
      const body = JSON.parse(init.body)
      evaluateCalls.push(body)
      return {
        ok: true,
        json: async () => ({
          planId: 'plan-1',
          status: 'INFEASIBLE',
          reasons: [
            {
              status: 'INFEASIBLE',
              code: 'TRANSFER_GAP',
              path: 'days.0.activities.3',
              userMessage: 'Not enough travel time to Tomb of Khai Dinh.',
              fixSuggestion: 'Pick a closer stop.',
            },
          ],
          components: {
            cost: { status: 'FEASIBLE', known_total: 250000, missing_costs: [], total_cost: 250000 },
            travel: { status: 'INFEASIBLE', reasons: [{ status: 'INFEASIBLE', code: 'TRANSFER_GAP', userMessage: 'Not enough travel time to Tomb of Khai Dinh.' }] },
          },
        }),
      }
    }
    return { ok: true, json: async () => ({}) }
  }

  const [{ createRoot }, { MemoryRouter }, authLoaded, pageLoaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../auth/AuthContext.jsx'),
    loadBundledModule('./SelectedPlanPage.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(
            MemoryRouter,
            { initialEntries: ['/selected?id=plan-1'] },
            React.createElement(pageLoaded.mod.default)
          )
        )
      )
    })

    // TPVA-123: Checklist is inside .selected-map-col alongside the map + jump pill exists
    assert.ok(dom.window.document.querySelector('.selected-map-col #trip-checklist'))
    const jumpBtn = dom.window.document.querySelector('[data-testid="selected-checklist-jump"]')
    assert.ok(jumpBtn)

    // TPVA-122 + TPVA-121: Click Change on stop #3 (An Dinh Palace)
    const editBtn = dom.window.document.querySelector('[aria-label*="Change An Dinh Palace"]')
    assert.ok(editBtn)
    await act(async () => {
      editBtn.click()
    })

    const optionIds = [...dom.window.document.querySelectorAll('input[name="stop-alternative"]')]
      .map((input) => input.value)
    assert.deepEqual(new Set(optionIds), new Set(['ATTR_H_09', 'ATTR_H_10', 'OTM_H_11']))
    assert.equal(evaluateCalls.length, 0)

    const radio = dom.window.document.querySelector('input[name="stop-alternative"][value="OTM_H_11"]')
    assert.ok(radio)
    await act(async () => {
      radio.click()
    })

    const applyBtn = [...dom.window.document.querySelectorAll('.stop-dialog-actions button')].find((b) =>
      b.textContent.includes('Apply change')
    )
    assert.ok(applyBtn)
    await act(async () => {
      applyBtn.click()
    })

    assert.equal(evaluateCalls.length, 1)
    assert.equal(evaluateCalls[0].plan.days[0].activities[2].placeId, 'OTM_H_11')
    const infeasibleWarning = dom.window.document.querySelector('.stop-dialog-infeasible')
    assert.ok(infeasibleWarning)
    assert.ok(infeasibleWarning.textContent.includes('makes this itinerary infeasible'))
    assert.ok(infeasibleWarning.textContent.includes('Not enough travel time'))
    assert.ok(infeasibleWarning.querySelectorAll('.stop-dialog-infeasible-reasons li').length <= 2)
    const confirmationButtons = [...dom.window.document.querySelectorAll('.stop-dialog-actions button')]
    assert.deepEqual(
      confirmationButtons.map((button) => button.textContent.trim()),
      ['Keep current stop', 'Apply anyway']
    )
    assert.equal(confirmationButtons[0].closest('.stop-dialog-list'), null)

    await act(async () => {
      confirmationButtons[0].click()
    })
    assert.equal(dom.window.document.querySelector('.stop-dialog-infeasible'), null)
    assert.equal(dom.window.document.querySelector('[data-place-id="OTM_H_11"]'), null)

    const retryApplyBtn = [...dom.window.document.querySelectorAll('.stop-dialog-actions button')].find((button) =>
      button.textContent.includes('Apply change')
    )
    assert.ok(retryApplyBtn)
    await act(async () => retryApplyBtn.click())
    const retryWarning = dom.window.document.querySelector('.stop-dialog-infeasible')
    assert.ok(retryWarning)
    await act(async () => {
      [...dom.window.document.querySelectorAll('.stop-dialog-actions button')]
        .find((button) => button.textContent.includes('Apply anyway'))
        .click()
    })
    assert.equal(evaluateCalls.length, 3)

    // Stop #3 stays at position 3 (not shifted to #4) and stays highlighted (pinned)
    const cards = [...dom.window.document.querySelectorAll('.activity-card')]
    assert.equal(cards.length, 4)
    assert.equal(cards[2].getAttribute('data-stop-key'), 'd1-s3')
    assert.equal(cards[2].getAttribute('data-place-id'), 'OTM_H_11')
    assert.ok(cards[2].classList.contains('is-highlighted'))
    assert.equal(cards[3].classList.contains('is-highlighted'), false)

    // Conflict alert banner with Undo change button rendered
    const alertBox = dom.window.document.querySelector('.revalidation-alert')
    assert.ok(alertBox)
    assert.ok(alertBox.textContent.includes('Not enough travel time'))

    // Session cache updated for unchosen plan reload persistence
    const cached = JSON.parse(dom.window.sessionStorage.getItem('tpva-ai-plan'))
    assert.equal(cached.pipeline.candidates[0].plan.days[0].activities[2].placeId, 'OTM_H_11')
    assert.equal(cached.pipeline.candidates[0].status, 'INFEASIBLE')
  } finally {
    await act(async () => root.unmount())
    await rm(authLoaded.outDir, { recursive: true, force: true })
    await rm(pageLoaded.outDir, { recursive: true, force: true })
  }
})

test.skip('TPVA-121: CandidateComparison renders Change buttons in Routes by day and fires callback', async () => {
  const dom = setupDom('http://localhost/results')
  const placesById = new Map([
    ['P1', { id: 'P1', name: 'Imperial City', type: 'sightseeing' }],
    ['P2', { id: 'P2', name: 'Bun Bo Hue', type: 'dining' }],
    ['P3', { id: 'P3', name: 'Thien Mu Pagoda', type: 'sightseeing' }],
  ])
  const candidates = [
    {
      planId: 'c-1',
      status: 'FEASIBLE',
      plan: {
        planId: 'c-1',
        title: 'Hue Heritage',
        destinationId: 'H',
        days: [
          {
            dayNumber: 1,
            date: '2026-12-20',
            activities: [
              { activityId: 'a1', placeId: 'P1', type: 'sightseeing', startTime: '08:00', endTime: '09:30' },
              { activityId: 'a2', placeId: 'P2', type: 'dining', startTime: '11:30', endTime: '12:30' },
            ],
            travelLegs: [],
          },
        ],
      },
      evaluation: { status: 'FEASIBLE', components: { cost: { known_total: 200000, total_cost: 200000 } } },
    },
    {
      planId: 'c-2',
      status: 'FEASIBLE',
      plan: {
        planId: 'c-2',
        title: 'Hue River',
        destinationId: 'H',
        days: [
          {
            dayNumber: 1,
            date: '2026-12-20',
            activities: [
              { activityId: 'b1', placeId: 'P3', type: 'sightseeing', startTime: '08:30', endTime: '10:00' },
              { activityId: 'b2', placeId: 'P2', type: 'dining', startTime: '12:00', endTime: '13:00' },
            ],
            travelLegs: [],
          },
        ],
      },
      evaluation: { status: 'FEASIBLE', components: { cost: { known_total: 100000, total_cost: 100000 } } },
    },
  ]

  const edits = []
  const [{ createRoot }, { MemoryRouter }, loaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../components/comparison/CandidateComparison.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          MemoryRouter,
          { initialEntries: ['/results'] },
          React.createElement(loaded.mod.default, {
            candidates,
            ranking: { ranked: [{ planId: 'c-1' }, { planId: 'c-2' }], unscored: [], excluded: [] },
            selectedPlanId: null,
            placesById,
            onSelectPlan: () => {},
            onEditCandidateStop: (cand, dayNum, stop, stopIndex) => {
              edits.push({ planId: cand.planId, dayNum, placeId: stop.placeId, stopIndex })
            },
          })
        )
      )
    })

    const changeBtn = dom.window.document.querySelector('[data-testid="compare-change-stop-c-1-1-1"]')
    assert.ok(changeBtn)
    await act(async () => {
      changeBtn.click()
    })
    assert.deepEqual(edits, [{ planId: 'c-1', dayNum: 1, placeId: 'P1', stopIndex: 1 }])
  } finally {
    await act(async () => root.unmount())
    await rm(loaded.outDir, { recursive: true, force: true })
  }
})

test('EstimatedTripTotal aligns total to sum of 100k-rounded categories when categories account for total', async () => {
  const dom = setupDom('http://localhost/selected')
  const [{ createRoot }, { MemoryRouter }, loaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../components/itinerary/EstimatedTripTotal.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          MemoryRouter,
          null,
          React.createElement(loaded.mod.default, {
            dayCount: 2,
            estimate: {
              estimatedTotal: 5500000,
              knownTotal: 5500000,
              complete: true,
              stay: 560000,
              staySource: 'estimate',
              transport: 3760000,
              transportSource: 'estimate',
              dining: 1180000,
              diningSource: 'estimate',
              diningLabel: 'Dining estimates',
              missingCombined: [],
            },
          })
        )
      )
    })

    const amountText = dom.window.document.querySelector('.trip-estimate-amount')?.textContent || ''
    assert.ok(amountText.includes('5,600,000'), `Expected 5,600,000 from 600k+3800k+1200k, got ${amountText}`)
  } finally {
    await act(async () => root.unmount())
    await rm(loaded.outDir, { recursive: true, force: true })
  }
})

test('TPVA-126: openSampleWelcomeItinerary stores canonical tpva-travel-request and valid plan schema', async () => {
  const dom = setupDom('http://localhost/welcome')
  const [sampleLoaded, estimateLoaded, editLoaded] = await Promise.all([
    loadBundledModule('../data/sampleWelcomePlan.js'),
    loadBundledModule('../services/tripEstimate.js'),
    loadBundledModule('../services/itineraryEdit.js'),
  ])
  try {
    sampleLoaded.mod.openSampleWelcomeItinerary()
    const savedReq = JSON.parse(dom.window.sessionStorage.getItem('tpva-travel-request') || 'null')
    const savedAi = JSON.parse(dom.window.sessionStorage.getItem('tpva-ai-plan') || 'null')
    assert.ok(savedReq?.preferences?.destination, 'Uses canonical tpva-travel-request with preferences.destination')
    assert.equal(savedReq?.budget?.amount, 5000000)
    assert.ok(Array.isArray(savedAi?.pipeline?.candidates) && savedAi.pipeline.candidates.length === 1)
    assert.equal(dom.window.sessionStorage.getItem('tpva-trip-request'), null)

    const estimate = estimateLoaded.mod.getPlanEstimate(sampleLoaded.mod.SAMPLE_WELCOME_PLAN)
    assert.equal(estimate.estimatedTotal, 3200000)
    assert.equal(estimate.complete, true)
    assert.equal(
      editLoaded.mod.activityCategory(sampleLoaded.mod.SAMPLE_WELCOME_PLAN.days[0].activities[0]),
      'sightseeing'
    )
  } finally {
    await Promise.all([
      rm(sampleLoaded.outDir, { recursive: true, force: true }),
      rm(estimateLoaded.outDir, { recursive: true, force: true }),
      rm(editLoaded.outDir, { recursive: true, force: true }),
    ])
  }
})

test('TPVA-128 & TPVA-129: SignInPage legal modal uses trips-shell classes and rejects malformed JSON backups', async () => {
  const dom = setupDom('http://localhost/signin')
  const [{ createRoot }, { MemoryRouter }, authLoaded, signInLoaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../auth/AuthContext.jsx'),
    loadBundledModule('./SignInPage.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(MemoryRouter, { initialEntries: ['/signin'] }, React.createElement(signInLoaded.mod.default))
        )
      )
    })

    // TPVA-128: legal modal classes match trips-shell.css
    const termsBtn = [...dom.window.document.querySelectorAll('button')].find((b) =>
      b.textContent.trim().toLowerCase() === 'terms'
    )
    assert.ok(termsBtn)
    await act(async () => { termsBtn.click() })
    assert.ok(dom.window.document.querySelector('.new-trip-dialog-eyebrow'))
    assert.ok(dom.window.document.querySelector('.new-trip-dialog-copy'))
    assert.ok(dom.window.document.querySelector('.new-trip-dialog-actions'))
    assert.ok(dom.window.document.querySelector('.new-trip-btn--save'))

    // TPVA-129: reject malformed selectedPlan string in JSON backup
    const fileInput = dom.window.document.querySelector('input[type="file"]')
    assert.ok(fileInput)
    const badBackup = JSON.stringify({
      trips: [{ id: 'bad-trip-1', selectedPlan: 'corrupt-string' }],
    })
    Object.defineProperty(fileInput, 'files', {
      value: [{ text: async () => badBackup }],
      configurable: true,
    })
    await act(async () => {
      fileInput.dispatchEvent(new dom.window.Event('change', { bubbles: true }))
    })
    assert.equal(dom.window.localStorage.getItem('tpva_local_trips'), null)
    const feedback = dom.window.document.querySelector('.signin-backup-status')?.textContent || ''
    assert.ok(feedback.includes('No valid saved trips'), `Expected rejection notice, got: ${feedback}`)
  } finally {
    await act(async () => root.unmount())
    await Promise.all([
      rm(authLoaded.outDir, { recursive: true, force: true }),
      rm(signInLoaded.outDir, { recursive: true, force: true }),
    ])
  }
})

test('TPVA-130 & TPVA-139: saved ?trip= view hides Remove button and avoids duplicate place catalog fetch', async () => {
  const dom = setupDom('http://localhost/selected?trip=saved-1')
  dom.window.localStorage.setItem(
    'tpva_local_trips',
    JSON.stringify([
      {
        id: 'saved-1',
        title: 'Hue Heritage Trip',
        destination: 'Huế',
        updatedAt: '2026-12-14T10:00:00Z',
        selectedPlan: {
          id: 'plan-saved-1',
          planId: 'plan-saved-1',
          title: 'Hue Heritage Trip',
          destinationId: 'H',
          destination: 'Huế',
          status: 'FEASIBLE',
          evaluation: { status: 'FEASIBLE', reasons: [], components: { cost: { status: 'FEASIBLE', known_total: 200000, missing_costs: [] } } },
          days: [
            {
              dayNumber: 1,
              date: '2026-12-20',
              activities: [
                { activityId: 'ATTR_H_01', placeId: 'ATTR_H_01', name: 'Tomb of Khai Dinh', type: 'sightseeing', startTime: '08:00', endTime: '10:00', estimatedCostVnd: 150000, costStatus: 'KNOWN' },
              ],
            },
          ],
        },
      },
    ])
  )

  let placeFetchCount = 0
  globalThis.fetch = async (url) => {
    if (String(url).startsWith('/api/v1/places')) {
      placeFetchCount += 1
      return {
        ok: true,
        json: async () => ({
          places: [{ id: 'ATTR_H_01', name: 'Tomb of Khai Dinh', type: 'sightseeing', destinationId: 'H', priceVnd: 150000, costStatus: 'KNOWN' }],
        }),
      }
    }
    return { ok: true, json: async () => ({}) }
  }

  const [{ createRoot }, { MemoryRouter }, authLoaded, pageLoaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule('../auth/AuthContext.jsx'),
    loadBundledModule('./SelectedPlanPage.jsx'),
  ])

  const root = createRoot(dom.window.document.getElementById('root'))
  try {
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(MemoryRouter, { initialEntries: ['/selected?trip=saved-1'] }, React.createElement(pageLoaded.mod.default))
        )
      )
    })

    // TPVA-130: no "Remove from your trip" button when opening ?trip=saved-1
    assert.equal(dom.window.document.querySelector('.btn-remove'), null)
    assert.ok(dom.window.document.querySelector('.chosen-notice')?.textContent.includes('Saved as your trip'))
    // My Trips itinerary view hides the 3-step wizard progress bar and links back to My Trips
    assert.equal(dom.window.document.querySelector('.trip-progress'), null)
    assert.equal(dom.window.document.querySelector('.page-eyebrow')?.textContent?.includes('Step 3 of 3'), false)
    assert.ok(dom.window.document.querySelector('.page-eyebrow')?.textContent?.includes('Saved itinerary'))
    assert.ok(dom.window.document.querySelector('.back-link')?.textContent?.includes('Back to My Trips'))
    assert.ok(
      dom.window.document
        .querySelector('.current-trip-bar-link')
        ?.textContent?.includes('Back to your current trip')
    )
    // TPVA-139: SelectedPlanPage fetches catalog once; PlacesQuickView does not duplicate it
    assert.equal(placeFetchCount, 1, `Expected 1 /api/v1/places request, got ${placeFetchCount}`)

    // Same behavior for local My Trips navigation (/selected?id=plan-saved-1&from=my-trips)
    dom.window.sessionStorage.setItem(
      'tpva-ai-plan',
      JSON.stringify({
        plans: [
          {
            id: 'plan-saved-1',
            planId: 'plan-saved-1',
            title: 'Hue Heritage Trip',
            destinationId: 'H',
            destination: 'Huế',
            status: 'FEASIBLE',
            evaluation: { status: 'FEASIBLE', reasons: [], components: { cost: { status: 'FEASIBLE', known_total: 200000, missing_costs: [] } } },
            days: [
              {
                dayNumber: 1,
                date: '2026-12-20',
                activities: [
                  { activityId: 'ATTR_H_01', placeId: 'ATTR_H_01', name: 'Tomb of Khai Dinh', type: 'sightseeing', startTime: '08:00', endTime: '10:00', estimatedCostVnd: 150000, costStatus: 'KNOWN' },
                ],
              },
            ],
          },
        ],
      })
    )
    await act(async () => {
      root.render(
        React.createElement(
          authLoaded.mod.AuthProvider,
          null,
          React.createElement(MemoryRouter, { initialEntries: ['/selected?id=plan-saved-1&from=my-trips'] }, React.createElement(pageLoaded.mod.default))
        )
      )
    })
    assert.equal(dom.window.document.querySelector('.trip-progress'), null)
    assert.equal(dom.window.document.querySelector('.page-eyebrow')?.textContent?.includes('Step 3 of 3'), false)
    assert.ok(dom.window.document.querySelector('.back-link')?.textContent?.includes('Back to My Trips'))
  } finally {
    await act(async () => root.unmount())
    await Promise.all([
      rm(authLoaded.outDir, { recursive: true, force: true }),
      rm(pageLoaded.outDir, { recursive: true, force: true }),
    ])
  }
})

async function renderComponent(entryPath, props) {
  const dom = setupDom('http://localhost/results')
  const [{ createRoot }, { MemoryRouter }, loaded] = await Promise.all([
    import('react-dom/client'),
    import('react-router-dom'),
    loadBundledModule(entryPath),
  ])
  const root = createRoot(dom.window.document.getElementById('root'))
  const cleanup = async () => {
    await act(async () => root.unmount())
    await rm(loaded.outDir, { recursive: true, force: true })
  }
  try {
    await act(async () => {
      root.render(React.createElement(MemoryRouter, null, React.createElement(loaded.mod.default, props)))
    })
  } catch (err) {
    await cleanup()
    throw err
  }
  return { document: dom.window.document, cleanup }
}

const BUDGET_WARNING =
  'At the highest listed prices, this trip could go over your budget by about 576,824 VND.'

test('budgetWarning shows on the comparison card only when the backend sends one', async () => {
  const candidate = (planId, budgetWarning) => ({
    planId,
    status: 'FEASIBLE',
    plan: { planId, title: planId, destinationId: 'H', days: [] },
    evaluation: {
      status: 'FEASIBLE',
      components: { cost: { known_total: 200000, total_cost: 200000, budgetWarning } },
    },
  })
  const { document, cleanup } = await renderComponent('../components/comparison/CandidateComparison.jsx', {
    candidates: [candidate('c-1', BUDGET_WARNING), candidate('c-2', null)],
    ranking: { ranked: [{ planId: 'c-1' }, { planId: 'c-2' }], unscored: [], excluded: [] },
    selectedPlanId: null,
    placesById: new Map(),
    onSelectPlan: () => {},
  })
  try {
    const warnings = [...document.querySelectorAll('[data-testid="budget-warning"]')]
    assert.deepEqual(warnings.map((node) => node.textContent), [BUDGET_WARNING])
  } finally {
    await cleanup()
  }
})

test('budgetWarning shows next to the budget on the selected plan', async () => {
  const { document, cleanup } = await renderComponent('../components/itinerary/EstimatedTripTotal.jsx', {
    dayCount: 2,
    estimate: { estimatedTotal: 200000, knownTotal: 200000, complete: true, budgetWarning: BUDGET_WARNING },
  })
  try {
    assert.equal(document.querySelector('[data-testid="budget-warning"]')?.textContent, BUDGET_WARNING)
  } finally {
    await cleanup()
  }
})

test('ConstraintConflict lists exact changes and flags plans that would still fail', async () => {
  const { document, cleanup } = await renderComponent('../components/comparison/ConstraintConflict.jsx', {
    candidates: [{ planId: 'p1', plan: { title: 'Hue Heritage' } }],
    conflict: {
      status: 'NO_FEASIBLE_PLAN',
      userMessage: 'No plan fits all your requirements.',
      askUser: true,
      adjustOptions: [
        {
          planId: 'p1',
          resolvesPlan: true,
          changes: [
            { constraint: 'BUDGET', field: 'budget.amount', from: 1000000, to: 1230000, atLeast: true, scope: 'perPerson' },
          ],
        },
        {
          planId: 'p2',
          resolvesPlan: false,
          changes: [
            { constraint: 'TRAVEL_LIMIT', field: 'limits.maxTravelTimeMinutes', from: 60, to: 95, estimated: true },
          ],
        },
        { planId: 'p3', resolvesPlan: true, changes: [{ field: 'limits.unknown', from: 1, to: 2 }] },
      ],
    },
  })
  try {
    const items = [...document.querySelectorAll('li')].map((node) => node.textContent)
    assert.equal(items.length, 2)
    assert.match(items[0], /Hue Heritage.*Budget per person: 1,000,000 VND → at least 1,230,000 VND/)
    assert.doesNotMatch(items[0], /not enough/)
    assert.match(items[1], /Maximum travel time: 60 minutes → about 95 minutes.*not enough/)
    assert.equal(document.querySelector('a')?.getAttribute('href'), '/')
  } finally {
    await cleanup()
  }
})

test('ConstraintConflict offers no change when the problem is not a user limit', async () => {
  const { document, cleanup } = await renderComponent('../components/comparison/ConstraintConflict.jsx', {
    conflict: { userMessage: 'No plan passed all checks.', askUser: false, adjustOptions: [] },
  })
  try {
    assert.equal(document.querySelector('.constraint-conflict')?.textContent, 'No plan passed all checks.')
  } finally {
    await cleanup()
  }
})
