import { displayPlaceName, getCandidateCost, getRoutingEvidence, safeSourceUrl } from './api.js'
import { extractPaceFromRequirements, normalizeTripPace } from '../components/input/travelRequest.js'

// TPVA-94: sightseeing stops per day for each pace, as the trip form describes
// them (Relaxed 4, Balanced 4-5, Packed 5-6). The ranges touch, so a plan that
// sits on a boundary keeps the pace the traveller chose.
const PACE_RANGES = {
  relaxed: { min: 0, max: 4 },
  balanced: { min: 4, max: 5 },
  packed: { min: 5, max: Infinity },
}

const PACE_LABELS = { relaxed: 'Relaxed pace', balanced: 'Balanced pace', packed: 'Packed pace' }

const PACE_PERSONAS = {
  'Relaxed pace': {
    title: 'Relaxed Explorer',
    bestFor: 'Best for a relaxed trip · Lighter daily schedule',
  },
  'Balanced pace': {
    title: 'Balanced Highlights',
    bestFor: 'Best overall balance · Mixes key sights and easy pacing',
  },
  'Packed pace': {
    title: 'Full Experience',
    bestFor: 'Best for seeing more · Covers more ground',
  },
}

/** Pace the traveller picked ('relaxed' | 'balanced' | 'packed'), or null with no request. */
export function selectedPaceFromRequest(request) {
  if (!request || typeof request !== 'object') return null
  const explicit = request.preferences?.pace
  if (explicit) return normalizeTripPace(explicit)
  // The form writes "Trip pace: ..." only for Relaxed/Packed; no note means Balanced.
  return extractPaceFromRequirements(request.additionalRequirements).pace
}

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
    const rawActivities = Array.isArray(day?.activities) ? day.activities : []
    return orderedActivities(day).map((activity, index) => {
      const rawIdx = rawActivities.indexOf(activity)
      return {
        dayNumber,
        stopIndex: (rawIdx >= 0 ? rawIdx : index) + 1,
        activityId: activity?.activityId || activity?.id || `${dayNumber}-${index}`,
        placeId: activity?.placeId == null ? '' : String(activity.placeId),
        name: activity?.name ? String(activity.name) : '',
        type: activity?.type || 'activity',
        startTime: activity?.startTime || activity?.start || '',
        endTime: activity?.endTime || activity?.end || '',
      }
    })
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

/** Average sightseeing stops per day (all stops when none is typed), or null without days. */
export function planSightsPerDay(plan) {
  const dayCount = orderedDays(plan).length
  if (dayCount === 0) return null
  const stops = planStops(plan)
  const typedSightseeing = stops.filter(
    (stop) => stop.type === 'sightseeing' || stop.type === 'attraction'
  )
  const counted = typedSightseeing.length > 0 ? typedSightseeing : stops
  return counted.length / dayCount
}

/**
 * Pace label from the plan's real stops per day.
 *
 * With selectedPace (TPVA-94) a plan inside that pace's range is labelled with
 * the traveller's choice; otherwise the form's ranges decide (under 4 Relaxed,
 * over 5 Packed, else Balanced). Without it the older thresholds are kept.
 */
export function planPaceLabel(plan, selectedPace = null) {
  const avg = planSightsPerDay(plan)
  if (avg == null) return null
  const range = selectedPace ? PACE_RANGES[selectedPace] : null
  if (range) {
    if (avg >= range.min && avg <= range.max) return PACE_LABELS[selectedPace]
    if (avg < PACE_RANGES.balanced.min) return PACE_LABELS.relaxed
    if (avg > PACE_RANGES.balanced.max) return PACE_LABELS.packed
    return PACE_LABELS.balanced
  }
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

function parseHhMm(value) {
  const match = /^(\d{1,2}):(\d{2})/.exec(String(value || '').trim())
  if (!match) return null
  const hours = Number(match[1])
  const mins = Number(match[2])
  if (!Number.isFinite(hours) || !Number.isFinite(mins) || hours < 0 || mins < 0 || mins >= 60) {
    return null
  }
  return hours * 60 + mins
}

export function planTotalActiveMinutes(plan) {
  return planDayStats(plan).reduce((total, day) => {
    const startMin = parseHhMm(day.firstStart)
    const endMin = parseHhMm(day.lastEnd)
    if (startMin != null && endMin != null && endMin > startMin) {
      return total + (endMin - startMin)
    }
    return total
  }, 0)
}

export function planHighlightItems(entry, placesById, max = 3) {
  if (!entry || max <= 0) return []
  const items = []
  const seen = new Set()
  const allStops = (entry.routes || []).flatMap((day) => day.stops || [])

  const pushStop = (stop) => {
    if (items.length >= max || !stop) return
    const cleaned = String(stop.name || '').trim()
    if (!cleaned || cleaned === 'Unnamed stop' || seen.has(cleaned)) return
    seen.add(cleaned)
    const placeId = stop.placeId ? String(stop.placeId) : ''
    const place =
      (placeId && (placesById?.get?.(placeId) || placesById?.[placeId])) || null
    const intro = String(place?.descriptionEn || place?.description || place?.intro || '').trim()
    const url =
      safeSourceUrl(place?.sourceUrl) ||
      safeSourceUrl(place?.googlemapid) ||
      `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
        [cleaned, place?.city || 'Vietnam'].filter(Boolean).join(', ')
      )}`
    items.push({ placeId, name: cleaned, intro, url })
  }

  for (const name of entry.uniqueNames || []) {
    if (items.length >= max) break
    const cleaned = String(name || '').trim()
    if (!cleaned) continue
    const match =
      allStops.find((stop) => stop.unique && String(stop.name || '').trim() === cleaned) ||
      allStops.find((stop) => String(stop.name || '').trim() === cleaned) ||
      { placeId: '', name: cleaned }
    pushStop(match)
  }
  for (const stop of allStops) {
    if (items.length >= max) break
    if (stop.unique) pushStop(stop)
  }
  for (const stop of allStops) {
    if (items.length >= max) break
    if (stop.type === 'sightseeing' || stop.type === 'attraction') {
      pushStop(stop)
    }
  }
  for (const stop of allStops) {
    if (items.length >= max) break
    pushStop(stop)
  }
  return items
}

export function planHighlights(entry, max = 3) {
  if (!entry || max <= 0) return []
  const highlights = []
  const seen = new Set()
  const pushName = (name) => {
    if (highlights.length >= max) return
    const cleaned = String(name || '').trim()
    if (!cleaned || cleaned === 'Unnamed stop' || seen.has(cleaned)) return
    seen.add(cleaned)
    highlights.push(cleaned)
  }

  for (const name of entry.uniqueNames || []) {
    pushName(name)
  }

  const allStops = (entry.routes || []).flatMap((day) => day.stops || [])
  for (const stop of allStops) {
    if (highlights.length >= max) break
    if (stop.type === 'sightseeing' || stop.type === 'attraction') {
      pushName(stop.name)
    }
  }
  for (const stop of allStops) {
    if (highlights.length >= max) break
    pushName(stop.name)
  }
  return highlights
}

function personaSortScore(entry) {
  return (entry.totalStops * 1000) + planTotalActiveMinutes(entry.plan) + entry.index
}

function oneDecimal(value) {
  return String(Math.round(value * 10) / 10)
}

function planFacts(entry) {
  const days = orderedDays(entry.plan).length || 1
  const sights = planSightsPerDay(entry.plan)
  const hours = planTotalActiveMinutes(entry.plan) / 60 / days
  const parts = []
  if (sights != null) parts.push(`${oneDecimal(sights)} ${sights === 1 ? 'sight' : 'sights'} a day`)
  if (hours > 0) parts.push(`~${oneDecimal(hours)}h out a day`)
  return { hours, text: parts.join(', ') }
}

function knownCompleteCost(entry) {
  const cost = getCandidateCost(entry.candidate)
  return cost.complete && Number.isFinite(Number(cost.knownTotal)) ? Number(cost.knownTotal) : null
}

/** Real differences inside a group of plans with the same pace label. */
function groupQualifiers(group) {
  const costs = group.map(knownCompleteCost)
  const allPriced = costs.every((cost) => cost != null)
  const cheapest = allPriced ? Math.min(...costs) : null
  const cheapestCount = costs.filter((cost) => cost === cheapest).length
  const hours = group.map((entry) => planFacts(entry).hours)
  const fewest = Math.min(...hours)
  const most = Math.max(...hours)

  return group.map((entry, i) => {
    const options = []
    if (allPriced && costs[i] === cheapest && cheapestCount === 1) {
      options.push({ key: 'cost', short: 'Lowest cost',
        detail: `Lowest known cost of these plans (${cheapest.toLocaleString('en-US')} VND)` })
    }
    if (entry.uniqueNames?.length > 0) {
      options.push({ key: `unique-${entry.index}`, short: `With ${entry.uniqueNames[0]}`,
        detail: `Only option with ${listWithLimit(entry.uniqueNames, 2)}` })
    }
    if (most > fewest && hours[i] === fewest) {
      options.push({ key: 'shorter', short: 'Shorter days', detail: 'Shortest days of these plans' })
    }
    if (most > fewest && hours[i] === most) {
      options.push({ key: 'longer', short: 'Longer days', detail: 'Longest days of these plans' })
    }
    return options
  })
}

function assignSelectedPacePersonas(entries, selectedPace) {
  const chosenLabel = PACE_LABELS[selectedPace]
  const chosenName = chosenLabel.replace(' pace', '')
  const groups = new Map()

  for (const entry of entries) {
    const label = PACE_PERSONAS[entry.paceLabel] ? entry.paceLabel : chosenLabel
    const persona = PACE_PERSONAS[label]
    const facts = planFacts(entry).text
    entry.paceMatchesSelection = label === chosenLabel
    entry.personaTitle = persona.title
    if (entry.paceMatchesSelection) {
      entry.bestForLine = `Matches your ${chosenName} pace${facts ? ` · ${facts}` : ''}`
    } else {
      const sights = planSightsPerDay(entry.plan)
      const lighter = sights != null && sights < PACE_RANGES[selectedPace].min
      entry.bestForLine = `${lighter ? 'Lighter' : 'Busier'} than the ${chosenName} pace you chose${facts ? ` · ${facts}` : ''}`
    }
    if (!groups.has(label)) groups.set(label, [])
    groups.get(label).push(entry)
  }

  if (entries.length === 1) {
    entries[0].personaTitle = entries[0].plan?.title || entries[0].personaTitle
    return entries
  }

  // Plans with the same pace get their name from what really sets them apart.
  for (const group of groups.values()) {
    if (group.length < 2) continue
    const used = new Set()
    const qualifiers = groupQualifiers(group)
    group.forEach((entry, i) => {
      const pick = qualifiers[i].find((option) => !used.has(option.key))
      if (pick) used.add(pick.key)
      const short = pick ? pick.short : `Option ${entry.index + 1}`
      entry.personaTitle = `${entry.personaTitle} · ${short}`
      if (pick) entry.bestForLine = `${entry.bestForLine.split(' · ')[0]} · ${pick.detail}`
    })
  }
  return entries
}

/**
 * Card title ("persona") and best-for line for each compared plan.
 *
 * selectedPace (TPVA-94): titles follow each plan's real pace next to the pace
 * the traveller chose, and plans of the same pace are told apart by cost,
 * unique stops or day length. Without it the older relative labels are used.
 */
export function assignPlanPersonas(entries, selectedPace = null) {
  if (!Array.isArray(entries) || entries.length === 0) return entries
  if (selectedPace && PACE_LABELS[selectedPace]) {
    return assignSelectedPacePersonas(entries, selectedPace)
  }

  if (entries.length === 1) {
    const entry = entries[0]
    const pacePersona =
      entry.paceLabel === 'Relaxed pace'
        ? 'Relaxed Explorer'
        : entry.paceLabel === 'Packed pace'
          ? 'Full Experience'
          : 'Balanced Highlights'
    entry.personaTitle = entry.plan?.title || pacePersona
    entry.bestForLine =
      entry.paceLabel === 'Relaxed pace'
        ? 'Best for a relaxed trip · Lighter daily schedule'
        : entry.paceLabel === 'Packed pace'
          ? 'Best for seeing more · Covers more ground'
          : 'Best overall balance · Mixes key sights and easy pacing'
    return entries
  }

  const sorted = [...entries].sort((a, b) => personaSortScore(a) - personaSortScore(b))

  if (entries.length === 2) {
    sorted[0].personaTitle = 'Relaxed Explorer'
    sorted[0].bestForLine = 'Best for a relaxed trip · Lighter daily schedule'
    sorted[1].personaTitle = 'Full Experience'
    sorted[1].bestForLine = 'Best for seeing more · Covers more ground'
    return entries
  }

  sorted[0].personaTitle = 'Relaxed Explorer'
  sorted[0].bestForLine =
    sorted[0].totalStops < sorted[sorted.length - 1].totalStops
      ? 'Best for a relaxed trip · Fewer stops, more breathing room'
      : 'Best for a relaxed trip · Lighter daily hours'

  sorted[1].personaTitle = 'Balanced Highlights'
  sorted[1].bestForLine = 'Best overall balance · Mixes key sights and easy pacing'

  sorted[2].personaTitle = 'Full Experience'
  sorted[2].bestForLine =
    sorted[2].totalStops > sorted[0].totalStops
      ? 'Best for seeing more · Covers the most stops'
      : 'Best for seeing more · Longer sightseeing day'

  for (let i = 3; i < sorted.length; i++) {
    sorted[i].personaTitle = 'Curated Experience'
    sorted[i].bestForLine = 'Tailored mix of sights and local stops'
  }

  return entries
}

export function buildCalmCheckNotes(entry, candidate) {
  const notes = []
  const busyDay = (entry?.dayStats || []).find((day) => day.count >= 5)
  if (busyDay) {
    notes.push({
      title: 'Busy day',
      detail: `Day ${busyDay.dayNumber} has ${busyDay.count} activities. Remove one after choosing if you prefer a slower pace.`,
      tone: 'warn',
    })
  }

  const scheduleStatus = String(candidate?.evaluation?.components?.schedule?.status || '').toUpperCase()
  if (scheduleStatus === 'INFEASIBLE' || scheduleStatus === 'FAIL') {
    notes.push({
      title: 'Limited flexibility',
      detail: 'Some stop times or opening hours conflict — check the timeline in details.',
      tone: 'danger',
    })
  } else if (scheduleStatus && scheduleStatus !== 'FEASIBLE' && scheduleStatus !== 'PASS') {
    notes.push({
      title: 'Limited flexibility',
      detail: 'Some opening hours could not be confirmed automatically — review stop hours in details.',
      tone: 'neutral',
    })
  }

  const cost = getCandidateCost(candidate)
  if (!cost.complete) {
    notes.push({
      title: 'Needs review',
      detail: 'Some ticket, dining, or transport prices are unverified and left out of known costs.',
      tone: 'neutral',
    })
  } else if (cost.estimated) {
    notes.push({
      title: 'Estimated prices',
      detail: 'The total uses estimated ticket, meal, hotel or transport prices from the dataset, not booking quotes. Check them before you book.',
      tone: 'neutral',
    })
  }

  const routing = getRoutingEvidence(candidate)
  if (routing?.available && routing.total > 0 && routing.unverified === 0) {
    notes.push({
      title: 'Route verified',
      detail: `Route: ${routing.verified}/${routing.total} legs verified.`,
      tone: 'ok',
    })
  } else if (routing?.available && routing.total > 0) {
    notes.push({
      title: 'Needs review',
      detail: `Route: ${routing.verified}/${routing.total} legs verified — remaining travel times are estimated.`,
      tone: 'neutral',
    })
  } else {
    notes.push({
      title: 'Needs review',
      detail: 'Some travel times are estimated — review the route map in details.',
      tone: 'neutral',
    })
  }

  return notes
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
        ? `${cost.estimated ? 'Est. total' : 'Total'} ${Number(cost.knownTotal).toLocaleString('en-US')} VND`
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

export function compareCandidatePlans(candidates, placesById, request = null) {
  const selectedPace = selectedPaceFromRequest(request)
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
      paceLabel: planPaceLabel(plan, selectedPace),
      paceMatchesSelection: null,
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
      highlights: [],
      highlightItems: [],
      personaTitle: '',
      bestForLine: '',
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
    entry.highlightItems = planHighlightItems(entry, placesById, 3)
    entry.highlights = entry.highlightItems.map((item) => item.name)
  }

  assignPlanPersonas(entries, selectedPace)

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
