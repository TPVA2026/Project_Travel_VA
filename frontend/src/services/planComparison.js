import { displayPlaceName, getCandidateCost, getRoutingEvidence } from './api.js'

export function candidateKey(candidate) {
  return String(candidate?.planId || candidate?.plan?.planId || '')
}

function orderedActivities(day) {
  return (Array.isArray(day?.activities) ? [...day.activities] : []).sort((a, b) =>
    String(a?.startTime || '').localeCompare(String(b?.startTime || ''))
  )
}

function orderedDays(plan) {
  return (Array.isArray(plan?.days) ? [...plan.days] : []).sort(
    (a, b) => (Number(a?.dayNumber) || 0) - (Number(b?.dayNumber) || 0)
  )
}

export function planStops(plan) {
  return orderedDays(plan).flatMap((day, dayIndex) => {
    const dayNumber = Number(day?.dayNumber ?? day?.day) || dayIndex + 1
    return orderedActivities(day).map((activity, index) => ({
      dayNumber,
      activityId: activity?.activityId || activity?.id || `${dayNumber}-${index}`,
      placeId: activity?.placeId == null ? '' : String(activity.placeId),
      name: activity?.name ? String(activity.name) : '',
      type: activity?.type || 'activity',
      startTime: activity?.startTime || activity?.start || '',
      endTime: activity?.endTime || activity?.end || '',
    }))
  })
}

export function planRoutes(plan, placesById) {
  const byDay = new Map()
  for (const stop of planStops(plan)) {
    if (!byDay.has(stop.dayNumber)) byDay.set(stop.dayNumber, [])
    byDay.get(stop.dayNumber).push({
      ...stop,
      name: displayPlaceName(stop.placeId, placesById, stop.name || null) || 'Unnamed stop',
      unique: false,
    })
  }
  return [...byDay.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([dayNumber, stops]) => ({ dayNumber, stops }))
}

export function planPaceLabel(plan) {
  const days = orderedDays(plan)
  const dayCount = days.length
  if (dayCount === 0) return null
  const stops = planStops(plan)
  const typedSightseeing = stops.filter(
    (stop) => stop.type === 'sightseeing' || stop.type === 'attraction'
  )
  const counted = typedSightseeing.length > 0 ? typedSightseeing : stops
  const avg = counted.length / dayCount
  if (avg <= 3.5) return 'Relaxed pace'
  if (avg <= 4.5) return 'Balanced pace'
  return 'Packed pace'
}

export function routeSequence(plan) {
  return planStops(plan)
    .map((stop) => stop.placeId)
    .filter(Boolean)
}

export function planDayStats(plan) {
  return orderedDays(plan).map((day, index) => {
    const stops = orderedActivities(day)
    return {
      dayNumber: Number(day?.dayNumber) || index + 1,
      count: stops.length,
      firstStart: stops[0]?.startTime || '',
      lastEnd: stops[stops.length - 1]?.endTime || '',
    }
  })
}

export function planMix(plan) {
  const stops = planStops(plan)
  return {
    sights: stops.filter(
      (stop) => stop.type === 'sightseeing' || stop.type === 'attraction'
    ).length,
    meals: stops.filter(
      (stop) => stop.type === 'dining' || stop.type === 'meal'
    ).length,
    total: stops.length,
  }
}

function activeDayWindow(dayStats) {
  const starts = dayStats.map((day) => day.firstStart).filter(Boolean).sort()
  const ends = dayStats.map((day) => day.lastEnd).filter(Boolean).sort()
  if (starts.length === 0 || ends.length === 0) return ''
  return `${starts[0]}–${ends[ends.length - 1]}`
}

function buildDifferenceBullets(entry, others) {
  const bullets = []
  if (others.length > 0) {
    if (entry.uniqueNames.length > 0) {
      bullets.push(`Unique stops: ${listWithLimit(entry.uniqueNames, 2)}`)
    } else if (entry.differenceType === 'order') {
      const sameStops = others.find((other) => other.placeSet === entry.placeSet)
      if (sameStops) {
        bullets.push(`Reorders stops vs Option ${sameStops.index + 1}`)
      }
    } else if (entry.differenceType === 'same') {
      const sameRoute = others.find((other) => other.sequence === entry.sequence)
      if (sameRoute) {
        bullets.push(`Same stop order as Option ${sameRoute.index + 1}`)
      }
    } else {
      const days = entry.dayStats.length || 1
      bullets.push(`Different stop mix across ${days} ${days === 1 ? 'day' : 'days'}`)
    }
  }

  const mixText = `${entry.mix.sights} ${entry.mix.sights === 1 ? 'sight' : 'sights'} · ${entry.mix.meals} ${entry.mix.meals === 1 ? 'meal' : 'meals'}`
  const window = activeDayWindow(entry.dayStats)
  bullets.push(window ? `${mixText} · ${window}` : mixText)

  const cost = getCandidateCost(entry.candidate)
  const routing = getRoutingEvidence(entry.candidate)
  const costText =
    cost.knownTotal != null && (cost.complete || cost.knownTotal > 0)
      ? cost.complete
        ? `Total ${Number(cost.knownTotal).toLocaleString('en-US')} VND`
        : `Known ${Number(cost.knownTotal).toLocaleString('en-US')} VND (partial)`
      : 'Costs unverified'
  const legsText =
    routing.available && routing.total > 0
      ? `${routing.verified}/${routing.total} legs verified`
      : 'Legs unverified'
  bullets.push(`${costText} · ${legsText}`)

  return bullets.slice(0, 3)
}

function pickLeadPlaceId(entry, usedLeadPlaceIds) {
  const sightseeingSet = new Set(entry.sightseeingPlaceIds)
  const uniqueSightIds = entry.uniquePlaceIds.filter((id) => sightseeingSet.has(id))
  const candidates = [
    ...uniqueSightIds,
    ...entry.uniquePlaceIds,
    ...entry.sightseeingPlaceIds,
    ...entry.placeIds,
  ]
  const unused = candidates.find((id) => id && !usedLeadPlaceIds.has(id))
  if (unused) {
    usedLeadPlaceIds.add(unused)
    return unused
  }
  const pool = entry.sightseeingPlaceIds.length > 0 ? entry.sightseeingPlaceIds : entry.placeIds
  if (pool.length === 0) return ''
  const rotated = pool[entry.index % pool.length]
  if (rotated) usedLeadPlaceIds.add(rotated)
  return rotated
}

function listWithLimit(items, max = 3) {
  if (items.length <= max) return items.join(', ')
  return `${items.slice(0, max).join(', ')} and ${items.length - max} more`
}

function differenceCopy(entry, others) {
  if (entry.uniqueNames.length > 0) {
    const count = entry.uniqueNames.length
    return {
      type: 'unique',
      text: `Adds ${count === 1 ? 'a stop' : `${count} stops`} no other plan includes: ${listWithLimit(entry.uniqueNames)}.`,
    }
  }

  const sameRoute = others.find((other) => other.sequence === entry.sequence)
  if (sameRoute) {
    return {
      type: 'same',
      text: `Follows the same route as Option ${sameRoute.index + 1}; check the day timing and warnings.`,
    }
  }

  const sameStops = others.find((other) => other.placeSet === entry.placeSet)
  if (sameStops) {
    return {
      type: 'order',
      text: `Uses the same stops as Option ${sameStops.index + 1}, but in a different order.`,
    }
  }

  return {
    type: 'mix',
    text: 'Uses a different mix of stops from the other plans.',
  }
}

export function compareCandidatePlans(candidates, placesById) {
  const entries = (Array.isArray(candidates) ? candidates : []).map((candidate, index) => {
    const plan = candidate?.plan || {}
    const stops = planStops(plan)
    const fallbackByPlaceId = new Map()
    for (const stop of stops) {
      if (stop.placeId && stop.name && !fallbackByPlaceId.has(stop.placeId)) {
        fallbackByPlaceId.set(stop.placeId, stop.name)
      }
    }
    const placeIds = [...new Set(stops.map((stop) => stop.placeId).filter(Boolean))]
    const sightseeingPlaceIds = [
      ...new Set(
        stops
          .filter((stop) => stop.type === 'sightseeing' || stop.type === 'attraction')
          .map((stop) => stop.placeId)
          .filter(Boolean)
      ),
    ]
    const dayStats = planDayStats(plan)
    return {
      index,
      id: candidateKey(candidate) || `candidate-${index}`,
      candidate,
      plan,
      routes: planRoutes(plan, placesById),
      dayStats,
      mix: planMix(plan),
      paceLabel: planPaceLabel(plan),
      placeIds,
      sightseeingPlaceIds,
      leadPlaceId: '',
      fallbackByPlaceId,
      placeNames: placeIds.map((id) => displayPlaceName(id, placesById, fallbackByPlaceId.get(id) || null) || id),
      placeSet: placeIds.slice().sort().join('|'),
      sequence: stops.map((stop) => stop.placeId).filter(Boolean).join(' > '),
      uniquePlaceIds: [],
      uniqueNames: [],
      difference: '',
      differenceType: '',
      differenceBullets: [],
      stops,
      totalStops: stops.length,
    }
  })

  const usedLeadPlaceIds = new Set()

  for (const entry of entries) {
    const others = entries.filter((other) => other !== entry)
    if (others.length > 0) {
      const otherSets = others.map((other) => new Set(other.placeIds))
      const uniquePlaceIds = entry.placeIds.filter(
        (id) => !otherSets.some((set) => set.has(id))
      )
      entry.uniquePlaceIds = uniquePlaceIds
      entry.uniqueNames = uniquePlaceIds.map(
        (id) => displayPlaceName(id, placesById, entry.fallbackByPlaceId.get(id) || null) || id
      )
      const difference = differenceCopy(entry, others)
      entry.difference = difference.text
      entry.differenceType = difference.type

      const unique = new Set(uniquePlaceIds)
      entry.routes = entry.routes.map((day) => ({
        ...day,
        stops: day.stops.map((stop) => ({ ...stop, unique: unique.has(stop.placeId) })),
      }))
    }

    entry.leadPlaceId = pickLeadPlaceId(entry, usedLeadPlaceIds)
    entry.differenceBullets = buildDifferenceBullets(entry, others)
  }

  return entries
}

export function sharedDestination(entries) {
  const ids = [
    ...new Set(
      entries
        .map((entry) => entry.plan?.destinationId)
        .filter((id) => id != null && String(id).trim())
    ),
  ]
  return ids.length === 1 ? String(ids[0]) : ''
}
