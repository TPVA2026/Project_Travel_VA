import { getTokenUser } from './authSession.js'
import { onCurrentTripReset, updateLocalTripSessionPlan } from './planSelection.js'
import {
  streamItineraryPipeline,
  PIPELINE_MAX_CANDIDATES,
} from './api.js'

const PLAN_KEY = 'tpva-ai-plan'
const REQUEST_KEY = 'tpva-travel-request'

let activeSession = null

export function getPipelineIdentity(request) {
  return JSON.stringify([
    request,
    sessionStorage.getItem('tpva-generation-id'),
    getTokenUser()?.id || null,
  ])
}

export function resetPipelineSession() {
  const previous = activeSession
  activeSession = null
  previous?.controller.abort()
}

// TPVA-98: Start new trip aborts the previous stream and drops its candidates.
onCurrentTripReset(resetPipelineSession)

export function isPipelineGenerating() {
  return Boolean(activeSession?.loading)
}

export function getPipelineSession(request) {
  const key = getPipelineIdentity(request)

  return activeSession?.key === key
    ? activeSession
    : null
}

export function startPipelineSession(request) {
  const existing = getPipelineSession(request)

  if (existing?.loading) return existing

  let tripId = null
  try {
    tripId = sessionStorage.getItem('tpva-current-trip-id')
  } catch {}

  const session = {
    controller: new AbortController(),
    key: getPipelineIdentity(request),
    requestKey: JSON.stringify(request),
    tripId,
    pipeline: null,
    loading: true,
    error: null,
    progress: null,
    listeners: new Set(),
  }

  activeSession = session

  function publish() {
    if (activeSession !== session) return

    const isCurrentSession =
      sessionStorage.getItem(REQUEST_KEY) === session.requestKey &&
      getPipelineIdentity(request) === session.key

    if (session.pipeline) {
      const rawSessionPlan = {
        requestKey: session.requestKey,
        identity: session.key,
        pipeline: session.pipeline,
      }
      if (isCurrentSession) {
        sessionStorage.setItem(PLAN_KEY, JSON.stringify(rawSessionPlan))
      }
      if (session.tripId) {
        updateLocalTripSessionPlan(session.tripId, rawSessionPlan)
      }
    }

    if (!isCurrentSession) return

    for (const listener of session.listeners) {
      listener(session)
    }
  }

  streamItineraryPipeline(request, {
    count: PIPELINE_MAX_CANDIDATES,
    signal: session.controller.signal,

    onEvent(event) {
      if (activeSession !== session) return

      if (event.type === 'progress') {
        session.progress = {
          candidateIndex: event.candidateIndex,
          requestedCount: event.requestedCount,
        }
      }

      if (event.type === 'candidate') {
        session.pipeline = {
          pipelineStatus: 'GENERATING',
          generator: 'ai',
          request,
          candidates: [
            ...(session.pipeline?.candidates || []),
            event.candidate,
          ],
          ranking: {
            ranked: [],
            unscored: [],
            excluded: [],
          },
          warnings: [],
        }
      }

      publish()
    },
  })
    .then((body) => {
      session.pipeline = body
    })
    .catch((error) => {
      session.error = error

      if (session.pipeline) {
        session.pipeline = {
          ...session.pipeline,
          pipelineStatus: 'PARTIAL',
          warnings: [
            {
              code: error.code || 'STREAM_ERROR',
              message: error.message,
            },
          ],
        }
      }
    })
    .finally(() => {
      session.loading = false
      session.progress = null
      publish()
    })

  return session
}

export function subscribePipelineSession(session, listener) {
  session.listeners.add(listener)
  listener(session)

  return () => session.listeners.delete(listener)
}

export function updatePipelineSessionCandidate(planId, updatedPlan, evaluation, ranking = null) {
  if (!activeSession?.pipeline || planId == null) return null
  const targetId = String(planId)
  const candidates = Array.isArray(activeSession.pipeline.candidates)
    ? activeSession.pipeline.candidates.map((cand) => {
        const cid = String(cand?.planId || cand?.plan?.planId || cand?.plan?.id || '')
        if (cid !== targetId) return cand
        const nextStatus = updatedPlan?.feasibilityOverride
          ? updatedPlan.status
          : evaluation?.status || cand.status
        return {
          ...cand,
          plan: updatedPlan,
          evaluation: evaluation ?? cand.evaluation ?? null,
          status: nextStatus,
        }
      })
    : []

  const nextPipeline = {
    ...activeSession.pipeline,
    candidates,
    ...(ranking ? { ranking } : {}),
  }
  activeSession.pipeline = nextPipeline

  try {
    if (
      typeof window !== 'undefined' &&
      window.sessionStorage &&
      window.sessionStorage.getItem(REQUEST_KEY) === activeSession.requestKey
    ) {
      window.sessionStorage.setItem(
        PLAN_KEY,
        JSON.stringify({
          requestKey: activeSession.requestKey,
          identity: activeSession.key,
          pipeline: nextPipeline,
        })
      )
    }
  } catch {
    // Ignore storage write errors
  }

  for (const listener of activeSession.listeners) {
    listener(activeSession)
  }
  return nextPipeline
}
