// LocalStorage and sessionStorage helpers for managing trips and the chosen itinerary plan (TPVA-31 / M2)

const STORAGE_KEY_ID = 'tpva_selected_plan_id'
const STORAGE_KEY_DATA = 'tpva_selected_plan_data'

export const LOCAL_TRIPS_KEY = 'tpva_local_trips'
export const CURRENT_TRIP_ID_KEY = 'tpva-current-trip-id'

const REQUEST_KEY = 'tpva-travel-request'
const AI_PLAN_KEY = 'tpva-ai-plan'
const GENERATION_ID_KEY = 'tpva-generation-id'
const WIZARD_DRAFT_KEY = 'tpva-wizard-draft'
const TOKEN_KEY = 'tpva-google-id-token'

function getLocalStorage() {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return null
    return window.localStorage
  } catch {
    return null
  }
}

function getSessionStorage() {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return null
    return window.sessionStorage
  } catch {
    return null
  }
}

function readJson(storage, key) {
  if (!storage) return null
  try {
    const raw = storage.getItem(key)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function dispatchWindowEvent(name, detail) {
  try {
    if (typeof window === 'undefined' || typeof window.dispatchEvent !== 'function') return
    const EventCtor = window.CustomEvent || globalThis.CustomEvent
    if (typeof EventCtor === 'function') {
      window.dispatchEvent(new EventCtor(name, detail === undefined ? undefined : { detail }))
    } else {
      window.dispatchEvent({ type: name, detail })
    }
  } catch {
    // Ignore event dispatch errors in restricted environments
  }
}

function currentUserId() {
  try {
    const storage = getSessionStorage()
    const token = storage?.getItem(TOKEN_KEY)
    if (!token) return null
    const parts = String(token).split('.')
    if (parts.length < 2) return null
    const normalized = parts[1].replace(/-/g, '+').replace(/_/g, '/')
    const padded = normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), '=')
    const binary = atob(padded)
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0))
    const claims = JSON.parse(new TextDecoder().decode(bytes))
    if (!claims?.sub || !claims.exp || claims.exp * 1000 <= Date.now()) return null
    return claims.sub
  } catch {
    return null
  }
}

function formatShortIsoDate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || '').trim())
  if (!match) return ''
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  }).format(date)
}

function formatMonthLabel(yearMonth) {
  const match = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(String(yearMonth || '').trim())
  if (!match) return ''
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1))
  return new Intl.DateTimeFormat('en-GB', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(date)
}

function deriveDurationDays(request) {
  const explicit = Number(request?.durationDays)
  if (Number.isFinite(explicit) && explicit > 0) return Math.round(explicit)
  const start = request?.travelPeriod?.startDate
  const end = request?.travelPeriod?.endDate
  if (/^\d{4}-\d{2}-\d{2}$/.test(String(start || '')) && /^\d{4}-\d{2}-\d{2}$/.test(String(end || ''))) {
    const startMs = Date.parse(`${start}T00:00:00Z`)
    const endMs = Date.parse(`${end}T00:00:00Z`)
    if (Number.isFinite(startMs) && Number.isFinite(endMs) && endMs >= startMs) {
      return Math.round((endMs - startMs) / 86400000) + 1
    }
  }
  return null
}

function formatPeriodSummary(travelPeriod) {
  if (!travelPeriod) return ''
  const startLabel = formatShortIsoDate(travelPeriod.startDate)
  const endLabel = formatShortIsoDate(travelPeriod.endDate)
  if (startLabel && endLabel) {
    return startLabel === endLabel ? `(${startLabel})` : `(${startLabel} – ${endLabel})`
  }
  if (startLabel) return `(${startLabel})`
  if (travelPeriod.month) {
    const monthLabel = formatMonthLabel(travelPeriod.month)
    return monthLabel ? `(${monthLabel})` : `(${travelPeriod.month})`
  }
  return ''
}

function timestampValue(value) {
  if (!value) return 0
  const parsed = Date.parse(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function writeLocalTrips(trips) {
  const storage = getLocalStorage()
  if (!storage) return
  storage.setItem(LOCAL_TRIPS_KEY, JSON.stringify(trips))
}

/**
 * Derive a readable trip title from a travel request and optional fallback destination.
 * Examples: "Huế · 3 days (14 Dec – 16 Dec)", "From Hồ Chí Minh · 3 days".
 * @param {object|null|undefined} request
 * @param {string} [fallbackDestination]
 * @returns {string}
 */
export function deriveTripTitle(request, fallbackDestination = '') {
  const customName = String(request?.tripName || '').trim()
  if (customName) return customName

  const destination =
    String(request?.preferences?.destination || '').trim() ||
    String(fallbackDestination || '').trim()
  const departure = String(request?.departureLocation || '').trim()
  const baseName = destination
    ? destination
    : departure
      ? `From ${departure}`
      : Array.isArray(request?.notes) && request.notes.length > 0
        ? 'Custom trip'
        : 'Untitled trip'

  const days = deriveDurationDays(request)
  const daysLabel = days ? `${days} ${days === 1 ? 'day' : 'days'}` : ''
  const periodLabel = formatPeriodSummary(request?.travelPeriod)
  const detail = [daysLabel, periodLabel].filter(Boolean).join(' ')

  return detail ? `${baseName} · ${detail}` : baseName
}

/**
 * Read and validate all browser-saved local trips sorted by updatedAt descending.
 * @returns {Array<object>}
 */
export function getLocalTrips() {
  const storage = getLocalStorage()
  const parsed = readJson(storage, LOCAL_TRIPS_KEY)
  if (!Array.isArray(parsed)) return []
  return parsed
    .filter((item) => item && typeof item === 'object' && !Array.isArray(item) && item.id != null && String(item.id).trim() !== '')
    .sort((a, b) => timestampValue(b.updatedAt) - timestampValue(a.updatedAt))
}

/**
 * Read only browser-saved trips that have a chosen/saved itinerary (TPVA-120).
 * Excludes unchosen comparison drafts so My Trips stays focused on saved plans.
 * @returns {Array<object>}
 */
export function getSavedLocalTrips() {
  return getLocalTrips().filter((item) => Boolean(item.selectedPlan || item.savedTripId))
}

/**
 * Upsert the current active trip/draft snapshot into browser localStorage.
 * @param {object} [options]
 * @returns {object|null}
 */
export function saveCurrentTripSnapshot({
  id,
  title,
  request,
  pipeline,
  selectedPlan,
  savedTripId,
  preserveActiveSession = false,
} = {}) {
  const session = getSessionStorage()
  const local = getLocalStorage()
  if (!local) return null

  const sessionRequest = readJson(session, REQUEST_KEY)
  const rawSessionPlan = readJson(session, AI_PLAN_KEY)
  const generationId = session?.getItem(GENERATION_ID_KEY) || null
  const wizardDraft = readJson(session, WIZARD_DRAFT_KEY)

  const resolvedSelectedPlan = selectedPlan !== undefined ? selectedPlan : getSelectedPlan()
  const resolvedRequest =
    request !== undefined
      ? request
      : sessionRequest || resolvedSelectedPlan?.request || null
  const resolvedPipeline =
    pipeline !== undefined
      ? pipeline
      : rawSessionPlan?.pipeline || null

  const existingTrips = getLocalTrips()
  const resolvedId = String(
    id ||
      resolvedRequest?.tripId ||
      session?.getItem(CURRENT_TRIP_ID_KEY) ||
      globalThis.crypto?.randomUUID?.() ||
      `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  )

  const existing = existingTrips.find((item) => String(item.id) === resolvedId) || null
  const fallbackDestination =
    resolvedSelectedPlan?.destination ||
    resolvedRequest?.preferences?.destination ||
    existing?.destination ||
    ''

  const resolvedTitle =
    String(title || '').trim() ||
    (existing?.title && existing.title !== 'Untitled trip' ? existing.title : '') ||
    deriveTripTitle(resolvedRequest, fallbackDestination)

  const resolvedSavedTripId =
    savedTripId !== undefined
      ? savedTripId
      : resolvedSelectedPlan?.savedTripId ?? existing?.savedTripId ?? null

  const savedTrip = {
    id: resolvedId,
    title: resolvedTitle,
    destination: fallbackDestination,
    request: resolvedRequest,
    pipeline: resolvedPipeline,
    rawSessionPlan: rawSessionPlan ?? existing?.rawSessionPlan ?? null,
    generationId: generationId ?? existing?.generationId ?? null,
    wizardDraft: wizardDraft ?? existing?.wizardDraft ?? null,
    selectedPlan: resolvedSelectedPlan ?? null,
    savedTripId: resolvedSavedTripId,
    updatedAt: new Date().toISOString(),
  }

  try {
    if (!preserveActiveSession) {
      session?.setItem(CURRENT_TRIP_ID_KEY, resolvedId)
    }
  } catch {
    // Ignore sessionStorage errors
  }

  const nextTrips = [
    savedTrip,
    ...existingTrips.filter((item) => String(item.id) !== resolvedId),
  ].sort((a, b) => timestampValue(b.updatedAt) - timestampValue(a.updatedAt))

  writeLocalTrips(nextTrips)
  dispatchWindowEvent('tpva-local-trips-changed', { trip: savedTrip, trips: nextTrips })
  return savedTrip
}

/**
 * Restore a browser-saved local trip back into active sessionStorage/localStorage state.
 * @param {string} tripId
 * @returns {object|null}
 */
export function updateLocalTripSessionPlan(tripId, rawSessionPlan) {
  if (tripId == null || !rawSessionPlan) return null
  const trips = getLocalTrips()
  const index = trips.findIndex((item) => String(item.id) === String(tripId))
  if (index < 0) return null
  const updated = {
    ...trips[index],
    rawSessionPlan,
    updatedAt: new Date().toISOString(),
  }
  const nextTrips = [...trips]
  nextTrips[index] = updated
  writeLocalTrips(nextTrips)
  return updated
}

export function openLocalTrip(tripId) {
  if (tripId == null) return null
  const trip = getLocalTrips().find((item) => String(item.id) === String(tripId)) || null
  if (!trip) return null

  const session = getSessionStorage()
  if (session) {
    session.setItem(CURRENT_TRIP_ID_KEY, String(trip.id))

    if (trip.request != null) {
      session.setItem(REQUEST_KEY, JSON.stringify(trip.request))
    } else {
      session.removeItem(REQUEST_KEY)
    }

    if (trip.generationId != null && String(trip.generationId) !== '') {
      session.setItem(GENERATION_ID_KEY, String(trip.generationId))
    } else {
      session.removeItem(GENERATION_ID_KEY)
    }

    if (trip.wizardDraft != null) {
      session.setItem(WIZARD_DRAFT_KEY, JSON.stringify(trip.wizardDraft))
    } else {
      session.removeItem(WIZARD_DRAFT_KEY)
    }

    if (trip.rawSessionPlan) {
      let sessionPlanToStore = trip.rawSessionPlan
      if (
        trip.request &&
        sessionPlanToStore &&
        typeof sessionPlanToStore === 'object' &&
        typeof sessionPlanToStore.identity === 'string'
      ) {
        try {
          const parsedIdentity = JSON.parse(sessionPlanToStore.identity)
          const userId = currentUserId()
          if (Array.isArray(parsedIdentity) && parsedIdentity.length === 3 && parsedIdentity[2] !== userId) {
            sessionPlanToStore = {
              ...sessionPlanToStore,
              requestKey: JSON.stringify(trip.request),
              identity: JSON.stringify([trip.request, trip.generationId ?? null, userId]),
            }
          }
        } catch {
          // Keep custom/non-JSON rawSessionPlan identity verbatim
        }
      }
      session.setItem(AI_PLAN_KEY, JSON.stringify(sessionPlanToStore))
    } else if (trip.pipeline) {
      const requestForKey = trip.request ?? trip.pipeline.request ?? null
      session.setItem(
        AI_PLAN_KEY,
        JSON.stringify({
          requestKey: JSON.stringify(requestForKey),
          identity: JSON.stringify([
            requestForKey,
            trip.generationId ?? null,
            currentUserId(),
          ]),
          pipeline: trip.pipeline,
        })
      )
    } else {
      session.removeItem(AI_PLAN_KEY)
    }
  }

  if (trip.selectedPlan) {
    setSelectedPlan(trip.selectedPlan)
  } else {
    clearSelectedPlan()
  }

  dispatchWindowEvent('tpva-trip-saved', { trip })
  return trip
}

/**
 * Remove a browser-saved trip from tpva_local_trips.
 * @param {string} tripId
 * @returns {Array<object>}
 */
export function deleteLocalTrip(tripId) {
  if (tripId == null) return getLocalTrips()
  const targetId = String(tripId)
  const nextTrips = getLocalTrips().filter((item) => String(item.id) !== targetId)
  writeLocalTrips(nextTrips)

  const session = getSessionStorage()
  if (session && session.getItem(CURRENT_TRIP_ID_KEY) === targetId) {
    session.removeItem(CURRENT_TRIP_ID_KEY)
  }

  dispatchWindowEvent('tpva-local-trips-changed', { deletedId: targetId, trips: nextTrips })
  return nextTrips
}

/**
 * Check whether there is an active wizard draft, pending request, generated pipeline,
 * or chosen itinerary in the current browser session.
 * @returns {boolean}
 */
export function hasActiveDraftOrTrip() {
  const session = getSessionStorage()
  const hasSessionDraft = Boolean(
    session?.getItem(WIZARD_DRAFT_KEY) ||
      session?.getItem(REQUEST_KEY) ||
      session?.getItem(AI_PLAN_KEY)
  )
  return hasSessionDraft || Boolean(getSelectedPlan())
}

/**
 * Resolve the route to resume the user's current trip (`/results` if an AI
 * plan session exists, otherwise Step 1 `/`).
 * @returns {string}
 */
export function getCurrentTripResumePath() {
  const session = getSessionStorage()
  const aiPlan = readJson(session, AI_PLAN_KEY)
  if (aiPlan?.pipeline?.generator === 'sample') {
    return '/'
  }
  return aiPlan ? '/results' : '/'
}

/**
 * Get the currently selected plan ID from localStorage.
 * @returns {string|null}
 */
export function getSelectedPlanId() {
  const storage = getLocalStorage()
  if (!storage) return null
  return storage.getItem(STORAGE_KEY_ID) || null
}

/**
 * Get the cached data of the currently selected plan.
 * @returns {object|null}
 */
export function getSelectedPlan() {
  const storage = getLocalStorage()
  return readJson(storage, STORAGE_KEY_DATA)
}

/**
 * Set a plan as the user's selected/chosen plan.
 * @param {string|object} planOrId Plan object or plan ID
 */
export function setSelectedPlan(planOrId) {
  try {
    const storage = getLocalStorage()
    if (!storage) return
    if (!planOrId) {
      clearSelectedPlan()
      return
    }

    const id = typeof planOrId === 'string' ? planOrId : planOrId.id || planOrId.planId
    storage.setItem(STORAGE_KEY_ID, String(id))

    if (typeof planOrId === 'object') {
      storage.setItem(STORAGE_KEY_DATA, JSON.stringify(planOrId))
    }

    dispatchWindowEvent('tpva-plan-selected', { id, plan: planOrId })
  } catch {
    // Graceful fallback for non-storage environments
  }
}

/**
 * Clear the current plan selection.
 */
export function clearSelectedPlan() {
  try {
    const storage = getLocalStorage()
    if (!storage) return
    storage.removeItem(STORAGE_KEY_ID)
    storage.removeItem(STORAGE_KEY_DATA)

    dispatchWindowEvent('tpva-plan-selected', { id: null, plan: null })
  } catch {
    // Ignore storage errors
  }
}

const tripResetHandlers = new Set()

/**
 * TPVA-98: let in-memory state (the AI pipeline session) clear itself on
 * Start new trip. A hook instead of an import avoids the cycle
 * planSelection -> pipelineSession -> api -> planSelection.
 */
export function onCurrentTripReset(handler) {
  tripResetHandlers.add(handler)
  return () => tripResetHandlers.delete(handler)
}

/** Reset only the in-progress draft. Saved local trips and server trips remain untouched. */
export function resetCurrentTrip() {
  for (const handler of tripResetHandlers) {
    try {
      handler()
    } catch {
      // One failing handler must not block the storage reset below.
    }
  }
  try {
    const session = getSessionStorage()
    if (session) {
      session.removeItem(REQUEST_KEY)
      session.removeItem(AI_PLAN_KEY)
      session.removeItem(GENERATION_ID_KEY)
      session.removeItem(WIZARD_DRAFT_KEY)
      session.removeItem(CURRENT_TRIP_ID_KEY)
    }
    dispatchWindowEvent('tpva-trip-saved')
  } finally {
    clearSelectedPlan()
  }
  dispatchWindowEvent('tpva-trip-reset')
}

/**
 * Check if a plan ID matches the currently selected plan.
 * @param {string} id
 * @returns {boolean}
 */
export function isPlanSelected(id) {
  if (!id) return false
  const current = getSelectedPlanId()
  return current === String(id)
}
