import { resolvePlaceCoords } from '../data/curatedPlaceCoords.js'

const SIGHTSEEING_TYPES = new Set(['sightseeing', 'attraction'])
const DINING_TYPES = new Set(['dining', 'meal'])
export const MAX_CURATED_ROUTE_DISTANCE_KM = 4

export const NOISY_POI_RE =
  /\?|!{2,}|\b(gate closed|entrance closed|road ends|end of the road|old hotel|hamburger hill)\b/i

function categoryOfType(type) {
  if (SIGHTSEEING_TYPES.has(type)) return 'sightseeing'
  if (DINING_TYPES.has(type)) return 'dining'
  return 'other'
}

export function activityCategory(activity) {
  return categoryOfType(activity?.type)
}

export function placeCategory(place) {
  return categoryOfType(place?.type)
}

export function isNoisyPlace(place) {
  const name = String(place?.name || '').trim()
  if (!name) return true
  return NOISY_POI_RE.test(name)
}

export function isCuratedPlace(place) {
  const id = String(place?.id || '').trim()
  if (!id) return false
  if (!id.toUpperCase().startsWith('OTM_')) return true
  const routeDistanceKm = Number(place?.routeDistanceKm)
  return Number.isFinite(routeDistanceKm) && routeDistanceKm <= MAX_CURATED_ROUTE_DISTANCE_KM
}

function haversineKm(aLat, aLng, bLat, bLng) {
  const toRad = (value) => (value * Math.PI) / 180
  const radiusKm = 6371
  const dLat = toRad(bLat - aLat)
  const dLng = toRad(bLng - aLng)
  const lat1 = toRad(aLat)
  const lat2 = toRad(bLat)
  const h =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
  return 2 * radiusKm * Math.asin(Math.min(1, Math.sqrt(h)))
}

export function getAlternativeRouteDistance(plan, placesById, alternative) {
  if (!alternative) return null
  const alternativeId = String(alternative.id || '')
  if (!alternativeId.toUpperCase().startsWith('OTM_')) return null
  const alternativeCoords = resolvePlaceCoords(
    alternative.id,
    alternative,
    null,
    plan?.destinationId
  )
  if (!alternativeCoords) return null

  const distances = []
  for (const day of Array.isArray(plan?.days) ? plan.days : []) {
    for (const activity of Array.isArray(day?.activities) ? day.activities : []) {
      const placeId = String(activity?.placeId || '')
      if (placeId === alternativeId) continue
      const place = placesById?.get?.(placeId) || placesById?.[placeId] || null
      const coords = resolvePlaceCoords(placeId, place, activity, plan?.destinationId)
      if (coords) {
        distances.push({
          distanceKm: haversineKm(
            alternativeCoords.lat,
            alternativeCoords.lng,
            coords.lat,
            coords.lng
          ),
          name: place?.name || activity?.name || 'A stop',
        })
      }
    }
  }
  if (distances.length === 0) return null

  const nearest = distances.reduce((result, current) =>
    current.distanceKm < result.distanceKm ? current : result
  )
  const averageKm =
    distances.reduce((sum, item) => sum + item.distanceKm, 0) / distances.length
  return {
    distanceKm: Math.min(nearest.distanceKm, averageKm),
    referenceName: nearest.name,
  }
}

export function placeRichnessScore(place) {
  let score = 0
  if (isCuratedPlace(place)) score += 100
  if (Array.isArray(place?.images) && place.images.length > 0) score += 15
  if (place?.openingHours) score += 8
  if (place?.priceVnd != null) score += 6
  if (place?.address) score += 3
  return score
}

function toMinutes(value) {
  const match = /^(\d{1,2}):(\d{2})/.exec(String(value || '').trim())
  if (!match) return null
  const hours = Number(match[1])
  const minutes = Number(match[2])
  if (hours > 23 || minutes > 59) return null
  return hours * 60 + minutes
}

export function isPlaceOpenAt(place, startTime) {
  const start = toMinutes(startTime)
  if (start == null) return true
  const range = /(\d{1,2}:\d{2})\s*[-\u2013]\s*(\d{1,2}:\d{2})/.exec(String(place?.openingHours || ''))
  if (!range) return true
  const open = toMinutes(range[1])
  const close = toMinutes(range[2])
  if (open == null || close == null) return true
  if (close < open) return start >= open || start <= close
  return start >= open && start <= close
}

export function buildStopKey(dayNumber, stopIndex) {
  const safeDay = Number(dayNumber) || 1
  const safeStop = Number(stopIndex) || 1
  return `d${safeDay}-s${safeStop}`
}

function dayOrderNumber(day, index) {
  return Number(day?.dayNumber ?? day?.day) || index + 1
}

export function findDay(plan, dayNumber) {
  const days = Array.isArray(plan?.days) ? plan.days : []
  const target = Number(dayNumber)
  const direct = days.find((day, index) => dayOrderNumber(day, index) === target)
  if (direct) return direct
  const ordered = days
    .map((day, index) => ({ day, order: dayOrderNumber(day, index) }))
    .sort((a, b) => a.order - b.order)
  return ordered[target - 1]?.day || null
}

export function findActivity(day, activityId, stopIndex = null) {
  const activities = Array.isArray(day?.activities) ? day.activities : []
  if (stopIndex != null) {
    const idx = Number(stopIndex) - 1
    const byPosition = idx >= 0 && idx < activities.length ? activities[idx] : null
    if (byPosition && (activityId == null || String(byPosition.activityId) === String(activityId))) {
      return byPosition
    }
  }
  if (activityId == null) return null
  return (
    activities.find((activity) => String(activity?.activityId) === String(activityId)) || null
  )
}

function scheduledPlaceIds(plan) {
  const ids = new Set()
  for (const day of Array.isArray(plan?.days) ? plan.days : []) {
    for (const activity of Array.isArray(day?.activities) ? day.activities : []) {
      if (activity?.placeId != null) ids.add(String(activity.placeId))
    }
  }
  return ids
}

function sameDestination(plan, place) {
  const destination = plan?.destinationId
  if (!destination || !place?.destinationId) return true
  return String(place.destinationId) === String(destination)
}

export function getValidAlternatives(plan, dayNumber, activityId, catalog = [], options = {}) {
  const day = findDay(plan, dayNumber)
  const activity = day ? findActivity(day, activityId, options?.stopIndex ?? null) : null
  if (!activity) return []
  const category = activityCategory(activity)
  if (category === 'other') return []
  const used = scheduledPlaceIds(plan)
  const currentId = String(activity.placeId)
  const startTime = activity.startTime || activity.start

  return (Array.isArray(catalog) ? catalog : [])
    .filter((place) => place && place.id != null)
    .filter((place) => !isNoisyPlace(place))
    .filter((place) => String(place.id) !== currentId)
    .filter((place) => placeCategory(place) === category)
    .filter((place) => sameDestination(plan, place))
    .filter((place) => !used.has(String(place.id)))
    .filter((place) => isPlaceOpenAt(place, startTime))
    .sort((a, b) => {
      const diff = placeRichnessScore(b) - placeRichnessScore(a)
      if (diff !== 0) return diff
      return String(a.name || '').localeCompare(String(b.name || ''))
    })
}

function finiteNumberOrUndefined(value) {
  if (value == null || value === '') return undefined
  const num = Number(value)
  return Number.isFinite(num) ? num : undefined
}

function syncTravelLegsForEditedDay(existingLegs, nextActivities, targetIdx) {
  if (nextActivities.length <= 1) return []
  const prevLegs = Array.isArray(existingLegs) ? existingLegs : []
  const nextLegs = []
  for (let i = 0; i < nextActivities.length - 1; i += 1) {
    const fromPlaceId = String(nextActivities[i]?.placeId || '')
    const toPlaceId = String(nextActivities[i + 1]?.placeId || '')
    const touchesEdited = i === targetIdx - 1 || i === targetIdx
    const existing = prevLegs[i]
    const existingMatches =
      existing &&
      typeof existing === 'object' &&
      (!existing.fromPlaceId || String(existing.fromPlaceId) === fromPlaceId) &&
      (!existing.toPlaceId || String(existing.toPlaceId) === toPlaceId)

    if (!touchesEdited && existingMatches) {
      nextLegs.push(existing)
    } else {
      nextLegs.push({
        fromPlaceId,
        toPlaceId,
        durationMin: null,
        distanceKm: null,
      })
    }
  }
  return nextLegs
}

export function applyStopChange(plan, dayNumber, activityId, alternative, options = {}) {
  if (!plan || !Array.isArray(plan.days)) {
    return { ok: false, error: 'This itinerary cannot be edited.' }
  }
  const day = findDay(plan, dayNumber)
  if (!day) {
    return { ok: false, error: `Day ${dayNumber} was not found in the itinerary.` }
  }
  const activity = findActivity(day, activityId, options?.stopIndex ?? null)
  if (!activity) {
    return { ok: false, error: 'That stop was not found in the itinerary.' }
  }
  if (!alternative || alternative.id == null) {
    return { ok: false, error: 'Choose an alternative place first.' }
  }
  const category = activityCategory(activity)
  if (category === 'other' || placeCategory(alternative) !== category) {
    return { ok: false, error: 'That place is not a valid replacement for this stop.' }
  }
  if (!sameDestination(plan, alternative)) {
    return { ok: false, error: 'That place is outside this trip’s destination.' }
  }
  const used = scheduledPlaceIds(plan)
  used.delete(String(activity.placeId))
  if (used.has(String(alternative.id))) {
    return { ok: false, error: 'That place is already in your itinerary.' }
  }

  const price = alternative.priceVnd
  const altLat = finiteNumberOrUndefined(alternative.latitude ?? alternative.lat)
  const altLng = finiteNumberOrUndefined(alternative.longitude ?? alternative.lng)
  const updatedActivity = {
    ...activity,
    placeId: alternative.id,
    name: alternative.name || activity.name,
    previousPlaceId: activity.placeId,
    cost: price ?? null,
    estimatedCostVnd: price ?? null,
    costStatus: price != null ? alternative.costStatus || 'KNOWN' : 'NO_DATA',
    reason: `Changed by you to ${alternative.name || 'another place'}.`,
  }
  if (altLat !== undefined && altLng !== undefined) {
    updatedActivity.lat = altLat
    updatedActivity.lng = altLng
  } else {
    delete updatedActivity.lat
    delete updatedActivity.lng
    delete updatedActivity.latitude
    delete updatedActivity.longitude
  }

  let editedStopIndex = Number(options?.stopIndex) || null
  const nextDays = plan.days.map((entry) => {
    if (entry !== day) return entry
    const currentActivities = Array.isArray(entry.activities) ? entry.activities : []
    const targetIdx = currentActivities.indexOf(activity)
    if (targetIdx >= 0) editedStopIndex = targetIdx + 1
    const nextActivities = currentActivities.map((item) =>
      item === activity ? updatedActivity : item
    )
    const nextLegs = syncTravelLegsForEditedDay(entry.travelLegs, nextActivities, targetIdx)
    return {
      ...entry,
      activities: nextActivities,
      travelLegs: nextLegs,
    }
  })

  return {
    ok: true,
    plan: { ...plan, days: nextDays },
    activity: updatedActivity,
    stopIndex: editedStopIndex,
  }
}

/**
 * Strip UI-only properties so the payload satisfies backend/app/schemas/candidate_plan.schema.json
 * (which enforces additionalProperties: false at plan, day, activity, and travelLeg levels).
 */
export function toCanonicalCandidatePlan(plan) {
  if (!plan || typeof plan !== 'object') return null
  const rawDays = Array.isArray(plan.days) ? plan.days : []
  const orderedDays = rawDays
    .map((day, index) => ({ day, order: dayOrderNumber(day, index) }))
    .sort((a, b) => a.order - b.order)

  const days = orderedDays.map(({ day }, dayIdx) => {
    const dayNumber = dayOrderNumber(day, dayIdx)
    const rawActivities = Array.isArray(day?.activities) ? day.activities : []
    const activities = rawActivities.map((act, actIdx) => {
      const rawCost = act?.estimatedCostVnd ?? act?.cost
      const numericCost = rawCost == null || rawCost === '' ? null : Number(rawCost)
      const estimatedCostVnd =
        numericCost != null && Number.isFinite(numericCost) && numericCost >= 0
          ? numericCost
          : null
      const costStatus = ['KNOWN', 'UNVERIFIED', 'NO_DATA'].includes(act?.costStatus)
        ? act.costStatus
        : estimatedCostVnd != null
          ? 'KNOWN'
          : 'NO_DATA'
      const rawType = String(act?.type || '').toLowerCase()
      const type = rawType === 'dining' || rawType === 'meal' ? 'dining' : 'sightseeing'
      return {
        activityId: String(act?.activityId || `d${dayNumber}-a${actIdx + 1}`),
        placeId: String(act?.placeId || ''),
        type,
        startTime: String(act?.startTime || act?.start || '09:00'),
        endTime: String(act?.endTime || act?.end || '10:30'),
        estimatedCostVnd,
        costStatus,
        reason: String(act?.reason || 'Selected stop'),
      }
    })

    const rawLegs = Array.isArray(day?.travelLegs) ? day.travelLegs : []
    const travelLegs = []
    for (let i = 0; i < activities.length - 1; i += 1) {
      const fromPlaceId = activities[i].placeId
      const toPlaceId = activities[i + 1].placeId
      const existing =
        rawLegs.find(
          (leg) =>
            leg &&
            String(leg.fromPlaceId || '') === fromPlaceId &&
            String(leg.toPlaceId || '') === toPlaceId
        ) || null
      const durationMin =
        existing?.durationMin != null && Number.isFinite(Number(existing.durationMin))
          ? Math.max(0, Number(existing.durationMin))
          : null
      const distanceKm =
        existing?.distanceKm != null && Number.isFinite(Number(existing.distanceKm))
          ? Math.max(0, Number(existing.distanceKm))
          : null
      travelLegs.push({
        fromPlaceId,
        toPlaceId,
        durationMin,
        distanceKm,
      })
    }

    return {
      dayNumber,
      date: String(day?.date || '2026-01-01'),
      activities,
      travelLegs,
    }
  })

  const canonical = {
    planId: String(plan.planId || plan.id || 'plan-1'),
    title: String(plan.title || 'Itinerary'),
    destinationId: String(plan.destinationId || ''),
    days,
    missingData: Array.isArray(plan.missingData) ? plan.missingData.map(String) : [],
    assumptions: Array.isArray(plan.assumptions) ? plan.assumptions.map(String) : [],
  }

  for (const optionalKey of ['hotelId', 'theme', 'differenceSummary']) {
    if (Object.hasOwn(plan, optionalKey)) {
      const val = plan[optionalKey]
      canonical[optionalKey] =
        typeof val === 'string' && val.trim().length > 0 ? val.trim() : null
    }
  }

  return canonical
}
