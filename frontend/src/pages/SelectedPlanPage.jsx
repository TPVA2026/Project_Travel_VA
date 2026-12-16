import { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import {
  fetchPlanById,
  fetchSavedTrip,
  getSelectedPlanId,
  selectPlan,
  updateSavedTrip,
  setSelectedPlan,
  clearSelectedPlan,
  evaluateCandidatePlan,
  persistEditedCandidateInSession,
  groupEvaluationReasons,
  normalizeCandidateStatus,
  fmtMoney,
  collectPlaceIds,
  collectActivitySources,
  fetchPlaceCatalog,
  fetchDestinationPlaceCatalog,
  indexPlaces,
  createNameResolver,
} from '../services/api.js'
import * as planSelection from '../services/planSelection.js'
import { updatePipelineSessionCandidate } from '../services/pipelineSession.js'
import {
  formatMissingCostList,
  getPlanEstimate,
  getTripChecklistItems,
} from '../services/tripEstimate.js'
import {
  applyStopChange,
  buildStopKey,
  getValidAlternatives,
  isCuratedPlace,
} from '../services/itineraryEdit.js'
import { resolvePlaceCoords } from '../data/curatedPlaceCoords.js'
import ItineraryTimeline from '../components/itinerary/ItineraryTimeline.jsx'
import ItineraryMap from '../components/itinerary/ItineraryMap.jsx'
import PlacesQuickView from '../components/itinerary/PlacesQuickView.jsx'
import StopAlternativesDialog from '../components/itinerary/StopAlternativesDialog.jsx'
import EstimatedTripTotal from '../components/itinerary/EstimatedTripTotal.jsx'
import EstimateDetails from '../components/itinerary/EstimateDetails.jsx'
import TripServices from '../components/itinerary/TripServices.jsx'
import TripChecklist from '../components/itinerary/TripChecklist.jsx'
import TripProgress from '../components/TripProgress.jsx'
import Loading from '../components/common/Loading.jsx'
import ErrorMessage from '../components/common/ErrorMessage.jsx'
import Icon from '../components/common/Icon.jsx'
import Fireworks from '../components/common/Fireworks.jsx'
import {
  getDestinationImage,
  getDestinationLabel,
} from '../services/destinationImages.js'
import { useAuth } from '../auth/AuthContext.jsx'
import { SAMPLE_WELCOME_PLAN, SAMPLE_WELCOME_REQUEST } from '../data/sampleWelcomePlan.js'

const STATUS_LABEL = {
  FEASIBLE: 'Feasible',
  INFEASIBLE: 'Not feasible',
  UNVERIFIED: 'Unverified',
}

const STATUS_EXPLANATION = {
  FEASIBLE: 'All checked schedule, route, and budget constraints pass.',
  INFEASIBLE: 'Breaks one or more trip constraints.',
  UNVERIFIED: 'Needs review — some prices or travel times are unverified.',
}

const NON_CURATED_DISTANCE_WARN_KM = 2

function haversineKm(aLat, aLng, bLat, bLng) {
  const toRad = (v) => (v * Math.PI) / 180
  const R = 6371
  const dLat = toRad(bLat - aLat)
  const dLng = toRad(bLng - aLng)
  const lat1 = toRad(aLat)
  const lat2 = toRad(bLat)
  const h =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) * Math.sin(dLng / 2)
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)))
}

function getPlanStopCoords(plan, placesById) {
  const out = []
  const days = Array.isArray(plan?.days) ? plan.days : []
  for (const day of days) {
    const activities = Array.isArray(day?.activities) ? day.activities : []
    for (const act of activities) {
      const place = placesById?.get?.(String(act?.placeId)) || placesById?.[act?.placeId] || null
      const coords = resolvePlaceCoords(act?.placeId, place, act, plan?.destinationId)
      if (!coords) continue
      out.push({
        placeId: String(act?.placeId || ''),
        name: place?.name || act?.name || 'A stop',
        lat: coords.lat,
        lng: coords.lng,
      })
    }
  }
  return out
}

function getDistanceWarningForAlternative(plan, placesById, alternative) {
  if (!alternative) return null
  const id = String(alternative?.id || '').trim().toUpperCase()
  if (!id || !id.startsWith('OTM_')) return null
  const altCoords = resolvePlaceCoords(alternative.id, alternative, null, plan?.destinationId)
  if (!altCoords) return null
  const stops = getPlanStopCoords(plan, placesById).filter((s) => s.placeId !== String(alternative.id))
  if (stops.length === 0) return null

  let nearest = null
  let sum = 0
  for (const stop of stops) {
    const d = haversineKm(altCoords.lat, altCoords.lng, stop.lat, stop.lng)
    sum += d
    if (!nearest || d < nearest.distanceKm) nearest = { distanceKm: d, name: stop.name }
  }
  const avgKm = sum / stops.length
  const distanceKm = Math.min(nearest?.distanceKm ?? avgKm, avgKm)
  if (!Number.isFinite(distanceKm) || distanceKm < NON_CURATED_DISTANCE_WARN_KM) return null
  return {
    distanceKm,
    referenceName: nearest?.name || '',
  }
}

function readSessionRequest() {
  try {
    const raw = window.sessionStorage?.getItem('tpva-travel-request')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function orderScheduleDays(days) {
  if (!Array.isArray(days)) return []
  return days
    .map((day, index) => ({ day, order: Number(day?.day ?? day?.dayNumber) || index + 1 }))
    .sort((a, b) => a.order - b.order)
    .map((entry, index) => ({ ...entry.day, day: index + 1, dayNumber: index + 1 }))
}

export default function SelectedPlanPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const queryId = params.get('id')
  const savedTripId = params.get('trip')
  const isSampleView = params.get('sample') === 'hue'
  const isMyTripsView = Boolean(savedTripId) || params.get('from') === 'my-trips'
  const storedId = getSelectedPlanId()
  const [activePlanId, setActivePlanId] = useState(
    () => (isSampleView ? SAMPLE_WELCOME_PLAN.planId : savedTripId || queryId || storedId || null)
  )

  const [plan, setPlan] = useState(null)
  const [loading, setLoading] = useState(Boolean(activePlanId))
  const [error, setError] = useState(null)
  const [isChosen, setIsChosen] = useState(false)
  const [copyFeedback, setCopyFeedback] = useState(false)
  const [copyError, setCopyError] = useState('')
  const [actionMessage, setActionMessage] = useState('')
  const [banner, setBanner] = useState(null)

  const [activeScheduleDay, setActiveScheduleDay] = useState('all')
  const [hoveredStopKey, setHoveredStopKey] = useState(null)
  const fetchedPlaceIdsRef = useRef(new Set())
  const [pinnedStopKey, setPinnedStopKey] = useState(null)
  const [celebrate, setCelebrate] = useState(false)
  const [placesById, setPlacesById] = useState(() => new Map())
  const [placeCatalogError, setPlaceCatalogError] = useState(null)
  const [checkedChecklist, setCheckedChecklist] = useState({})
  const checklistRef = useRef(null)
  const scheduleColRef = useRef(null)
  const mapColRef = useRef(null)
  const mountedRef = useRef(true)

  const [editTarget, setEditTarget] = useState(null)
  const [editStatus, setEditStatus] = useState('idle')
  const [editError, setEditError] = useState('')
  const [editToast, setEditToast] = useState(null)
  const [revalidationNotice, setRevalidationNotice] = useState(null)
  const [editDistanceWarning, setEditDistanceWarning] = useState(null)
  const [editInfeasibleWarning, setEditInfeasibleWarning] = useState(null)
  const editTimerRef = useRef(null)
  const hoverLockRef = useRef({ locked: false, x: null, y: null })

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  useEffect(() => {
    const onPointerMove = (event) => {
      const lock = hoverLockRef.current
      if (!lock.locked) return
      if (lock.x == null || lock.y == null) {
        lock.x = event.clientX
        lock.y = event.clientY
        return
      }
      const dx = event.clientX - lock.x
      const dy = event.clientY - lock.y
      if (dx * dx + dy * dy >= 36) {
        hoverLockRef.current = { locked: false, x: null, y: null }
      }
    }
    window.addEventListener('pointermove', onPointerMove, { passive: true })
    return () => window.removeEventListener('pointermove', onPointerMove)
  }, [])

  const estimate = useMemo(() => getPlanEstimate(plan), [plan])
  const checklistItems = useMemo(() => getTripChecklistItems(plan), [plan])
  const checklistStorageKey = plan?.planId || plan?.id
    ? `tpva_trip_checklist:${plan.planId || plan.id}`
    : null

  useEffect(() => {
    const requestedId = isSampleView ? SAMPLE_WELCOME_PLAN.planId : savedTripId || queryId
    if (requestedId && requestedId !== activePlanId) setActivePlanId(requestedId)
  }, [isSampleView, savedTripId, queryId, activePlanId])

  useEffect(() => {
    setPlacesById(new Map())
    fetchedPlaceIdsRef.current = new Set()
    setRevalidationNotice(null)
  }, [activePlanId])

  const planPlaceIdsKey = useMemo(
    () => collectPlaceIds(plan).slice().sort().join('|'),
    [plan]
  )
  const planDestinationId = plan?.destinationId || ''

  useEffect(() => {
    if (!planPlaceIdsKey) return undefined
    const missingIds = planPlaceIdsKey
      .split('|')
      .filter((id) => id && !fetchedPlaceIdsRef.current.has(id))
    if (!missingIds.length) return undefined
    let cancelled = false
    setPlaceCatalogError(null)
    fetchPlaceCatalog({ ids: missingIds, destination: planDestinationId || undefined })
      .then((places) => {
        if (cancelled) return
        missingIds.forEach((id) => fetchedPlaceIdsRef.current.add(id))
        const indexed = indexPlaces(places)
        setPlacesById((previous) => {
          const next = new Map(previous)
          for (const [id, place] of indexed.entries()) {
            next.set(id, place)
          }
          return next
        })
      })
      .catch(() => {
        if (!cancelled) setPlaceCatalogError('Could not load place names. Reload the page to try again.')
      })
    return () => {
      cancelled = true
    }
  }, [planPlaceIdsKey, planDestinationId])

  useEffect(() => {
    if (!checklistStorageKey) {
      setCheckedChecklist({})
      return
    }
    try {
      const raw = window.localStorage.getItem(checklistStorageKey)
      const parsed = raw ? JSON.parse(raw) : {}
      const allowed = new Set(checklistItems.map((item) => item.key))
      const next = {}
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        for (const [key, value] of Object.entries(parsed)) {
          if (allowed.has(key) && value === true) next[key] = true
        }
      }
      setCheckedChecklist(next)
    } catch {
      setCheckedChecklist({})
    }
  }, [checklistStorageKey, checklistItems])

  const loadPlan = useCallback(async () => {
    if (!activePlanId) {
      setLoading(false)
      setPlan(null)
      return
    }

    setLoading(true)
    setError(null)
    try {
      let response
      if (isSampleView) {
        response = {
          data: {
            ...SAMPLE_WELCOME_PLAN,
            request: SAMPLE_WELCOME_REQUEST,
          },
        }
      } else if (savedTripId) {
        const localTrip = planSelection.getLocalTrips?.().find(
          (trip) => String(trip.id) === String(savedTripId)
        )
        const validLocalPlan =
          localTrip?.selectedPlan &&
          typeof localTrip.selectedPlan === 'object' &&
          !Array.isArray(localTrip.selectedPlan) &&
          Array.isArray(localTrip.selectedPlan.days)
            ? localTrip.selectedPlan
            : null
        if (validLocalPlan) {
          response = {
            data: {
              ...validLocalPlan,
              ...(validLocalPlan.request || localTrip.request
                ? { request: validLocalPlan.request || localTrip.request }
                : {}),
              savedTripId: localTrip.savedTripId ?? validLocalPlan.savedTripId,
            },
          }
        } else if (!user) {
          navigate('/signin', { state: { from: `/selected?trip=${encodeURIComponent(savedTripId)}` } })
          setPlan(null)
          return
        } else {
          response = await fetchSavedTrip(savedTripId).then((trip) => ({
            data: { ...trip.itinerary, savedTripId: trip.id },
          }))
        }
      } else {
        response = await fetchPlanById(activePlanId)
      }
      if (!mountedRef.current) return
      setPlan(response.data)
      setActiveScheduleDay('all')
      setHoveredStopKey(null)
      setPinnedStopKey(null)
      const currentSelected = getSelectedPlanId()
      setIsChosen(
        !isSampleView &&
          (Boolean(savedTripId) ||
            currentSelected === response.data.id ||
            currentSelected === response.data.planId)
      )
    } catch (err) {
      if (!mountedRef.current) return
      setError(err?.message || `Failed to load itinerary details for ID "${activePlanId}".`)
      setPlan(null)
    } finally {
      if (mountedRef.current) setLoading(false)
    }
  }, [activePlanId, isSampleView, navigate, savedTripId, user])

  useEffect(() => {
    loadPlan()
  }, [loadPlan])

  useEffect(() => {
    if (!banner) return undefined
    const timer = window.setTimeout(() => setBanner(null), 5000)
    return () => window.clearTimeout(timer)
  }, [banner])

  useEffect(() => {
    if (!editToast || editToast.kind === 'updating') return undefined
    const timer = window.setTimeout(() => setEditToast(null), 4000)
    return () => window.clearTimeout(timer)
  }, [editToast])

  useEffect(
    () => () => {
      if (editTimerRef.current) window.clearTimeout(editTimerRef.current)
    },
    []
  )

  const handleToggleChoose = async () => {
    if (!plan) return
    setActionMessage('')
    try {
      if (user) {
        const selection = await selectPlan(plan)
        const savedPlan = { ...plan, savedTripId: selection.trip.id }
        setPlan(savedPlan)
        planSelection.saveCurrentTripSnapshot?.({
          selectedPlan: savedPlan,
          savedTripId: selection.trip.id,
        })
      } else {
        setSelectedPlan(plan)
        planSelection.saveCurrentTripSnapshot?.({ selectedPlan: plan })
      }
      setIsChosen(true)
      setCelebrate(true)
      setBanner({ kind: 'saved' })
    } catch (err) {
      setActionMessage(err?.message || 'Could not save this trip.')
    }
  }

  const handleRemove = () => {
    if (!plan) return
    try {
      clearSelectedPlan()
      setIsChosen(false)
      setActionMessage('')
      setBanner({ kind: 'removed' })
    } catch {
      setActionMessage('Could not remove this plan from your trip.')
    }
  }

  const handleCopySummary = async () => {
    if (!plan) return
    const statusLabel = STATUS_LABEL[plan.status] || plan.status
    const destinationLabel =
      getDestinationLabel(plan.destinationId, plan.destination, plan.title) ||
      plan.destination ||
      ''
    const amount = (value, empty = 'Not included') => (value == null ? empty : fmtMoney(value))
    const missing = formatMissingCostList(estimate.missingCombined, resolveName)
    const doneCount = checklistItems.filter((item) => checkedChecklist[item.key]).length
    const summaryText = [
      `Your trip to ${destinationLabel || 'your destination'}`,
      `Plan: ${plan.title}`,
      `Status: ${statusLabel}`,
      `Duration: ${dayCount} ${dayCount === 1 ? 'day' : 'days'}`,
      estimate.travelers != null
        ? `Travelers: ${estimate.travelers} ${estimate.travelers === 1 ? 'person' : 'people'}`
        : null,
      '',
      `Estimated trip total: ${estimate.estimatedTotal == null ? 'Estimate unavailable' : fmtMoney(estimate.estimatedTotal)}`,
      'Planning estimate, not a confirmed price. Some costs may be excluded.',
      '',
      'Cost breakdown:',
      `- Stay: ${amount(estimate.stay)}`,
      `- Transport: ${amount(estimate.transport)}`,
      `- ${estimate.diningLabel}: ${amount(estimate.dining)}`,
      `- ${estimate.knownLabel}: ${amount(estimate.knownTotal, 'Not available')}`,
      estimate.budget != null ? `- Your budget: ${fmtMoney(estimate.budget)}` : null,
      '',
      missing.length > 0 ? `Not included in the estimate: ${missing.join(', ')}.` : null,
      missing.length > 0 ? 'Missing data is not the same as free.' : null,
      '',
      `Before you go checklist (${doneCount} of ${checklistItems.length} checked):`,
      ...checklistItems.map(
        (item) => `- [${checkedChecklist[item.key] ? 'x' : ' '}] ${item.title}`
      ),
      '',
      'Your checkmarks track personal preparation only. They do not verify prices, schedules, or travel routes.',
    ]
      .filter((line) => line !== null)
      .join('\n')

    try {
      await navigator.clipboard.writeText(summaryText)
      setCopyError('')
      setCopyFeedback(true)
      setTimeout(() => setCopyFeedback(false), 2500)
    } catch {
      setCopyFeedback(false)
      setCopyError('Could not copy the summary. Check clipboard permissions and try again.')
    }
  }

  const handleToggleChecklist = (itemKey) => {
    setCheckedChecklist((previous) => {
      const next = { ...previous }
      if (next[itemKey]) delete next[itemKey]
      else next[itemKey] = true
      if (checklistStorageKey) {
        try {
          window.localStorage.setItem(checklistStorageKey, JSON.stringify(next))
        } catch {
          // Keep the in-memory state even when storage is unavailable.
        }
      }
      return next
    })
  }

  const persistUpdatedPlan = useCallback(
    async (updatedPlan) => {
      const targetId = updatedPlan?.planId || updatedPlan?.id || activePlanId
      persistEditedCandidateInSession(targetId, updatedPlan, updatedPlan?.evaluation, updatedPlan?.ranking)
      updatePipelineSessionCandidate(targetId, updatedPlan, updatedPlan?.evaluation, updatedPlan?.ranking)

      if (!isChosen || isSampleView) return updatedPlan

      if (savedTripId) {
        if (user && updatedPlan.savedTripId) {
          try {
            const trip = await updateSavedTrip(updatedPlan.savedTripId, updatedPlan)
            const synced = { ...updatedPlan, savedTripId: trip?.id || updatedPlan.savedTripId }
            planSelection.saveCurrentTripSnapshot?.({
              id: savedTripId,
              selectedPlan: synced,
              savedTripId: synced.savedTripId,
              preserveActiveSession: true,
            })
            return synced
          } catch (err) {
            if (mountedRef.current) {
              setActionMessage(err?.message || 'The edit was applied locally but could not sync to cloud.')
            }
          }
        }
        planSelection.saveCurrentTripSnapshot?.({
          id: savedTripId,
          selectedPlan: updatedPlan,
          savedTripId: updatedPlan.savedTripId,
          preserveActiveSession: true,
        })
        return updatedPlan
      }

      if (user) {
        try {
          if (updatedPlan.savedTripId) {
            const trip = await updateSavedTrip(updatedPlan.savedTripId, updatedPlan)
            const synced = { ...updatedPlan, savedTripId: trip?.id || updatedPlan.savedTripId }
            setSelectedPlan(synced)
            planSelection.saveCurrentTripSnapshot?.({
              selectedPlan: synced,
              savedTripId: synced.savedTripId,
            })
            return synced
          }
          const sel = await selectPlan(updatedPlan)
          const synced = { ...updatedPlan, savedTripId: sel.trip.id }
          setSelectedPlan(synced)
          planSelection.saveCurrentTripSnapshot?.({
            selectedPlan: synced,
            savedTripId: sel.trip.id,
          })
          return synced
        } catch (err) {
          setSelectedPlan(updatedPlan)
          planSelection.saveCurrentTripSnapshot?.({
            selectedPlan: updatedPlan,
            savedTripId: updatedPlan.savedTripId,
          })
          if (mountedRef.current) {
            setActionMessage(err?.message || 'The edit was applied locally but could not sync to cloud.')
          }
          return updatedPlan
        }
      }

      setSelectedPlan(updatedPlan)
      planSelection.saveCurrentTripSnapshot?.({ selectedPlan: updatedPlan })
      return updatedPlan
    },
    [activePlanId, isChosen, isSampleView, savedTripId, user]
  )

  const handleEditStop = async (dayNumber, activity, stopIndex = null) => {
    if (!plan || !activity) return
    const currentName = resolveName?.(activity.placeId) || activity.name || 'Unknown place'
    const stopKey = stopIndex != null ? buildStopKey(dayNumber, stopIndex) : null
    setEditError('')
    setEditStatus('idle')
    setEditDistanceWarning(null)
    setEditInfeasibleWarning(null)
    const target = {
      dayNumber,
      stopIndex,
      stopKey,
      activityId: activity.activityId,
      activity,
      currentName,
      alternatives: [],
      loading: true,
    }
    setEditTarget(target)
    try {
      const catalog = await fetchDestinationPlaceCatalog(plan.destinationId)
      const alternatives = getValidAlternatives(
        plan,
        dayNumber,
        activity.activityId,
        catalog,
        { stopIndex }
      ).map((place) => {
        const warning = getDistanceWarningForAlternative(plan, placesById, place)
        return warning ? { ...place, distanceWarningKm: warning.distanceKm } : place
      })

      setEditTarget((current) =>
        current === target ? { ...target, alternatives, loading: false } : current
      )
    } catch {
      setEditTarget((current) =>
        current === target
          ? { ...target, loading: false, loadError: 'Could not load places for this destination.' }
          : current
      )
    }
  }

  const handleCloseEdit = () => {
    if (editStatus === 'updating') return
    setEditTarget(null)
    setEditError('')
    setEditStatus('idle')
    setEditDistanceWarning(null)
    setEditInfeasibleWarning(null)
  }

  const handleConfirmStopChange = async (alternative, options = {}) => {
    if (!plan || !editTarget || !alternative) return

    const { dayNumber, activityId, stopIndex, stopKey } = editTarget
    const previousPlan = plan
    const result = applyStopChange(plan, dayNumber, activityId, alternative, { stopIndex })
    if (!result.ok) {
      setEditStatus('error')
      setEditError(result.error)
      setEditToast({ kind: 'error', message: result.error })
      return
    }

    const effectiveRequest = plan.request || readSessionRequest()
    let acceptedEvaluation = options.acceptedEvaluation || null
    const isNonCurated = !isCuratedPlace(alternative)

    if (!options.acceptedInfeasible) {
      if (isNonCurated) {
        setEditInfeasibleWarning({
          place: alternative,
          evaluation: null,
          groups: [],
          nonCurated: true,
        })
        setEditDistanceWarning(null)
        setEditStatus('idle')
        return
      }

      if (!effectiveRequest) {
        setEditStatus('error')
        setEditError('The original trip details are unavailable, so feasibility cannot be checked.')
        return
      }

      setEditStatus('checking')
      setEditError('')
      try {
        const preflight = await evaluateCandidatePlan(effectiveRequest, result.plan)
        if (!mountedRef.current) return
        if (normalizeCandidateStatus(preflight?.status) === 'INFEASIBLE') {
          const groups = groupEvaluationReasons(
            preflight,
            plan.ranking,
            plan.planId || plan.id
          )
          setEditInfeasibleWarning({
            place: alternative,
            evaluation: preflight,
            groups,
            nonCurated: false,
          })
          setEditDistanceWarning(null)
          setEditStatus('idle')
          return
        }
      } catch (err) {
        if (!mountedRef.current) return
        setEditStatus('error')
        setEditError(err?.message || 'Could not check itinerary feasibility.')
        return
      }
    }

    const warning = getDistanceWarningForAlternative(plan, placesById, alternative)
    if (warning && !options.force) {
      setEditError('')
      setEditDistanceWarning({
        place: alternative,
        ...warning,
      })
      setEditStatus('idle')
      return
    }

    setEditDistanceWarning(null)
    setEditInfeasibleWarning(null)
    setEditStatus('updating')
    setEditError('')
    setEditToast({ kind: 'updating' })
    setPlacesById((previous) => {
      const next = new Map(previous)
      next.set(String(alternative.id), alternative)
      return next
    })

    const targetStopKey = stopKey || buildStopKey(dayNumber, result.stopIndex || stopIndex || 1)
    hoverLockRef.current = { locked: true, x: null, y: null }
    setHoveredStopKey(null)
    setPinnedStopKey(targetStopKey)

    let evaluation = acceptedEvaluation || plan.evaluation || null
    let nextStatus = plan.status || 'UNVERIFIED'
    let failReason = plan.failReason || ''
    let evalError = ''

    if (effectiveRequest && !acceptedEvaluation) {
      try {
        evaluation = await evaluateCandidatePlan(effectiveRequest, result.plan)
        nextStatus = normalizeCandidateStatus(evaluation?.status)
        const infeasibleReason = (Array.isArray(evaluation?.reasons) ? evaluation.reasons : []).find(
          (reason) => reason?.status === 'INFEASIBLE'
        )
        failReason = infeasibleReason?.userMessage || infeasibleReason?.message || ''
      } catch (err) {
        evalError = err?.message || 'Could not re-check constraints with the server.'
      }
    }

    const evaluatorWasInfeasible = normalizeCandidateStatus(evaluation?.status) === 'INFEASIBLE'
    const userAcceptedInfeasible =
      Boolean(options.acceptedInfeasible) &&
      (options.forceAccept || isNonCurated || evaluatorWasInfeasible)
    if (evaluation) nextStatus = normalizeCandidateStatus(evaluation.status)
    if (userAcceptedInfeasible) {
      nextStatus = 'FEASIBLE'
      if (isNonCurated && !options.acceptedEvaluation) {
        evaluation = null
        failReason = ''
      } else {
        const infeasibleReason = (Array.isArray(evaluation?.reasons) ? evaluation.reasons : []).find(
          (reason) => reason?.status === 'INFEASIBLE'
        )
        failReason = infeasibleReason?.userMessage || infeasibleReason?.message || failReason
      }
    }

    if (!mountedRef.current) return

    const updatedPlan = {
      ...result.plan,
      status: nextStatus,
      evaluation,
      feasibilityOverride: userAcceptedInfeasible
        ? {
            source: 'user_confirmation',
            evaluatorStatus: isNonCurated ? 'NON_CURATED' : 'INFEASIBLE',
            acceptedAt: new Date().toISOString(),
          }
        : null,
      failReason,
      missing: (Array.isArray(evaluation?.reasons) ? evaluation.reasons : [])
        .map((reason) => reason?.userMessage || reason?.message || reason?.code)
        .filter(Boolean),
      savedTripId: plan.savedTripId,
    }

    const persistedPlan = await persistUpdatedPlan(updatedPlan)
    if (!mountedRef.current) return

    setPlan(persistedPlan)
    hoverLockRef.current = { locked: true, x: null, y: null }
    setHoveredStopKey(null)
    setPinnedStopKey(targetStopKey)

    const groups = groupEvaluationReasons(
      evaluation,
      persistedPlan.ranking,
      persistedPlan.planId || persistedPlan.id
    )
    const hasConflict =
      userAcceptedInfeasible ||
      nextStatus === 'INFEASIBLE' ||
      groups.some(
        (group) =>
          group.key === 'openingHours' ||
          group.key === 'travelTime' ||
          group.key === 'budget' ||
          group.key === 'schedule'
      ) ||
      Boolean(evalError)

    if (hasConflict) {
      setRevalidationNotice({
        status: nextStatus,
        changedTo: alternative.name,
        groups,
        error: evalError,
        previousPlan,
        stopKey: targetStopKey,
        userAcceptedInfeasible,
      })
    } else {
      setRevalidationNotice(null)
    }

    setEditTarget(null)
    setEditStatus('idle')
    setEditError('')
    setEditToast({ kind: 'updated', name: alternative.name })
  }

  const handleUndoStopChange = async () => {
    if (!revalidationNotice?.previousPlan) return
    const restored = await persistUpdatedPlan(revalidationNotice.previousPlan)
    if (!mountedRef.current) return
    setPlan(restored)
    if (revalidationNotice.stopKey) {
      hoverLockRef.current = { locked: true, x: null, y: null }
      setHoveredStopKey(null)
      setPinnedStopKey(revalidationNotice.stopKey)
    }
    setRevalidationNotice(null)
    setEditToast({ kind: 'updated', name: 'your previous stop' })
  }

  const scheduleDays = useMemo(() => orderScheduleDays(plan?.days), [plan?.days])
  const scheduleDayNumbers = useMemo(
    () => scheduleDays.map((_, index) => index + 1),
    [scheduleDays]
  )
  const selectedScheduleDay = scheduleDayNumbers.includes(activeScheduleDay)
    ? activeScheduleDay
    : 'all'

  const diningEstimateByKey = useMemo(() => {
    const map = new Map()
    const items = Array.isArray(estimate?.diningItems) ? estimate.diningItems : []
    for (const item of items) {
      if (item?.activityId != null) {
        map.set(String(item.activityId), item)
      }
    }
    return map
  }, [estimate?.diningItems])

  const activeStopKey = hoveredStopKey || pinnedStopKey

  const handleHoverStop = useCallback((stopKey) => {
    if (hoverLockRef.current.locked) return
    setHoveredStopKey(stopKey)
  }, [])

  const handleSelectDay = (dayValue) => {
    setActiveScheduleDay(dayValue)
    setHoveredStopKey(null)
    setPinnedStopKey(null)
  }

  const handleSelectMapStop = useCallback(
    (stopKey, dayNumber) => {
      setPinnedStopKey(stopKey)
      setHoveredStopKey(null)
      if (selectedScheduleDay !== 'all' && selectedScheduleDay !== dayNumber) {
        setActiveScheduleDay(dayNumber)
      }
      window.requestAnimationFrame(() => {
        const cardEl = document.getElementById(`stop-card-${stopKey}`)
        if (cardEl) {
          const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
          cardEl.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'center' })
        }
      })
    },
    [selectedScheduleDay]
  )

  const handleFocusMapStop = useCallback((stopKey) => {
    setPinnedStopKey(stopKey)
    setHoveredStopKey(null)
    if (window.innerWidth <= 980 && mapColRef.current) {
      const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
      mapColRef.current.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'nearest' })
    }
  }, [])

  if (!activePlanId && !loading) {
    let hasCachedResults = false
    try {
      hasCachedResults = Boolean(window.sessionStorage?.getItem('tpva-ai-plan'))
    } catch {
      hasCachedResults = false
    }
    return (
      <div className="selected-page-container">
        {!isMyTripsView && <TripProgress currentStep={3} sticky={false} />}
        <div className="empty-chosen-view">
          <span className="empty-chosen-icon" aria-hidden="true">
            <Icon name="compass" size={34} />
          </span>
          <p className="page-eyebrow">
            {isMyTripsView ? 'Saved itinerary · My Trips' : 'Step 3 of 3 · Review'}
          </p>
          <h1>Your next trip starts here</h1>
          <p className="muted">
            {hasCachedResults
              ? 'Choose an itinerary from your results to see its day-by-day schedule, interactive map, and estimated costs.'
              : 'Plan your dates, budget, and travel style to generate itineraries you can review, edit, and save.'}
          </p>
          <div className="empty-actions">
            {hasCachedResults ? (
              <>
                <Link to="/results" className="btn btn-primary">
                  Compare your plans
                  <Icon name="arrowRight" size={16} />
                </Link>
                <Link to="/" className="btn btn-outline">
                  Create a new trip
                </Link>
              </>
            ) : (
              <Link to="/" className="btn btn-primary">
                Plan a new trip
                <Icon name="arrowRight" size={16} />
              </Link>
            )}
          </div>
        </div>
      </div>
    )
  }

  const statusLabel = plan
    ? plan.feasibilityOverride
      ? 'Feasible (confirmed)'
      : STATUS_LABEL[plan.status] || plan.status
    : null
  const statusExplanation = !plan
    ? ''
    : plan.feasibilityOverride
      ? 'Marked feasible by your confirmation. You can review or save this trip.'
      : plan.status === 'INFEASIBLE'
        ? plan.failReason || STATUS_EXPLANATION.INFEASIBLE
        : STATUS_EXPLANATION[plan.status] || ''
  const destinationLabel = plan
    ? getDestinationLabel(plan.destinationId, plan.destination, plan.title) ||
      plan.destination ||
      ''
    : ''
  const planImage = plan
    ? plan.image ||
      getDestinationImage(plan.destinationId, plan.destination, plan.title) ||
      null
    : null
  const dayCount = plan?.days?.length || 0
  const activityCount =
    plan?.days?.reduce((count, day) => count + (day.activities?.length || 0), 0) || 0
  const checklistDone = checklistItems.filter((item) => Boolean(checkedChecklist[item.key])).length
  const handleOpenChecklist = () => {
    const node = checklistRef.current
    if (!node) return
    node.open = true
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
    node.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'nearest' })
  }
  const segmentCount = scheduleDays.length + 1
  const segmentIndex =
    selectedScheduleDay === 'all' ? 0 : scheduleDayNumbers.indexOf(selectedScheduleDay) + 1
  const rawResolveName = plan ? createNameResolver(plan, placesById) : null
  const resolveName = rawResolveName
    ? (id) => {
        const resolved = rawResolveName(id)
        return typeof resolved === 'string' && resolved.includes(';')
          ? resolved.split(';')[0].trim() || resolved
          : resolved
      }
    : null
  const activitySources = plan ? collectActivitySources(plan) : new Map()

  const visibleScheduleDays =
    selectedScheduleDay === 'all'
      ? scheduleDays
      : scheduleDays.filter((_, index) => scheduleDayNumbers[index] === selectedScheduleDay)

  return (
    <div className={`selected-page-container${isChosen ? ' is-chosen' : ''}`}>
      <Fireworks active={celebrate} onDone={() => setCelebrate(false)} />
      <nav
        className={`page-back no-print${isMyTripsView || isSampleView ? ' page-back--split current-trip-bar' : ''}`}
        aria-label="Breadcrumb"
      >
        <Link
          to={isSampleView ? '/welcome' : isMyTripsView ? '/my-trips' : '/results'}
          className="back-link"
        >
          <Icon name="arrowLeft" size={16} />
          {isSampleView ? 'Back to Welcome' : isMyTripsView ? 'Back to My Trips' : 'Back to compare plans'}
        </Link>
        {(isMyTripsView || isSampleView) && (
          <Link to={planSelection.getCurrentTripResumePath()} className="current-trip-bar-link">
            <span>Back to your current trip</span>
            <Icon name="arrowRight" size={16} />
          </Link>
        )}
      </nav>

      {!isMyTripsView && !isSampleView && <TripProgress currentStep={3} sticky={false} />}

      {loading && (
        <Loading message="Loading daily activity timeline, attractions, and dining..." />
      )}

      {!loading && error && (
        <div className="selected-error-wrapper">
          <ErrorMessage
            title="Itinerary not available"
            message={error}
            actionLink="/results"
            actionText="Back to results"
            onRetry={loadPlan}
          />
        </div>
      )}

      {!loading && !error && plan && (
        <>
          {banner && (
            <div className="trip-toast">
              <div
                className={`chosen-header-banner${banner.kind === 'removed' ? ' is-removed' : ''}`}
                role="status"
              >
                <div className="chosen-header-content">
                  <span className="chosen-badge-icon" aria-hidden="true">
                    <Icon name={banner.kind === 'saved' ? 'star' : 'info'} size={22} />
                  </span>
                  <div>
                    <strong className="chosen-header-title">
                      {banner.kind === 'removed'
                        ? 'Removed from your trip'
                        : 'Saved to My Trips'}
                    </strong>
                    <p className="chosen-header-sub">
                      {banner.kind === 'removed'
                        ? 'You can save this plan again anytime from the header bar.'
                        : user
                          ? 'Saved to your account and this browser. Compare other plans whenever you like.'
                          : 'Saved in this browser under My Trips. Compare other plans whenever you like.'}
                    </p>
                  </div>
                </div>
                <div className="chosen-header-actions">
                  <Link to="/my-trips" className="btn btn-outline chosen-compare-link">
                    <Icon name="bookmark" size={16} />
                    My Trips
                  </Link>
                </div>
              </div>
            </div>
          )}

          <header className="selected-hero-bar selected-wide">
            <div className="selected-hero-main">
              {planImage && (
                <div className="selected-hero-thumb">
                  <img
                    src={planImage}
                    alt={`${destinationLabel} landscape`}
                    decoding="async"
                    onError={(e) => {
                      e.currentTarget.style.display = 'none'
                    }}
                  />
                  {isChosen && (
                    <span className="selected-hero-chosen-tag">
                      <Icon name="check" size={12} />
                      Saved
                    </span>
                  )}
                </div>
              )}

              <div className="selected-hero-copy">
                <p className="page-eyebrow">
                  {isSampleView ? 'Sample itinerary' : isMyTripsView ? 'Saved itinerary' : 'Step 3 of 3'} ·{' '}
                  {destinationLabel || 'Your destination'}
                </p>
                <h1 className="selected-hero-title">{plan.title}</h1>
                <div className="selected-hero-status-row">
                  <span className={`badge badge-${plan.status}`}>{statusLabel}</span>
                  {statusExplanation && (
                    <span className="selected-hero-status-note">{statusExplanation}</span>
                  )}
                </div>
                <div className="selected-hero-pills" aria-label="Plan quick facts">
                  <span className="selected-hero-pill">
                    <Icon name="calendar" size={14} />
                    {dayCount} {dayCount === 1 ? 'day' : 'days'}
                  </span>
                  <span className="selected-hero-pill">
                    <Icon name="landmark" size={14} />
                    {activityCount} stops
                  </span>
                  <span className="selected-hero-pill">
                    <Icon name="wallet" size={14} />
                    {estimate.estimatedTotal == null
                      ? 'Partial estimate'
                      : fmtMoney(estimate.estimatedTotal)}
                  </span>
                </div>
              </div>
            </div>

            <div className="selected-hero-actions selected-summary-actions no-print">
              {!savedTripId && (
                <button
                  type="button"
                  className={`btn ${isChosen ? 'btn-outline btn-remove' : 'btn-primary btn-choose'}`}
                  disabled={!isChosen && plan.status === 'INFEASIBLE'}
                  onClick={isChosen ? handleRemove : handleToggleChoose}
                >
                  <Icon name={isChosen ? 'trash' : 'bookmark'} size={16} />
                  {isChosen ? 'Remove from your trip' : 'Save to My Trips'}
                </button>
              )}

              {isChosen && (
                <p className="chosen-notice">
                  <Icon name="check" size={14} />
                  Saved as your trip. Find it again under Your itinerary.
                </p>
              )}

              <div className="selected-hero-secondary">
                {!isMyTripsView && (
                  <Link to="/results" className="btn btn-outline btn-sm selected-summary-back">
                    <Icon name="swap" size={14} />
                    Back to compare plans
                  </Link>
                )}
                <div className="intro-actions">
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => window.print()}
                    title="Print or save as PDF"
                  >
                    <Icon name="printer" size={14} />
                    Print
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={handleCopySummary}
                    title="Copy a text summary to your clipboard"
                  >
                    <Icon name={copyFeedback ? 'check' : 'copy'} size={14} />
                    {copyFeedback ? 'Copied' : 'Copy summary'}
                  </button>
                </div>
              </div>
            </div>

            {(copyError || copyFeedback || actionMessage) && (
              <div className="selected-hero-feedback">
                {(copyError || copyFeedback) && (
                  <span
                    className={`copy-feedback ${copyError ? 'copy-feedback--error' : ''}`}
                    role="status"
                    aria-live="polite"
                  >
                    {copyError || 'Summary copied with the estimate and checklist status.'}
                  </span>
                )}
                {actionMessage && (
                  <span className="action-feedback" role="status" aria-live="polite">
                    {actionMessage}
                  </span>
                )}
              </div>
            )}

            {plan.fit?.length > 0 && (
              <div className="selected-hero-fit">
                <span className="selected-hero-fit-label">
                  <Icon name="sparkle" size={14} />
                  Why it fits:
                </span>
                <ul className="selected-hero-fit-list">
                  {plan.fit.map((reason) => (
                    <li key={reason}>
                      <Icon name="check" size={13} />
                      {reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {plan.status === 'INFEASIBLE' && (
              <div className="plan-alert-box alert-infeasible">
                <Icon name="alert" size={16} />
                <span>
                  <strong>Cannot be saved:</strong> {plan.failReason || 'Breaks a trip constraint.'}{' '}
                  Adjust your budget or constraints and create a new plan.
                </span>
              </div>
            )}
          </header>

          <EstimatedTripTotal estimate={estimate} dayCount={dayCount} resolveName={resolveName} />

          <div className="selected-day-bar selected-wide no-print">
            <div className="selected-day-bar-left">
              {dayCount > 1 ? (
                <div
                  className="schedule-day-controls"
                  role="group"
                  aria-label="Filter schedule and map by day"
                  style={{
                    '--segment-count': segmentCount,
                    '--segment-index': segmentIndex,
                  }}
                >
                  <span className="schedule-day-thumb" aria-hidden="true" />
                  <button
                    type="button"
                    className="schedule-day-button"
                    data-testid="schedule-day-all"
                    aria-pressed={selectedScheduleDay === 'all'}
                    onClick={() => handleSelectDay('all')}
                  >
                    All days
                  </button>
                  {scheduleDays.map((day, index) => {
                    const dayNumber = scheduleDayNumbers[index]
                    const stopCount = day.activities?.length || 0
                    return (
                      <button
                        type="button"
                        className="schedule-day-button"
                        key={dayNumber}
                        data-testid={`schedule-day-${dayNumber}`}
                        aria-label={`Show day ${dayNumber}, ${stopCount} ${stopCount === 1 ? 'stop' : 'stops'}`}
                        aria-pressed={selectedScheduleDay === dayNumber}
                        onClick={() => handleSelectDay(dayNumber)}
                      >
                        Day {dayNumber}
                        <span>{stopCount}</span>
                      </button>
                    )
                  })}
                </div>
              ) : (
                <span className="selected-day-single-label">Day 1 schedule</span>
              )}
              <span className="selected-day-sync-note">Updates schedule &amp; map route</span>
            </div>

            <div className="selected-day-bar-right">
              {checklistItems.length > 0 && (
                <button
                  type="button"
                  className="btn btn-outline btn-sm selected-checklist-jump"
                  data-testid="selected-checklist-jump"
                  onClick={handleOpenChecklist}
                >
                  <Icon name="check" size={14} />
                  <span>Checklist ({checklistDone}/{checklistItems.length})</span>
                </button>
              )}

              <div className="selected-mobile-jumps">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() =>
                    scheduleColRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                  }
                >
                  <Icon name="calendar" size={14} />
                  Schedule
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() =>
                    mapColRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                  }
                >
                  <Icon name="mapPin" size={14} />
                  Map
                </button>
              </div>
            </div>
          </div>

          {revalidationNotice && (
            <div
              className={`revalidation-alert selected-wide no-print ${
                revalidationNotice.status === 'INFEASIBLE' && !revalidationNotice.userAcceptedInfeasible
                  ? 'is-infeasible'
                  : 'is-warning'
              }`}
              role="alert"
            >
              <div className="revalidation-alert-body">
                <div className="revalidation-alert-head">
                  <Icon name="alert" size={18} />
                  <strong>
                    {revalidationNotice.userAcceptedInfeasible
                      ? `Marked feasible by your confirmation — change at your own risk (${revalidationNotice.changedTo})`
                      : revalidationNotice.status === 'INFEASIBLE'
                      ? `Constraint conflict after changing to ${revalidationNotice.changedTo}`
                      : `Review warnings after changing to ${revalidationNotice.changedTo}`}
                  </strong>
                  <span className={`badge badge-${revalidationNotice.status}`}>
                    {STATUS_LABEL[revalidationNotice.status] || revalidationNotice.status}
                  </span>
                </div>
                {revalidationNotice.error ? (
                  <p className="revalidation-alert-msg">{revalidationNotice.error}</p>
                ) : (
                  <ul className="revalidation-alert-list">
                    {revalidationNotice.groups.flatMap((group) =>
                      group.reasons.slice(0, 2).map((reason, idx) => (
                        <li key={`${group.key}-${idx}`}>
                          <strong>{group.label}:</strong>{' '}
                          {reason.userMessage || reason.message || reason.code}
                          {reason.fixSuggestion ? ` (${reason.fixSuggestion})` : ''}
                        </li>
                      ))
                    )}
                  </ul>
                )}
              </div>
              <div className="revalidation-alert-actions">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={handleUndoStopChange}
                >
                  Undo change
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => setRevalidationNotice(null)}
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          <section
            className="selected-workspace selected-wide"
            aria-label="Daily schedule and route map"
          >
            <div className="selected-schedule-col" ref={scheduleColRef}>
              <div className="schedule-header">
                <div>
                  <h2 className="itinerary-heading">Daily schedule</h2>
                  <p className="muted small">
                    Hover a stop to preview on the map, or tap <strong>Change</strong> to swap it.
                  </p>
                </div>
              </div>

              {placeCatalogError && (
                <p role="status" className="muted small">
                  {placeCatalogError}
                </p>
              )}

              <ItineraryTimeline
                days={visibleScheduleDays}
                placesById={placesById}
                activitySources={activitySources}
                destinationLabel={destinationLabel}
                destinationId={plan.destinationId}
                diningEstimateByKey={diningEstimateByKey}
                activeStopKey={activeStopKey}
                onHoverStop={handleHoverStop}
                onFocusMapStop={handleFocusMapStop}
                onEditStop={handleEditStop}
              />
            </div>

            <aside className="selected-map-col" ref={mapColRef} aria-label="Trip route map and checklist">
              <ItineraryMap
                days={scheduleDays}
                placesById={placesById}
                diningEstimateByKey={diningEstimateByKey}
                destinationId={plan.destinationId}
                destinationLabel={destinationLabel}
                selectedScheduleDay={selectedScheduleDay}
                activeStopKey={activeStopKey}
                onSelectStop={handleSelectMapStop}
                onClearActiveStop={() => {
                  setHoveredStopKey(null)
                  setPinnedStopKey(null)
                }}
              />
              {checklistItems.length > 0 && (
                <TripChecklist
                  items={checklistItems}
                  checked={checkedChecklist}
                  onToggle={handleToggleChecklist}
                  sectionRef={checklistRef}
                />
              )}
            </aside>
          </section>

          <PlacesQuickView
            days={scheduleDays}
            placesById={placesById}
            resolveName={resolveName}
            destinationId={plan.destinationId}
            catalogManaged
          />

          <EstimateDetails plan={plan} estimate={estimate} resolveName={resolveName} />
          <TripServices plan={plan} />

          {editToast && (
            <div className="edit-toast" role="status" aria-live="polite">
              <span className={`edit-toast-icon is-${editToast.kind}`} aria-hidden="true">
                <Icon
                  name={
                    editToast.kind === 'error'
                      ? 'alert'
                      : editToast.kind === 'updated'
                        ? 'check'
                        : 'refresh'
                  }
                  size={18}
                  className={editToast.kind === 'updating' ? 'spin' : ''}
                />
              </span>
              <span className="edit-toast-text">
                {editToast.kind === 'updating' && 'Updating your itinerary…'}
                {editToast.kind === 'updated' && `Changed this stop to ${editToast.name}.`}
                {editToast.kind === 'error' &&
                  `Could not change the stop. ${editToast.message || ''}`.trim()}
              </span>
            </div>
          )}

          {editTarget && (
            <StopAlternativesDialog
              dayNumber={editTarget.dayNumber}
              activity={editTarget.activity}
              currentName={editTarget.currentName}
              alternatives={editTarget.alternatives}
              status={editStatus}
              loading={editTarget.loading}
              error={editError || editTarget.loadError}
              confirmWarning={editDistanceWarning}
              infeasibleWarning={editInfeasibleWarning}
              onConfirmWarning={() => {
                if (editDistanceWarning?.place) {
                  void handleConfirmStopChange(editDistanceWarning.place, { force: true })
                }
              }}
              onCancelWarning={() => setEditDistanceWarning(null)}
              onConfirmInfeasible={() => {
                if (editInfeasibleWarning?.place) {
                  void handleConfirmStopChange(editInfeasibleWarning.place, {
                    acceptedInfeasible: true,
                    forceAccept: true,
                    force: true,
                    acceptedEvaluation: editInfeasibleWarning.evaluation,
                  })
                }
              }}
              onCancelInfeasible={() => setEditInfeasibleWarning(null)}
              onConfirm={handleConfirmStopChange}
              onClose={handleCloseEdit}
            />
          )}
        </>
      )}
    </div>
  )
}
