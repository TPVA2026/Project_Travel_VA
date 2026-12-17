// Rules for swapping one stop. The backend evaluator (M4) is the only judge of
// opening hours, budget and travel; this module reads its reasons, it does not re-derive them.
import { applyStopChange, findActivity, findDay } from './itineraryEdit.js'

const TRAVEL_CODES = new Set(['TRANSFER_GAP', 'TRAVEL_LIMIT'])

const reasonsOf = (evaluation) => (Array.isArray(evaluation?.reasons) ? evaluation.reasons : [])

/** Identity of a too-far problem: one leg, or one day's travel total. Null for anything else. */
export function travelIssueKey(reason) {
  if (reason?.status !== 'INFEASIBLE' || !TRAVEL_CODES.has(reason.code)) return null
  if (reason.fromPlaceId && reason.toPlaceId) return `${reason.fromPlaceId}>${reason.toPlaceId}`
  if (reason.dayNumber != null) return `day:${reason.dayNumber}`
  return null
}

/** Plan status once the traveler has accepted some too-far legs. Nothing else can be accepted. */
export function statusWithAcceptedTravel(evaluation, acceptedKeys = []) {
  const status = evaluation?.status
  if (status !== 'INFEASIBLE') return status === 'FEASIBLE' ? 'FEASIBLE' : 'UNVERIFIED'
  const accepted = new Set(acceptedKeys)
  const reasons = reasonsOf(evaluation)
  const blocking = reasons.filter((reason) => reason?.status === 'INFEASIBLE')
  if (blocking.length === 0 || blocking.some((reason) => !accepted.has(travelIssueKey(reason)))) {
    return 'INFEASIBLE'
  }
  return reasons.some((reason) => reason?.status === 'UNVERIFIED') ? 'UNVERIFIED' : 'FEASIBLE'
}

function planLegKeys(plan) {
  const keys = new Set()
  for (const day of Array.isArray(plan?.days) ? plan.days : []) {
    const activities = Array.isArray(day?.activities) ? day.activities : []
    for (let i = 1; i < activities.length; i += 1) {
      keys.add(`${activities[i - 1]?.placeId}>${activities[i]?.placeId}`)
    }
  }
  return keys
}

/**
 * Read the evaluation of an edited plan.
 * newKeys: too-far problems caused by the new place, which the traveler may accept.
 * carriedKeys: problems accepted in an earlier edit that are still in the plan.
 */
export function reviewReplacement({ evaluation, editedPlan, dayNumber, placeId, acceptedKeys = [] }) {
  const id = String(placeId)
  const day = findDay(editedPlan, dayNumber)
  const editedDayKey = `day:${day?.dayNumber ?? day?.day ?? dayNumber}`
  const legs = planLegKeys(editedPlan)
  const carriedKeys = acceptedKeys.filter((key) =>
    key.startsWith('day:') ? key !== editedDayKey : legs.has(key)
  )
  const newReasons = reasonsOf(evaluation).filter((reason) => {
    const key = travelIssueKey(reason)
    if (!key || carriedKeys.includes(key)) return false
    return key === editedDayKey || String(reason.fromPlaceId) === id || String(reason.toPlaceId) === id
  })
  const newKeys = [...new Set(newReasons.map(travelIssueKey))]
  return {
    carriedKeys,
    newKeys,
    newReasons,
    status: statusWithAcceptedTravel(evaluation, carriedKeys),
    statusIfAccepted: statusWithAcceptedTravel(evaluation, [...carriedKeys, ...newKeys]),
  }
}

/** Override record saved with the plan, or null when nothing was accepted. */
export function buildFeasibilityOverride(evaluation, acceptedKeys = []) {
  const accepted = new Set(acceptedKeys)
  const reasons = reasonsOf(evaluation).filter((reason) => accepted.has(travelIssueKey(reason)))
  if (reasons.length === 0) return null
  return {
    source: 'user_confirmation',
    evaluatorStatus: evaluation.status,
    acceptedTravel: [...new Set(reasons.map(travelIssueKey))],
    note: [...new Set(reasons.map((reason) => reason.userMessage || reason.message).filter(Boolean))].join(' '),
    acceptedAt: new Date().toISOString(),
  }
}

function addsToOverBudget(cost, currentCost) {
  if (cost?.status !== 'INFEASIBLE') return false
  if (currentCost?.status !== 'INFEASIBLE') return true
  // The trip was already over budget: keep places that do not make it worse.
  return !(Number(cost.known_total) <= Number(currentCost.known_total))
}

/** null = hide it (closed then, or pushes the trip over budget). Otherwise { curated, notes }. */
export function assessAlternative({ evaluation, editedPlan, dayNumber, activityId, stopIndex, placeId, currentCost }) {
  if (!evaluation) {
    return { curated: false, notes: ['Could not be checked against your schedule and budget.'] }
  }
  const day = findDay(editedPlan, dayNumber)
  const activity = findActivity(day, activityId, stopIndex)
  const path = `days.${editedPlan.days.indexOf(day)}.activities.${day?.activities?.indexOf(activity)}`
  const reasons = reasonsOf(evaluation)
  const here = reasons.filter((reason) => reason?.path === path)
  const cost = evaluation.components?.cost
  if (here.some((reason) => reason.code === 'OUTSIDE_OPENING_HOURS')) return null
  if (addsToOverBudget(cost, currentCost)) return null

  const notes = []
  if (here.some((reason) => reason.code === 'OPENING_HOURS')) notes.push('Opening hours not available.')
  if ((cost?.missing_costs || []).includes(activityId)) notes.push('Price not available.')
  if (cost?.status === 'INFEASIBLE') notes.push('Your trip would still be over budget.')
  for (const reason of here) {
    if (!['OUTSIDE_OPENING_HOURS', 'OPENING_HOURS'].includes(reason.code)) {
      notes.push(reason.userMessage || 'Some details of this place are not confirmed.')
    }
  }
  const { newReasons } = reviewReplacement({ evaluation, editedPlan, dayNumber, placeId })
  for (const reason of newReasons) notes.push(`Far from your route. ${reason.userMessage || ''}`.trim())
  const id = String(placeId)
  const travelUnknown = reasons.some((reason) =>
    reason?.code === 'TRANSFER_GAP' && reason.status === 'UNVERIFIED' &&
    (String(reason.fromPlaceId) === id || String(reason.toPlaceId) === id))
  if (travelUnknown) notes.push('Travel time not available.')
  const unique = [...new Set(notes)]
  return { curated: unique.length === 0, notes: unique }
}

/**
 * Check every restaurant for this slot with the backend evaluator.
 * Each result gets `assessment`; closed and over-budget ones are left out.
 */
export async function assessDiningAlternatives({
  request, plan, dayNumber, activityId, stopIndex = null, alternatives, evaluate,
}) {
  const safeEvaluate = (candidate) =>
    request ? Promise.resolve().then(() => evaluate(request, candidate)).catch(() => null) : Promise.resolve(null)
  const current = plan?.evaluation?.components?.cost ? plan.evaluation : await safeEvaluate(plan)
  const currentCost = current?.components?.cost
  const checked = await Promise.all(alternatives.map(async (place) => {
    const edit = applyStopChange(plan, dayNumber, activityId, place, { stopIndex })
    if (!edit.ok) return null
    const evaluation = await safeEvaluate(edit.plan)
    const assessment = assessAlternative({
      evaluation, editedPlan: edit.plan, dayNumber, activityId, stopIndex, placeId: place.id, currentCost,
    })
    if (!assessment) return null
    const curated = assessment.curated && place.nearCurrentStop === true
    return { ...place, assessment: { ...assessment, curated } }
  }))
  return checked
    .filter(Boolean)
    .sort((a, b) => Number(b.assessment.curated) - Number(a.assessment.curated))
}
