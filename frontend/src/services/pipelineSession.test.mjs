// TPVA-98: "Start new trip" must drop the in-memory AI pipeline of the previous trip.
import assert from 'node:assert/strict'
import test from 'node:test'

const sessionStore = new Map()
const localStore = new Map()

function makeStorage(map) {
  return {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  }
}

globalThis.sessionStorage = makeStorage(sessionStore)
globalThis.localStorage = makeStorage(localStore)
globalThis.window = {
  sessionStorage: globalThis.sessionStorage,
  localStorage: globalThis.localStorage,
  dispatchEvent: () => {},
  CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init?.detail } },
}

const { resetCurrentTrip } = await import('./planSelection.js')
const {
  getPipelineSession,
  startPipelineSession,
  subscribePipelineSession,
  updatePipelineSessionCandidate,
} =
  await import('./pipelineSession.js')

/** A pipeline-stream response that stays open until the test pushes more lines or the fetch is aborted. */
function openStream() {
  const encoder = new TextEncoder()
  let controller
  const fetchCall = {}
  globalThis.fetch = async (_url, init) => {
    fetchCall.signal = init.signal
    const body = new ReadableStream({
      start(c) {
        controller = c
        init.signal.addEventListener('abort', () => {
          try { c.error(Object.assign(new Error('aborted'), { name: 'AbortError' })) } catch {}
        })
      },
    })
    return new Response(body, { status: 200 })
  }
  return {
    fetchCall,
    push(event) {
      try { controller.enqueue(encoder.encode(`${JSON.stringify(event)}\n`)) } catch {}
    },
  }
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 10))

const requestA = { destination: 'Huế', durationDays: 3, travelers: { count: 2 } }
const candidate = (planId) => ({ planId, plan: { planId, title: planId }, status: 'UNVERIFIED' })

test('resetCurrentTrip aborts the previous trip stream and forgets its session', async () => {
  sessionStore.clear()
  sessionStore.set('tpva-travel-request', JSON.stringify(requestA))
  const stream = openStream()

  const session = startPipelineSession(requestA)
  const seen = []
  subscribePipelineSession(session, (current) => seen.push(current.pipeline?.candidates?.length || 0))
  await tick()
  stream.push({ type: 'candidate', candidate: candidate('old-trip-plan') })
  await tick()
  assert.ok(sessionStore.get('tpva-ai-plan').includes('old-trip-plan'))

  resetCurrentTrip()
  await tick()

  assert.equal(stream.fetchCall.signal.aborted, true, 'old AI stream keeps running after Start new trip')
  assert.equal(getPipelineSession(requestA), null, 'old in-memory itinerary is still served')
  assert.equal(sessionStore.has('tpva-ai-plan'), false)
})

test('a new trip with the same inputs starts fresh instead of showing the old itinerary', async () => {
  resetCurrentTrip()
  sessionStore.clear()
  sessionStore.set('tpva-travel-request', JSON.stringify(requestA))
  const oldStream = openStream()
  const oldSession = startPipelineSession(requestA)
  await tick()
  oldStream.push({ type: 'candidate', candidate: candidate('old-trip-plan') })
  await tick()

  resetCurrentTrip()

  // The user enters the same trip again before any generation id exists.
  sessionStore.set('tpva-travel-request', JSON.stringify(requestA))
  const newStream = openStream()
  const newSession = startPipelineSession(requestA)
  oldStream.push({ type: 'candidate', candidate: candidate('late-old-plan') })
  await tick()

  assert.notEqual(newSession, oldSession, 'Start new trip reused the old pipeline session')
  assert.equal(newSession.pipeline, null, 'new trip shows the old itinerary')
  assert.ok(!String(sessionStore.get('tpva-ai-plan') || '').includes('old-trip-plan'))
  newStream.push({ type: 'candidate', candidate: candidate('new-trip-plan') })
  await tick()
  assert.deepEqual(newSession.pipeline.candidates.map((c) => c.planId), ['new-trip-plan'])
})

test('user feasibility override keeps session status FEASIBLE and evaluator result INFEASIBLE', async () => {
  resetCurrentTrip()
  sessionStore.clear()
  sessionStore.set('tpva-travel-request', JSON.stringify(requestA))
  const stream = openStream()
  const session = startPipelineSession(requestA)
  await tick()

  const evaluation = {
    status: 'INFEASIBLE',
    reasons: [{ status: 'INFEASIBLE', code: 'TRANSFER_GAP' }],
  }
  stream.push({
    type: 'candidate',
    candidate: {
      planId: 'override-plan',
      plan: { planId: 'override-plan' },
      status: 'INFEASIBLE',
      evaluation,
    },
  })
  await tick()

  const updatedPlan = {
    planId: 'override-plan',
    status: 'FEASIBLE',
    evaluation,
    feasibilityOverride: { source: 'user_confirmation', evaluatorStatus: 'INFEASIBLE' },
  }
  const updated = updatePipelineSessionCandidate(
    'override-plan',
    updatedPlan,
    evaluation
  )

  assert.equal(updated.candidates[0].status, 'FEASIBLE')
  assert.equal(updated.candidates[0].evaluation.status, 'INFEASIBLE')
  assert.equal(updated.candidates[0].plan.feasibilityOverride.source, 'user_confirmation')
  resetCurrentTrip()
})

test('TPVA-141: a repairing progress event and candidate.repair do not break the session', async () => {
  sessionStore.clear()
  sessionStore.set('tpva-travel-request', JSON.stringify(requestA))
  const stream = openStream()

  const session = startPipelineSession(requestA)
  await tick()
  stream.push({ type: 'progress', phase: 'repairing', candidateIndex: 1, requestedCount: 3, planId: 'plan-1' })
  await tick()
  assert.deepEqual(session.progress, { candidateIndex: 1, requestedCount: 3 })

  const repaired = {
    ...candidate('plan-1'),
    repair: { initialStatus: 'INFEASIBLE', repairsUsed: 1, repairExhausted: false,
              fixedCodes: ['OUTSIDE_OPENING_HOURS'], remainingCodes: [] },
  }
  stream.push({ type: 'candidate', candidateIndex: 1, requestedCount: 3, candidate: repaired })
  await tick()
  assert.equal(session.pipeline.candidates.length, 1)
  assert.equal(session.pipeline.candidates[0].planId, 'plan-1')
  assert.equal(session.error ?? null, null)

  resetCurrentTrip()
  await tick()
})
