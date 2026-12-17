import { getPipelineIdentity } from '../services/pipelineSession.js'
import { vndText } from '../utils/money.js'
import { useState, useEffect, useCallback, useRef } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  collectPlaceIds,
  fetchPlaceCatalog,
  fetchDestinationPlaceCatalog,
  evaluateCandidatePlan,
  rankCandidatePlans,
  persistEditedCandidateInSession,
  updateSavedTrip,
  groupEvaluationReasons,
  displayConflictReasons,
  getSelectedPlan,
  getSelectedPlanId,
  indexPlaces,
  resolveDestinationName,
  selectPlan,
  setSelectedPlan,
  clearSelectedPlan,
  candidateStatusLabel,
  PIPELINE_MAX_CANDIDATES,
} from '../services/api.js'
import {
  deriveTripTitle,
  saveCurrentTripSnapshot,
} from '../services/planSelection.js'
import {
  activityCategory,
  applyStopChange,
  findActivity,
  findDay,
  getValidAlternatives,
} from '../services/itineraryEdit.js'
import {
  assessDiningAlternatives,
  buildFeasibilityOverride,
  reviewReplacement,
  statusWithAcceptedTravel,
} from '../services/stopReplacement.js'
import {
  getDestinationImage,
  getDestinationLabel,
} from '../services/destinationImages.js'
import CandidateComparison, { PlanSkeletonCard } from '../components/comparison/CandidateComparison.jsx'
import ConstraintConflict from '../components/comparison/ConstraintConflict.jsx'
import StopAlternativesDialog from '../components/itinerary/StopAlternativesDialog.jsx'
import TripProgress from '../components/TripProgress.jsx'
import Loading from '../components/common/Loading.jsx'
import ErrorMessage from '../components/common/ErrorMessage.jsx'
import Fireworks from '../components/common/Fireworks.jsx'
import Icon from '../components/common/Icon.jsx'
import { useAuth } from '../auth/AuthContext.jsx'

import {
  getPipelineSession,
  startPipelineSession,
  subscribePipelineSession,
  updatePipelineSessionCandidate,
} from '../services/pipelineSession.js'

const REQUEST_KEY = 'tpva-travel-request'
const PLAN_KEY = 'tpva-ai-plan'

function readPendingRequest() {
  try {
    const raw = sessionStorage.getItem(REQUEST_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function money(value) {
  if (value == null) return 'Unverified'
  return vndText(value)
}

function periodLabel(period) {
  if (!period) return null
  if (period.month) return period.month
  if (period.startDate && period.endDate) return `${period.startDate} → ${period.endDate}`
  return period.startDate || null
}

function extractRequestPace(request) {
  const explicit = request?.preferences?.pace
  if (explicit) return String(explicit)
  const raw = String(request?.additionalRequirements || '')
  const match = raw.match(/Trip pace:\s*(Relaxed|Balanced|Packed)/i)
  if (match) return match[1]
  return request?.travelPeriod ? 'Balanced' : ''
}

function extractRequestInterests(request) {
  const items = request?.preferences?.interests
  if (!Array.isArray(items) || items.length === 0) return []
  return items
    .map((item) => (typeof item === 'string' ? item : item?.type))
    .filter(Boolean)
    .map((label) => label.charAt(0).toUpperCase() + label.slice(1))
}

function aiErrorCopy(error) {
  const code = error?.code
  if (code === 'INVALID_PLAN') {
    return {
      title: 'The itinerary could not be validated',
      message:
        'The AI could not create an itinerary that satisfies the trip requirements. Try again or adjust your preferences.',
    }
  }
  if (code === 'MALFORMED') {
    return {
      title: 'The AI returned an invalid response',
      message:
        'The itinerary response could not be processed. Please try again.',
    }
  }
  if (code === 'EMPTY') {
    return {
      title: 'The AI returned no itinerary',
      message:
        'No itinerary was returned by the AI provider. Please try again.',
    }
  }
  if (code === 'NO_CANDIDATES') {
    return {
      title: 'No itinerary was created',
      message:
        error?.message ||
        'The assistant did not return a usable itinerary. No sample plan was substituted.',
    }
  }
  if (code === 'NETWORK') {
    return {
      title: 'Connection to the AI service failed',
      message:
        'The assistant could not connect to the AI service or receive its response. Please try again in a moment.',
    }
  }

  if (code === 'TIMEOUT') {
    return {
      title: 'The assistant took too long',
      message:
        'The itinerary request timed out. Try again; no sample result is shown in its place.',
    }
  }
  if (code === 'RATE_LIMIT' || code === 'AI_BUSY') {
    return {
      title: 'The AI service is busy',
      message:
        'The AI provider is limiting requests or has temporarily hit its quota. Wait a moment and try again; no sample data is shown in its place.',
    }
  }
  if (code === 'AI_UNAVAILABLE') {
    return {
      title: 'The AI assistant is unavailable',
      message:
        'A real itinerary cannot be created right now. Try again later; the app never switches to sample data on its own.',
    }
  }
  if (code === 'INVALID_REQUEST') {
    return {
      title: 'The trip request is invalid',
      message: error?.message || 'Check the trip details and try again.',
    }
  }
  return {
    title: 'The assistant returned no itinerary',
    message: error?.message || 'The itinerary request could not be completed.',
  }
}

function RequestSummary({ request, onSaveDraft, draftSaved, canSaveDraft }) {
  if (!request) return null

  const tripTitle = deriveTripTitle(request)

  if (Array.isArray(request.notes)) {
    return (
      <section className="trip-summary" aria-labelledby="trip-summary-heading">
        <div className="trip-summary-head">
          <div className="trip-summary-title-group">
            <span className="trip-summary-label">
              <Icon name="compass" size={16} />
              Trip brief
            </span>
            <h2 className="trip-summary-title" id="trip-summary-heading">{tripTitle}</h2>
          </div>
          <div className="trip-summary-actions">
            <Link to="/" className="btn btn-sm btn-outline trip-summary-edit">
              <Icon name="edit" size={14} />
              Edit trip details
            </Link>
            {canSaveDraft && (
              <button
                type="button"
                className={`btn btn-sm ${draftSaved ? 'btn-selected-active' : 'btn-outline'} trip-summary-save`}
                onClick={onSaveDraft}
              >
                <Icon name={draftSaved ? 'check' : 'bookmark'} size={14} />
                {draftSaved ? 'Saved to My Trips' : 'Save trip draft'}
              </button>
            )}
          </div>
        </div>
        <div className="trip-chips" aria-label="Your trip brief">
          <span className="trip-chip">
            <Icon name="sparkle" size={16} />
            Described in your own words
          </span>
          <span className="trip-chip trip-chip--muted">
            {request.notes.length} {request.notes.length === 1 ? 'answer' : 'answers'} received
          </span>
        </div>
      </section>
    )
  }

  const chips = []
  if (request.departureLocation) {
    chips.push({ icon: 'mapPin', label: `From ${request.departureLocation}` })
  }
  if (request.preferences?.destination) {
    chips.push({ icon: 'compass', label: `To ${request.preferences.destination}` })
  }
  const period = periodLabel(request.travelPeriod)
  if (period) chips.push({ icon: 'calendar', label: period })
  if (request.durationDays) {
    chips.push({
      icon: 'clock',
      label: `${request.durationDays} ${Number(request.durationDays) === 1 ? 'day' : 'days'}`,
    })
  }
  if (request.travelers?.count) {
    chips.push({
      icon: 'users',
      label: `${request.travelers.count} ${request.travelers.count === 1 ? 'traveler' : 'travelers'}`,
    })
  }
  if (request.budget?.amount != null) {
    const scope = request.budget.scope === 'perPerson' ? 'per person' : 'whole group'
    chips.push({ icon: 'wallet', label: `${money(request.budget.amount)} · ${scope}` })
  }
  const interests = extractRequestInterests(request)
  if (interests.length > 0) {
    chips.push({ icon: 'sparkle', label: `Interests: ${interests.join(', ')}` })
  }
  const pace = extractRequestPace(request)
  if (pace) {
    chips.push({ icon: 'clock', label: `Pace: ${pace}` })
  }

  if (chips.length === 0) return null

  return (
    <section className="trip-summary" aria-labelledby="trip-summary-heading">
      <div className="trip-summary-head">
        <div className="trip-summary-title-group">
          <span className="trip-summary-label">
            <Icon name="compass" size={16} />
            Your trip
          </span>
          <h2 className="trip-summary-title" id="trip-summary-heading">{tripTitle}</h2>
        </div>
        <div className="trip-summary-actions">
          <Link to="/" className="btn btn-sm btn-outline trip-summary-edit">
            <Icon name="edit" size={14} />
            Edit trip details
          </Link>
          {canSaveDraft && (
            <button
              type="button"
              className={`btn btn-sm ${draftSaved ? 'btn-selected-active' : 'btn-outline'} trip-summary-save`}
              onClick={onSaveDraft}
            >
              <Icon name={draftSaved ? 'check' : 'bookmark'} size={14} />
              {draftSaved ? 'Saved to My Trips' : 'Save trip draft'}
            </button>
          )}
        </div>
      </div>
      <div className="trip-chips" aria-label="Your trip details">
        {chips.map((chip) => (
          <span key={chip.label} className="trip-chip">
            <Icon name={chip.icon} size={16} />
            {chip.label}
          </span>
        ))}
      </div>
    </section>
  )
}

// M4-5: an INFEASIBLE plan never sits next to plans that passed. The backend
// marks it presentation.display = HIDDEN; status is the fallback for older
// responses without a presentation field.
function isHiddenCandidate(candidate) {
  const display = candidate?.presentation?.display
  return display ? display === 'HIDDEN' : candidate?.status === 'INFEASIBLE'
}

function HiddenCandidatesNote({ candidates }) {
  if (candidates.length === 0) return null
  const count = candidates.length
  return (
    <details className="hidden-plans-note">
      <summary>
        <Icon name="alert" size={16} />
        {count === 1 ? '1 plan was' : `${count} plans were`} hidden because{' '}
        {count === 1 ? 'it breaks' : 'they break'} your trip constraints
      </summary>
      <ul>
        {candidates.map((candidate, index) => {
          const planId = candidate.planId || candidate.plan?.planId || `plan-${index + 1}`
          const fixes = candidate.presentation?.fixes || []
          return (
            <li key={planId}>
              <strong>{candidate.plan?.title || planId}</strong>
              {fixes.length > 0 ? (
                <ul>
                  {fixes.map((fix, fixIndex) => (
                    <li key={`${fix.code}-${fix.path}-${fixIndex}`}>
                      {fix.userMessage || fix.code}
                      {fix.fixSuggestion && (
                        <span className="hidden-plans-fix"> Fix: {fix.fixSuggestion}</span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">This plan breaks at least one trip constraint.</p>
              )}
            </li>
          )
        })}
      </ul>
    </details>
  )
}

function PipelineNoticesBanner({ pipeline }) {
  const budgetWarning = pipeline?.budgetWarning
  const constraintConflict = pipeline?.constraintConflict
  if (!budgetWarning && !constraintConflict) return null

  const budgetMessage =
    typeof budgetWarning === 'string'
      ? budgetWarning
      : budgetWarning?.message || budgetWarning?.summary || ''

  const conflictMessage =
    typeof constraintConflict === 'string'
      ? constraintConflict
      : constraintConflict?.summary || constraintConflict?.message || ''

  const conflictIssues = Array.isArray(constraintConflict?.issues)
    ? constraintConflict.issues
    : []

  if (!budgetMessage && !conflictMessage && conflictIssues.length === 0) return null

  return (
    <div className="plan-alert-box alert-unverified" role="status" data-testid="pipeline-notices-banner">
      <Icon name="alert" size={16} />
      <div className="plan-alert-groups">
        {budgetMessage && (
          <div>
            <strong>Budget warning</strong>
            <p className="muted small">{budgetMessage}</p>
          </div>
        )}
        {(conflictMessage || conflictIssues.length > 0) && (
          <div>
            <strong>Constraint conflict</strong>
            {conflictMessage && <p className="muted small">{conflictMessage}</p>}
            {conflictIssues.length > 0 && (
              <ul>
                {conflictIssues.map((issue, idx) => (
                  <li key={`conflict-${idx}`}>
                    <span>{typeof issue === 'string' ? issue : issue?.message || issue?.summary || JSON.stringify(issue)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function PartialResultsBanner({ pipeline }) {
  const warnings = Array.isArray(pipeline?.warnings) ? pipeline.warnings : []
  if (warnings.length === 0) return null
  const count = pipeline?.candidates?.length || 0
  const hasFullSet = count >= PIPELINE_MAX_CANDIDATES
  return (
    <div className="plan-alert-box alert-unverified" role="status" data-testid="partial-results-banner">
      <Icon name="alert" size={16} />
      <div className="plan-alert-groups">
        <strong>{hasFullSet ? 'Some checks could not finish' : 'Partial results'}</strong>
        <p className="muted small">
          {hasFullSet
            ? `${count} itineraries were returned, but some checks could not finish. The statuses below are real check results.`
            : `Only ${count}/${PIPELINE_MAX_CANDIDATES} itineraries were returned. No replacement plan was taken from sample data; the statuses below are real check results.`}
        </p>
        <ul>
          {warnings.map((warning, index) => (
            <li key={`${warning.code || 'warning'}-${index}`}>
              <span>{warning.message}</span>
              {Array.isArray(warning.details) && warning.details.length > 0 && (
                <div className="muted small">
                  Validation details: {warning.details.slice(0, 3).map(String).join('; ')}
                  {warning.details.length > 3 ? ` (+${warning.details.length - 3} more)` : ''}
                </div>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function SelectedCandidateBanner({ candidate, onClear }) {
  if (!candidate) return null
  const plan = candidate.plan || {}
  return (
    <div className="chosen-plan-banner" role="status">
      <div className="chosen-banner-info">
        <span className="chosen-star-icon" aria-hidden="true">
          <Icon name="star" size={20} />
        </span>
        <div>
          <strong>Saved to your trip</strong>
          <span className="chosen-banner-destination">{plan.title}</span>
          <div className="muted small">
            {plan.days?.length || 0} days · Status:{' '}
            <span className={`badge badge-${candidate.status}`}>
              {candidateStatusLabel(candidate.status)}
            </span>
          </div>
        </div>
      </div>
      <div className="chosen-banner-actions">
        <Link to={`/selected?id=${candidate.planId}`} className="btn btn-sm btn-primary">
          Open saved plan
          <Icon name="arrowRight" size={15} />
        </Link>
        <button type="button" className="btn btn-sm btn-outline" onClick={onClear}>
          Remove
        </button>
      </div>
    </div>
  )
}

function migrateCachedPipeline(saved) {
  if (saved?.pipeline?.candidates) return saved.pipeline
  // Older cache stored a single plan; wrap it so the UI keeps working.
  if (saved?.plan) {
    const status = saved.status || saved.evaluation?.status || 'UNVERIFIED'
    const candidate = {
      planId: saved.plan.planId,
      status,
      plan: saved.plan,
      evaluation: saved.evaluation || null,
    }
    return {
      pipelineStatus: 'COMPLETE',
      generator: saved.generator || 'ai',
      candidates: [candidate],
      ranking: saved.ranking || { ranked: [], unscored: [], excluded: [] },
      warnings: [],
      request: null,
    }
  }
  return null
}

export default function ResultsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [selectedPlanId, setSelectedPlanId] = useState(() => getSelectedPlanId())
  const [savedTripIds, setSavedTripIds] = useState(() => {
    const selected = getSelectedPlan()
    const planId = selected?.planId || selected?.id
    return planId && selected?.savedTripId ? { [planId]: selected.savedTripId } : {}
  })
  const [pendingRequest] = useState(readPendingRequest)
  const [pipeline, setPipeline] = useState(null)
  const [aiLoading, setAiLoading] = useState(Boolean(readPendingRequest()))
  const [aiError, setAiError] = useState(null)
  const [streamProgress, setStreamProgress] = useState(null)
  const [placesById, setPlacesById] = useState(() => new Map())
  const [placeCatalogError, setPlaceCatalogError] = useState(null)
  const [celebrate, setCelebrate] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [actionNotice, setActionNotice] = useState(null)
  const [draftSaved, setDraftSaved] = useState(false)
  const [editedPlanIds, setEditedPlanIds] = useState(() => new Set())
  const [compareEditTarget, setCompareEditTarget] = useState(null)
  const [compareEditStatus, setCompareEditStatus] = useState('idle')
  const [compareEditError, setCompareEditError] = useState('')
  const [compareEditWarning, setCompareEditWarning] = useState(null)
  const [compareConflictNotice, setCompareConflictNotice] = useState(null)
  const redirectTimerRef = useRef(null)
  const lastAutoSavedRef = useRef('')
  const hadLoadingRef = useRef(Boolean(readPendingRequest()))
  const hasAutoScrolledRef = useRef(false)
  const mountedRef = useRef(true)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  useEffect(() => {
    if (!actionNotice || actionNotice.kind === 'warning') return undefined
    const timer = window.setTimeout(() => setActionNotice(null), 3500)
    return () => window.clearTimeout(timer)
  }, [actionNotice])

  const [generationAttempt, setGenerationAttempt] = useState(0)

  useEffect(() => () => {
    if (redirectTimerRef.current) window.clearTimeout(redirectTimerRef.current)
  }, [])

  const scheduleRedirect = useCallback((to, options) => {
    if (redirectTimerRef.current) window.clearTimeout(redirectTimerRef.current)
    redirectTimerRef.current = window.setTimeout(() => {
      redirectTimerRef.current = null
      navigate(to, options)
    }, 2000)
  }, [navigate])

  const loadAiPlan = useCallback(() => {
    setGenerationAttempt(value => value + 1)
  }, [])

  const aiCandidates = pipeline?.candidates || []
  const shownCandidates = aiCandidates.filter((candidate) => {
    const cid = String(candidate?.planId || candidate?.plan?.planId || '')
    return editedPlanIds.has(cid) || !isHiddenCandidate(candidate)
  })
  const hiddenCandidates = aiCandidates.filter((candidate) => {
    const cid = String(candidate?.planId || candidate?.plan?.planId || '')
    return !editedPlanIds.has(cid) && isHiddenCandidate(candidate)
  })

  // Automatically scroll down to the generated itineraries as soon as the first
  // visible plan renders after generation starts (even if the user scrolled slightly
  // to watch the loading status, or if all options finished in a single batch).
  useEffect(() => {
    if (aiLoading) hadLoadingRef.current = true
  }, [aiLoading])

  useEffect(() => {
    const shownCount = shownCandidates.length
    if (shownCount === 0) {
      hasAutoScrolledRef.current = false
      return undefined
    }
    if (hasAutoScrolledRef.current || (!hadLoadingRef.current && !aiLoading)) {
      return undefined
    }

    hasAutoScrolledRef.current = true
    const prefersReducedMotion =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches

    const revealResults = () => {
      const target = document.getElementById('generated-itineraries')
      if (!target) return
      const rect = target.getBoundingClientRect?.()
      if (!rect || rect.height === 0) {
        target.scrollIntoView?.({
          behavior: prefersReducedMotion ? 'auto' : 'smooth',
          block: 'start',
        })
        return
      }
      if (rect.top <= 96) return
      const currentY = window.scrollY || window.pageYOffset || 0
      const targetTop = Math.max(0, Math.round(currentY + rect.top - 24))
      if (typeof window.scrollTo === 'function') {
        window.scrollTo({
          top: targetTop,
          behavior: prefersReducedMotion ? 'auto' : 'smooth',
        })
      } else {
        target.scrollIntoView?.({
          behavior: prefersReducedMotion ? 'auto' : 'smooth',
          block: 'start',
        })
      }
    }
    const timerId = window.setTimeout(revealResults, 60)
    return () => window.clearTimeout(timerId)
  }, [shownCandidates.length, aiLoading])

  useEffect(() => {
    const currentSelected = getSelectedPlan()
    if (!pendingRequest || !pipeline || aiCandidates.length === 0 || !currentSelected) return
    const selectedId = String(currentSelected.planId || currentSelected.id || '')
    const matchesCurrent = selectedId
      ? aiCandidates.some((c) => String(c.planId || c.plan?.planId || '') === selectedId)
      : false
    if (!matchesCurrent) return
    const status = pipeline.pipelineStatus || (aiLoading ? 'GENERATING' : 'COMPLETE')
    if (aiLoading && status !== 'COMPLETE') return
    const sig = `${status}:${aiCandidates.map((c) => c.planId || c.plan?.planId || '').join(',')}`
    if (lastAutoSavedRef.current === sig) return
    lastAutoSavedRef.current = sig
    const saved = saveCurrentTripSnapshot({
      request: pendingRequest,
      pipeline,
      selectedPlan: currentSelected,
    })
    if (saved) setDraftSaved(true)
  }, [pendingRequest, pipeline, aiCandidates, aiLoading])

  const handleSaveDraft = useCallback(() => {
    if (!pendingRequest) return
    const saved = saveCurrentTripSnapshot({
      request: pendingRequest,
      pipeline,
      selectedPlan: getSelectedPlan(),
    })
    if (saved) {
      setDraftSaved(true)
      setActionNotice({
        kind: 'success',
        message: 'Saved trip draft to My Trips in this browser.',
      })
    }
  }, [pendingRequest, pipeline])

  useEffect(() => {
    if (aiCandidates.length === 0) return undefined
    let cancelled = false
    const ids = [...new Set(aiCandidates.flatMap((candidate) => collectPlaceIds(candidate.plan)))]
    if (ids.length === 0) return undefined
    setPlaceCatalogError(null)
    const destinations = [...new Set(aiCandidates.map((candidate) => candidate.plan?.destinationId).filter(Boolean))]
    fetchPlaceCatalog({ ids, destination: destinations.length === 1 ? destinations[0] : undefined })
      .then((places) => {
        if (cancelled) return
        const byId = indexPlaces(places)
        const missing = ids.filter((id) => !byId.has(String(id)))
        setPlacesById(byId)
        setPlaceCatalogError(
          missing.length > 0
            ? `Names not found for: ${missing.join(', ')}`
            : null
        )
      })
      .catch(() => {
        if (cancelled) return
        setPlacesById(new Map())
        setPlaceCatalogError('Could not read the place name catalog.')
      })
    return () => {
      cancelled = true
    }
  }, [aiCandidates])

  useEffect(() => {
    if (!pendingRequest) return

    const requestKey = JSON.stringify(pendingRequest)

    let session = getPipelineSession(pendingRequest)

    if (generationAttempt === 0 && !session) {
      try {
        const saved = JSON.parse(
          sessionStorage.getItem(PLAN_KEY) || 'null'
        )

        const cached = saved?.requestKey === requestKey &&
          saved?.identity === getPipelineIdentity(pendingRequest)
          ? migrateCachedPipeline(saved)
          : null

        if (cached && cached.pipelineStatus !== 'GENERATING') {
          setPipeline(cached)
          setAiLoading(false)
          return
        }
      } catch {
        // Ignore invalid cache.
      }
    }

    if (!session || (generationAttempt > 0 && !session.loading)) {
      session = startPipelineSession(pendingRequest)
    }

    return subscribePipelineSession(session, current => {
      setPipeline(current.pipeline)
      setAiLoading(current.loading)
      setAiError(current.error)
      setStreamProgress(current.progress)
    })
  }, [pendingRequest, generationAttempt, user?.id])

  // Sync selection state if modified elsewhere
  useEffect(() => {
    const handler = (e) => {
      setSelectedPlanId(e.detail?.id || null)
    }
    window.addEventListener('tpva-plan-selected', handler)
    return () => window.removeEventListener('tpva-plan-selected', handler)
  }, [])

  const handleSelectCandidate = async (candidate) => {
    const id = candidate.planId || candidate.plan?.planId
    if (selectedPlanId === id) {
      clearSelectedPlan()
      setSelectedPlanId(null)
      setActionNotice(null)
      return
    }
    const plan = candidate.plan || {}
    const resolvedDestination = resolveDestinationName(plan.destinationId, placesById)
    const destination =
      getDestinationLabel(plan.destinationId, resolvedDestination, plan.title) ||
      resolvedDestination ||
      plan.destinationId
    const savedPlan = {
      ...plan,
      id: plan.planId,
      status: candidate.status,
      evaluation: candidate.evaluation,
      ranking: pipeline?.ranking || null,
      request: pendingRequest,
      destination,
      image:
        plan.image ||
        getDestinationImage(plan.destinationId, destination, plan.title) ||
        null,
      missing: (candidate.evaluation?.reasons || []).map(
        (reason) => reason.message || reason.code
      ),
      fit: [],
      savedTripId: savedTripIds[id],
    }
    setSaveError(null)
    if (!user) {
      setSelectedPlan(savedPlan)
      saveCurrentTripSnapshot({
        request: pendingRequest,
        pipeline,
        selectedPlan: savedPlan,
      })
      setDraftSaved(true)
      setSelectedPlanId(id)
      setCelebrate(true)
      setActionNotice({
        kind: 'success',
        message: 'Saved to My Trips in this browser. Opening your itinerary…',
      })
      scheduleRedirect(`/selected?id=${encodeURIComponent(id)}`)
      return
    }
    try {
      const result = await selectPlan(savedPlan)
      const persistedPlan = { ...savedPlan, savedTripId: result.trip.id }
      setSavedTripIds((current) => ({ ...current, [id]: result.trip.id }))
      saveCurrentTripSnapshot({
        request: pendingRequest,
        pipeline,
        selectedPlan: persistedPlan,
        savedTripId: result.trip.id,
      })
      setDraftSaved(true)
      setSelectedPlanId(id)
      setCelebrate(true)
      setActionNotice({ kind: 'success', message: 'Saved to My Trips. Opening your itinerary…' })
      scheduleRedirect(`/selected?id=${encodeURIComponent(id)}`)
    } catch (err) {
      setSaveError(err?.message || 'Could not save this trip.')
    }
  }

  const selectedCandidate = aiCandidates.find(
    (candidate) =>
      (candidate.planId || candidate.plan?.planId) === selectedPlanId &&
      !isHiddenCandidate(candidate)
  )

  const handleEditCandidateStop = async (candidate, dayNumber, stop, stopIndex) => {
    const targetPlan = candidate?.plan
    if (!targetPlan) return
    const dayObj = findDay(targetPlan, dayNumber)
    const activityObj = dayObj ? findActivity(dayObj, stop?.activityId, stopIndex) : null
    const resolvedActivity = activityObj || {
      activityId: stop?.activityId,
      placeId: stop?.placeId,
      name: stop?.name,
      type: stop?.type,
      startTime: stop?.startTime,
      endTime: stop?.endTime,
    }
    const targetPlanId = String(candidate.planId || targetPlan.planId || '')
    const target = {
      candidate,
      planId: targetPlanId,
      dayNumber,
      stopIndex: stopIndex ?? stop?.stopIndex ?? null,
      activityId: resolvedActivity.activityId,
      activity: resolvedActivity,
      currentName: stop?.name || resolvedActivity.name || 'Unknown place',
      alternatives: [],
      loading: true,
    }
    setCompareEditError('')
    setCompareEditStatus('idle')
    setCompareEditWarning(null)
    setCompareEditTarget(target)
    try {
      const catalog = await fetchDestinationPlaceCatalog(targetPlan.destinationId)
      let alternatives = getValidAlternatives(
        targetPlan,
        dayNumber,
        resolvedActivity.activityId,
        catalog,
        { stopIndex: target.stopIndex }
      )
      if (activityCategory(resolvedActivity) === 'dining') {
        alternatives = await assessDiningAlternatives({
          request: pendingRequest,
          plan: { ...targetPlan, evaluation: candidate.evaluation || targetPlan.evaluation },
          dayNumber,
          activityId: resolvedActivity.activityId,
          stopIndex: target.stopIndex,
          alternatives,
          evaluate: evaluateCandidatePlan,
        })
      }
      if (!mountedRef.current) return
      setCompareEditTarget((current) =>
        current === target ? { ...target, alternatives, loading: false } : current
      )
    } catch {
      if (!mountedRef.current) return
      setCompareEditTarget((current) =>
        current === target
          ? { ...target, loading: false, loadError: 'Could not load places for this destination.' }
          : current
      )
    }
  }

  const handleCloseCompareEdit = () => {
    if (compareEditStatus === 'updating') return
    setCompareEditTarget(null)
    setCompareEditWarning(null)
    setCompareEditError('')
    setCompareEditStatus('idle')
  }

  const applyCandidateToState = async (planId, nextCandidate, nextRanking = null) => {
    const targetId = String(planId)
    setPipeline((prev) => {
      if (!prev) return prev
      const nextCandidates = (prev.candidates || []).map((c) =>
        String(c.planId || c.plan?.planId || '') === targetId ? nextCandidate : c
      )
      return {
        ...prev,
        candidates: nextCandidates,
        ...(nextRanking ? { ranking: nextRanking } : {}),
      }
    })
    persistEditedCandidateInSession(targetId, nextCandidate.plan, nextCandidate.evaluation, nextRanking)
    updatePipelineSessionCandidate(targetId, nextCandidate.plan, nextCandidate.evaluation, nextRanking)

    if (selectedPlanId && String(selectedPlanId) === targetId) {
      const currentSelected = getSelectedPlan()
      const updatedSelected = {
        ...nextCandidate.plan,
        id: nextCandidate.plan.planId || targetId,
        savedTripId: savedTripIds[targetId] ?? currentSelected?.savedTripId,
        status: nextCandidate.status,
        evaluation: nextCandidate.evaluation,
        ranking: nextRanking || pipeline?.ranking || null,
        request: pendingRequest,
        destination: currentSelected?.destination || resolveDestinationName(nextCandidate.plan.destinationId, placesById),
      }
      setSelectedPlan(updatedSelected)
      saveCurrentTripSnapshot({
        request: pendingRequest,
        pipeline: pipeline
          ? {
              ...pipeline,
              candidates: (pipeline.candidates || []).map((c) =>
                String(c.planId || c.plan?.planId || '') === targetId ? nextCandidate : c
              ),
              ...(nextRanking ? { ranking: nextRanking } : {}),
            }
          : null,
        selectedPlan: updatedSelected,
        savedTripId: updatedSelected.savedTripId,
      })
      if (user && updatedSelected.savedTripId) {
        updateSavedTrip(updatedSelected.savedTripId, updatedSelected).catch(() => {})
      }
    }
  }

  const handleConfirmCompareStopChange = async (alternative, options = {}) => {
    if (!compareEditTarget || !alternative) return
    const { candidate, planId, dayNumber, activityId, stopIndex } = compareEditTarget
    const result = applyStopChange(candidate.plan, dayNumber, activityId, alternative, { stopIndex })
    if (!result.ok) {
      setCompareEditStatus('error')
      setCompareEditError(result.error)
      return
    }

    if (!pendingRequest) {
      setCompareEditStatus('error')
      setCompareEditError('The original trip details are unavailable, so this change cannot be checked.')
      return
    }

    // A failed check is an editing error: the plan and its status stay as they were.
    let evaluation = options.acceptedEvaluation || null
    if (!evaluation) {
      setCompareEditStatus('checking')
      setCompareEditError('')
      try {
        evaluation = await evaluateCandidatePlan(pendingRequest, result.plan)
      } catch (err) {
        if (!mountedRef.current) return
        setCompareEditStatus('error')
        setCompareEditError(`The stop was not changed. ${err?.message || 'Could not check the itinerary.'}`)
        return
      }
      if (!mountedRef.current) return
    }

    const review = reviewReplacement({
      evaluation,
      editedPlan: result.plan,
      dayNumber,
      placeId: alternative.id,
      acceptedKeys: candidate.plan?.feasibilityOverride?.acceptedTravel || [],
    })
    const travelOnly = review.newKeys.length > 0 && review.statusIfAccepted !== 'INFEASIBLE'
    if (!options.confirmed && review.status === 'INFEASIBLE') {
      setCompareEditWarning({
        place: alternative,
        evaluation,
        groups: travelOnly
          ? [{ key: 'travelTime', reasons: review.newReasons }]
          : groupEvaluationReasons(evaluation, null, planId),
        travelOnly,
      })
      setCompareEditStatus('idle')
      return
    }

    // Only too-far travel can be accepted; any other violation keeps the real status.
    const acceptedKeys =
      travelOnly && options.confirmed ? [...review.carriedKeys, ...review.newKeys] : review.carriedKeys
    const nextStatus = statusWithAcceptedTravel(evaluation, acceptedKeys)
    const feasibilityOverride =
      nextStatus === 'INFEASIBLE' ? null : buildFeasibilityOverride(evaluation, acceptedKeys)

    setCompareEditWarning(null)
    setCompareEditStatus('updating')
    setCompareEditError('')
    setPlacesById((previous) => {
      const next = new Map(previous)
      next.set(String(alternative.id), alternative)
      return next
    })

    const previousCandidate = candidate
    const previousRanking = pipeline?.ranking || null
    const nextPlans = (pipeline?.candidates || []).map((c) =>
      String(c.planId || c.plan?.planId || '') === planId ? result.plan : c.plan
    )
    const nextRanking =
      (await rankCandidatePlans(pendingRequest, nextPlans).catch(() => null)) || previousRanking

    if (!mountedRef.current) return

    const updatedPlan = {
      ...result.plan,
      status: nextStatus,
      evaluation,
      feasibilityOverride,
      missing: (Array.isArray(evaluation?.reasons) ? evaluation.reasons : [])
        .map((reason) => reason?.userMessage || reason?.message || reason?.code)
        .filter(Boolean),
    }
    const nextCandidate = {
      ...candidate,
      planId,
      plan: updatedPlan,
      status: nextStatus,
      evaluation,
    }

    setEditedPlanIds((prev) => new Set([...prev, planId]))
    await applyCandidateToState(planId, nextCandidate, nextRanking)

    const groups = groupEvaluationReasons(evaluation, nextRanking, planId)
    const hasConflict =
      nextStatus === 'INFEASIBLE' ||
      groups.some((g) => g.key === 'openingHours' || g.key === 'travelTime' || g.key === 'budget' || g.key === 'schedule')

    if (hasConflict) {
      setCompareConflictNotice({
        planId,
        planTitle: updatedPlan.title || planId,
        status: nextStatus,
        changedTo: alternative.name,
        groups,
        previousCandidate,
        previousRanking,
      })
    } else {
      setCompareConflictNotice(null)
    }

    setCompareEditTarget(null)
    setCompareEditStatus('idle')
    setCompareEditError('')
    setActionNotice({
      kind: nextStatus === 'INFEASIBLE' ? 'warning' : 'success',
      message: `Updated stop to ${alternative.name} · Status: ${candidateStatusLabel(nextStatus)}.`,
    })
  }

  const handleUndoCompareEdit = async () => {
    if (!compareConflictNotice?.previousCandidate) return
    const { planId, previousCandidate, previousRanking } = compareConflictNotice
    await applyCandidateToState(planId, previousCandidate, previousRanking)
    setCompareConflictNotice(null)
    setActionNotice({
      kind: 'success',
      message: 'Restored the stop before your last edit.',
    })
  }
  const errorCopy = aiError ? aiErrorCopy(aiError) : null

  return (
    <section className="results-page">
      <Fireworks active={celebrate} onDone={() => setCelebrate(false)} />
      <header className="results-head">
        <div className="results-intro-copy">
          <p className="page-eyebrow">Step 2 of 3 · Results</p>
          <h1 className="results-title">Choose the itinerary that fits your trip</h1>
          <p className="results-subtitle muted">
            {pendingRequest?.preferences?.destination
              ? `Compare tailored itinerary options for ${pendingRequest.preferences.destination} and choose the plan that fits your trip.`
              : 'Explore recommended destinations and itineraries. Compare the details and choose the plan that fits your trip.'}
          </p>
        </div>
      </header>

      {actionNotice && (
        <div className="results-toast" role="status" aria-live="polite">
          <div className={`results-toast-card results-toast-card--${actionNotice.kind}`}>
            <Icon name={actionNotice.kind === 'success' ? 'check' : 'info'} size={18} />
            <span className="results-toast-message">{actionNotice.message}</span>
            {actionNotice.showSignInLink && (
              <Link to="/signin" state={{ from: '/results' }} className="results-toast-link">
                Sign in
              </Link>
            )}
            <button
              type="button"
              className="results-toast-close"
              aria-label="Dismiss notification"
              onClick={() => setActionNotice(null)}
            >
              <Icon name="close" size={14} />
            </button>
          </div>
        </div>
      )}
      {saveError && <p className="plan-alert-box alert-infeasible" role="alert">{saveError}</p>}

      <TripProgress currentStep={2} />

      <RequestSummary
        request={pendingRequest}
        onSaveDraft={handleSaveDraft}
        draftSaved={draftSaved}
        canSaveDraft={false}
      />

      {pendingRequest && aiLoading && aiCandidates.length === 0 && (
        <div className="generating-panel" aria-busy="true">
          <Loading
            variant="plane"
            message={streamProgress
              ? `Checking travel times & budget — option ${streamProgress.candidateIndex} of ${streamProgress.requestedCount}…`
              : 'Finding matching places and checking opening hours…'}
          />
          <p className="generating-note muted small">
            This usually takes 1–2 minutes. Each option is checked against your budget,
            opening hours, and travel times before it appears.
          </p>
          <div className="cards plan-comparison-grid skeleton-grid" aria-hidden="true">
            {Array.from({ length: PIPELINE_MAX_CANDIDATES }, (_, idx) => (
              <PlanSkeletonCard key={`skeleton-${idx}`} />
            ))}
          </div>
        </div>
      )}

      {pendingRequest && aiLoading && aiCandidates.length > 0 && (
        <div className="streaming-progress-bar" role="status" aria-live="polite" aria-busy="true">
          <span className="streaming-progress-dot" aria-hidden="true" />
          <span className="streaming-progress-text">
            {streamProgress
              ? `Checking travel times & budget — option ${streamProgress.candidateIndex} of ${streamProgress.requestedCount}…`
              : `Generating option ${Math.min(aiCandidates.length + 1, PIPELINE_MAX_CANDIDATES)} of ${PIPELINE_MAX_CANDIDATES}…`}
          </span>
          <span className="streaming-progress-count">
            {aiCandidates.length}/{PIPELINE_MAX_CANDIDATES} ready
          </span>
        </div>
      )}

      {pendingRequest && !aiLoading && aiError && (
        <ErrorMessage
          title={errorCopy.title}
          message={errorCopy.message}
          onRetry={loadAiPlan}
        />
      )}

      {pendingRequest && pipeline && (
        <>
          <SelectedCandidateBanner
            candidate={selectedCandidate}
            onClear={() => handleSelectCandidate(selectedCandidate)}
          />
          <PipelineNoticesBanner pipeline={pipeline} />
          {compareConflictNotice && (
            <div
              className={`revalidation-alert ${
                compareConflictNotice.status === 'INFEASIBLE' ? 'is-infeasible' : 'is-warning'
              }`}
              role="alert"
            >
              <div className="revalidation-alert-body">
                <div className="revalidation-alert-head">
                  <Icon name="alert" size={18} />
                  <strong>
                    {compareConflictNotice.status === 'INFEASIBLE'
                      ? `Constraint conflict after changing to ${compareConflictNotice.changedTo}`
                      : `Heads up after changing to ${compareConflictNotice.changedTo}`}
                  </strong>
                  <span className={`badge badge-${compareConflictNotice.status}`}>
                    {candidateStatusLabel(compareConflictNotice.status)}
                  </span>
                </div>
                <ul className="revalidation-alert-list">
                  {displayConflictReasons(compareConflictNotice.groups).map(({ group, reason }, idx) => (
                    <li key={`${group.key}-${reason.code}-${idx}`}>
                      <strong>{group.label}:</strong>{' '}
                      {reason.userMessage || reason.message || reason.code}
                      {reason.fixSuggestion ? ` (${reason.fixSuggestion})` : ''}
                    </li>
                  ))}
                </ul>
              </div>
              <div className="revalidation-alert-actions">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={handleUndoCompareEdit}
                >
                  Undo change
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => setCompareConflictNotice(null)}
                >
                  Dismiss
                </button>
              </div>
            </div>
          )}

          {!aiLoading && shownCandidates.length === 0 ? (
            <div className="empty-results-box">
              <span className="empty-icon" aria-hidden="true">
                <Icon name="compass" size={26} />
              </span>
              <h2>
                {pipeline.constraintConflict
                  ? 'No plan fits all your requirements'
                  : 'No candidate itineraries were returned'}
              </h2>
              {pipeline.constraintConflict ? (
                <ConstraintConflict
                  conflict={pipeline.constraintConflict}
                  candidates={hiddenCandidates}
                />
              ) : (
                <p className="muted">
                  {hiddenCandidates.length > 0
                    ? 'Every plan broke at least one of your trip constraints. See what to change below, then retry.'
                    : 'The assistant did not produce a usable schedule. Try adjusting your trip and retry.'}
                </p>
              )}
              <HiddenCandidatesNote candidates={hiddenCandidates} />
              <button
                type="button"
                className={`btn ${pipeline.constraintConflict?.askUser ? 'btn-outline' : 'btn-primary'}`}
                onClick={loadAiPlan}
              >
                Retry
              </button>
            </div>
          ) : aiCandidates.length > 0 ? (
            <CandidateComparison
              candidates={shownCandidates}
              request={pendingRequest}
              ranking={pipeline.ranking}
              selectedPlanId={selectedPlanId}
              placesById={placesById}
              onSelectPlan={handleSelectCandidate}
              onEditCandidateStop={handleEditCandidateStop}
              pendingSkeletonCount={
                aiLoading ? Math.max(0, PIPELINE_MAX_CANDIDATES - aiCandidates.length) : 0
              }
              notice={
                <>
                  {placeCatalogError && (
                    <p className="ai-plan-note ai-plan-note--warn">
                      <Icon name="alert" size={16} />
                      {placeCatalogError}. Showing the raw IDs for these places instead of
                      guessing names.
                    </p>
                  )}
                  <PartialResultsBanner pipeline={pipeline} />
                  <HiddenCandidatesNote candidates={hiddenCandidates} />
                </>
              }
            />
          ) : null}
        </>
      )}

      {!pendingRequest && (
        <div className="empty-results-box">
          <span className="empty-icon" aria-hidden="true">
            <Icon name="compass" size={26} />
          </span>
          <h2>Start with your trip details</h2>
          <p className="muted">
            Itineraries are created from the trip details you enter. No sample data is used.
            Add your dates, budget, and destination to see real plans.
          </p>
          <Link to="/" className="btn btn-primary">
            Create your itinerary
            <Icon name="arrowRight" size={15} />
          </Link>
        </div>
      )}

      {compareEditTarget && (
        <StopAlternativesDialog
          dayNumber={compareEditTarget.dayNumber}
          activity={compareEditTarget.activity}
          currentName={compareEditTarget.currentName}
          alternatives={compareEditTarget.alternatives}
          status={compareEditStatus}
          loading={compareEditTarget.loading}
          error={compareEditError || compareEditTarget.loadError}
          infeasibleWarning={compareEditWarning}
          onConfirmInfeasible={() => {
            if (compareEditWarning?.place) {
              void handleConfirmCompareStopChange(compareEditWarning.place, {
                confirmed: true,
                acceptedEvaluation: compareEditWarning.evaluation,
              })
            }
          }}
          onCancelInfeasible={() => setCompareEditWarning(null)}
          onConfirm={handleConfirmCompareStopChange}
          onClose={handleCloseCompareEdit}
        />
      )}
    </section>
  )
}
