import { Fragment, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  candidateStatusLabel,
  formatCostRange,
  getCandidateCost,
  getCandidateRanking,
  getCandidateWarnings,
  normalizeCandidateStatus,
  resolveDestinationName,
} from '../../services/api.js'
import {
  getDestinationImage,
  getDestinationLabel,
} from '../../services/destinationImages.js'
import { getPlaceImageUrl } from '../../services/placeImages.js'
import { fmtMoney } from '../../utils/money.js'
import { buildCalmCheckNotes, compareCandidatePlans, sharedDestination } from '../../services/planComparison.js'
import Icon from '../common/Icon.jsx'

function money(value) {
  return value == null ? 'Unverified' : fmtMoney(value)
}

function cleanStopName(value) {
  const raw = String(value || '').trim()
  if (!raw) return ''
  return raw.split(';')[0].trim() || raw
}

function resolveCatalogPlaceImage(pid, placesById) {
  if (!pid) return null
  const place = placesById?.get?.(String(pid)) || placesById?.[pid] || null
  return place?.images?.[0]?.url || getPlaceImageUrl(pid)
}

function statusClass(status) {
  return `badge badge-${normalizeCandidateStatus(status)}`
}

function countLabel(count, singular, plural = `${singular}s`) {
  return `${count} ${count === 1 ? singular : plural}`
}

function differenceTypeMeta(entry) {
  if (entry.uniqueNames?.length > 0 || entry.differenceType === 'unique') {
    return { label: 'Unique stops', icon: 'sparkle', tone: 'unique' }
  }
  if (entry.differenceType === 'order') {
    return { label: 'New stop order', icon: 'swap', tone: 'order' }
  }
  if (entry.differenceType === 'same') {
    return { label: 'Same route', icon: 'route', tone: 'same' }
  }
  return { label: 'Different stop mix', icon: 'compass', tone: 'mix' }
}

function CompactStatusBar({ sameDestinationPlans, notice }) {
  return (
    <div className="results-status-bar" role="note" aria-label="Comparison and status guide">
      <div className="results-status-bar-top">
        {sameDestinationPlans ? (
          <p className="same-destination-note">
            <Icon name="info" size={14} />
            <span>
              Same destination, different plans — route previews show what changes. Unverified
              details stay labeled and are never counted as 0.
            </span>
          </p>
        ) : (
          <p className="results-verification-note">
            <Icon name="info" size={14} />
            <span>
              Statuses, costs, and route checks reflect real verification results; unverified items
              are never counted as 0.
            </span>
          </p>
        )}
      </div>
      {notice}
    </div>
  )
}

const EDITABLE_STOP_TYPES = new Set(['sightseeing', 'attraction', 'dining', 'meal'])

function BackRoutePanel({ routes, uniqueNames, onEditStop }) {
  const days = Array.isArray(routes) ? routes : []
  return (
    <div className="plan-back-route" data-plan-no-flip>
      <div className="plan-back-route-head">
        <span className="plan-back-route-label">Route at a glance</span>
        {uniqueNames.length > 0 && (
          <span className="plan-back-route-count">
            {uniqueNames.length} {uniqueNames.length === 1 ? 'stop' : 'stops'} only here
          </span>
        )}
      </div>
      {days.length > 0 ? (
        <div className="plan-back-route-days">
          {days.map((day) => (
            <div className="plan-back-day" key={day.dayNumber}>
              <span className="plan-back-day-label">Day {day.dayNumber}</span>
              <ol>
                {day.stops.slice(0, 3).map((stop, stopIdx) => {
                  const canEditStop =
                    Boolean(onEditStop) && EDITABLE_STOP_TYPES.has(String(stop.type || '').toLowerCase())
                  return (
                    <li key={`${stop.activityId}-${stop.stopIndex || stopIdx}`} className={stop.unique ? 'is-unique' : ''}>
                      <span className="plan-back-stop-time">{stop.startTime}</span>
                      <span className="plan-back-stop-name">{cleanStopName(stop.name)}</span>
                      {stop.unique && <small>Only here</small>}
                      {canEditStop && (
                        <button
                          type="button"
                          className="route-stop-change-btn route-stop-change-btn--compact"
                          onClick={(event) => {
                            event.stopPropagation()
                            onEditStop(day.dayNumber, stop, stop.stopIndex || stopIdx + 1)
                          }}
                          aria-label={`Change ${stop.name} on Day ${day.dayNumber}`}
                        >
                          <Icon name="swap" size={11} />
                          <span>Change</span>
                        </button>
                      )}
                    </li>
                  )
                })}
              </ol>
            </div>
          ))}
        </div>
      ) : (
        <p className="plan-back-route-empty">
          Full stop-by-stop timing is in the plan details.
        </p>
      )}
    </div>
  )
}

function CandidateCard({
  candidate,
  entry,
  entriesCount,
  ranking,
  recommendedPlanId,
  selected,
  placesById,
  coverImage,
  sharedFallbackImage,
  onSelect,
  showDifference,
  active,
  flipped,
  canFlip,
  onHover,
  onToggleFlip,
  onEditStop,
}) {
  const status = normalizeCandidateStatus(candidate.status)
  const plan = candidate.plan || {}
  const cost = getCandidateCost(candidate)
  const warnings = getCandidateWarnings(candidate, ranking)
  const rank = getCandidateRanking(ranking, candidate.planId || plan.planId)
  const resolvedDestination = resolveDestinationName(plan.destinationId, placesById)
  const destination =
    getDestinationLabel(plan.destinationId, resolvedDestination, plan.title) ||
    resolvedDestination ||
    plan.destinationId
  const image =
    coverImage ||
    resolveCatalogPlaceImage(entry.leadPlaceId, placesById) ||
    plan.image ||
    getDestinationImage(plan.destinationId, destination, plan.title)
  const isInfeasible = status === 'INFEASIBLE'
  const candidatePlanId = candidate.planId || plan.planId
  const isRecommended =
    status === 'FEASIBLE' &&
    (recommendedPlanId !== undefined
      ? Boolean(recommendedPlanId && candidatePlanId === recommendedPlanId)
      : rank.kind === 'ranked' && rank.position === 1)
  const activityCount =
    plan.days?.reduce((count, day) => count + (day.activities?.length || 0), 0) || 0
  const dayCount = plan.days?.length || 0
  const detailUrl = `/selected?id=${encodeURIComponent(candidate.planId || plan.planId)}`
  const uniqueNames = entry.uniqueNames || []
  const highlightItems =
    entry.highlightItems?.length > 0
      ? entry.highlightItems
      : (entry.highlights || []).map((name) => ({
          placeId: '',
          name,
          intro: '',
          url: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${name}, Vietnam`)}`,
        }))
  const leadSpotLabel = cleanStopName(
    (placesById?.get?.(String(entry.leadPlaceId)) || placesById?.[entry.leadPlaceId])?.name ||
      highlightItems?.[0]?.name ||
      ''
  )
  const calmNotes = buildCalmCheckNotes(entry, candidate)
  const diffMeta = differenceTypeMeta(entry)
  const hasKnownCost = cost.complete || (cost.knownTotal != null && cost.knownTotal > 0)
  const flipLabel = flipped ? 'Show plan details' : 'Show what is different'
  const frontTabIndex = flipped ? -1 : undefined
  const backTabIndex = flipped ? undefined : -1
  const handleCardClick = (event) => {
    if (!canFlip) return
    if (event.target.closest('button, a, summary, input, select, textarea, [data-plan-no-flip]')) {
      return
    }
    onToggleFlip?.()
  }
  const handleCardKeyDown = (event) => {
    if (!canFlip || event.target !== event.currentTarget) return
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onToggleFlip?.()
    }
  }

  return (
    <article
      className={`card plan-card plan-flip-card plan-card--variant-${entry.index % 3} ${
        selected ? 'plan-card--selected' : ''
      } ${
        isInfeasible ? 'plan-card--infeasible' : ''
      } ${
        active ? 'plan-card--active' : ''
      } ${active === false ? 'plan-card--dim' : ''} ${flipped ? 'is-flipped' : ''}`}
      style={{ '--plan-flip-index': entry.index }}
      id={`compare-card-${entry.index + 1}`}
      data-testid={`plan-card-${entry.index + 1}`}
      role={canFlip ? 'group' : undefined}
      tabIndex={canFlip ? 0 : undefined}
      aria-label={canFlip ? `${destination || plan.destinationId}, option ${entry.index + 1}. ${flipLabel}.` : undefined}
      onClick={handleCardClick}
      onKeyDown={handleCardKeyDown}
      onMouseEnter={() => onHover?.(entry.index)}
      onMouseLeave={() => onHover?.(null)}
      onFocusCapture={() => onHover?.(entry.index)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) onHover?.(null)
      }}
    >
      <div className="plan-flip-scene">
        <div className={`plan-flip-inner ${flipped ? 'is-flipped' : ''}`}>
          <div className="plan-face plan-face-front" aria-hidden={flipped} inert={flipped ? '' : undefined}>
            <div
              className={`img-wrap candidate-img-wrap ${
                sharedFallbackImage ? `candidate-img-wrap--crop-${entry.index % 3}` : ''
              }`.trim()}
            >
              {image && (
                <img
                  src={image}
                  alt={`${destination} landscape`}
                  loading="lazy"
                  decoding="async"
                  onError={(e) => {
                    e.currentTarget.style.display = 'none'
                  }}
                />
              )}
              <div className="card-badges">
                <span className={statusClass(status)} data-testid={`candidate-status-${candidate.planId}`}>
                  {candidateStatusLabel(status)}
                </span>
                {isRecommended && (
                  <span className="badge badge-suggested" data-testid={`candidate-recommended-${candidate.planId}`}>
                    <Icon name="sparkle" size={13} />
                    Recommended
                  </span>
                )}
              </div>
              {leadSpotLabel && (
                <span className="card-lead-spot-pill" title={`Featured highlight: ${leadSpotLabel}`}>
                  <Icon name="mapPin" size={12} />
                  <span>{leadSpotLabel}</span>
                </span>
              )}
              {selected && (
                <div className="card-selected-ribbon">
                  <Icon name="check" size={14} />
                  Selected
                </div>
              )}
            </div>

            <div className="card-body">
              <span className="card-option-kicker">
                {entriesCount === 1 && isRecommended ? 'Recommended option' : `Option ${entry.index + 1}`}
              </span>
              <h3 className="card-plan-name">{entry.personaTitle || plan.title || destination}</h3>
              <p className="card-destination">
                {destination || plan.destinationId} · {dayCount} {dayCount === 1 ? 'day' : 'days'}
              </p>
              {entry.bestForLine && <p className="card-best-for">{entry.bestForLine}</p>}

              <div className="card-key-facts">
                <div className="card-fact">
                  <span className="card-fact-label">Pace</span>
                  <strong className="card-fact-value">{entry.paceLabel || 'Balanced pace'}</strong>
                  <span className="card-fact-sub">
                    {countLabel(activityCount, 'stop')}
                    {entry.mix.meals > 0 ? ` · ${countLabel(entry.mix.meals, 'meal')}` : ''}
                  </span>
                </div>
                <div className="card-fact">
                  {cost.complete ? (
                    <>
                      <span className="card-fact-label">{cost.estimated ? 'Estimated total' : 'Total cost'}</span>
                      <strong className="card-fact-value">{money(cost.knownTotal)}</strong>
                      <span className="card-fact-sub">
                        {cost.estimated ? 'Includes estimated prices' : 'Verified total'}
                      </span>
                    </>
                  ) : (
                    <>
                      <span className="card-fact-label">Known costs · partial</span>
                      <strong className="card-fact-value card-fact-value--partial">
                        {cost.knownTotal != null && cost.knownTotal > 0
                          ? money(cost.knownTotal)
                          : 'Price unverified'}
                      </strong>
                      <span className="card-fact-sub">
                        {cost.knownTotal != null && cost.knownTotal > 0
                          ? cost.estimated
                            ? 'Includes estimates; some prices unknown'
                            : 'Excludes unverified items'
                          : 'See breakdown in details'}
                      </span>
                    </>
                  )}
                </div>
              </div>

              {cost.budgetWarning && (
                <p className="ai-plan-note ai-plan-note--warn" data-testid="budget-warning">
                  <Icon name="alert" size={16} />
                  <span>{cost.budgetWarning}</span>
                </p>
              )}

              {highlightItems.length > 0 && (
                <div className="card-highlights">
                  <span className="card-section-label">Highlights</span>
                  <p className="card-highlights-list">
                    {highlightItems.map((item, idx) => (
                      <Fragment key={`${item.placeId || item.name}-${idx}`}>
                        {idx > 0 ? ' · ' : null}
                        <a
                          className="card-highlight-link"
                          href={item.url}
                          target="_blank"
                          rel="noreferrer noopener"
                          data-plan-no-flip
                          tabIndex={frontTabIndex}
                          title={item.intro ? `${item.name} — ${item.intro}` : `Open guide for ${item.name}`}
                        >
                          {cleanStopName(item.name)}
                        </a>
                      </Fragment>
                    ))}
                  </p>
                </div>
              )}

              {isInfeasible && (
                <div className="plan-infeasible-box" role="note">
                  <p className="plan-infeasible-title">
                    <Icon name="alert" size={15} />
                    <span>Why this option cannot be selected</span>
                  </p>
                  <p className="plan-infeasible-reason">
                    Breaks trip constraints
                    {warnings[0]?.message || plan.failReason
                      ? `: ${warnings[0]?.message || plan.failReason}`
                      : '.'}
                  </p>
                </div>
              )}

              <details className="card-why-disclosure" data-plan-no-flip>
                <summary className="card-why-summary">
                  <span>Why this plan?</span>
                  <span className="card-why-status">
                    {status === 'FEASIBLE'
                      ? 'Checks passed'
                      : isInfeasible
                        ? 'Constraint conflict'
                        : 'Needs review'}
                  </span>
                </summary>
                <div className="card-why-body">
                  {plan.title && plan.title !== entry.personaTitle && (
                    <p className="card-why-plan-title">{plan.title}</p>
                  )}
                  {showDifference && entry.difference && (
                    <p className="card-difference">{entry.difference}</p>
                  )}
                  {calmNotes.length > 0 && (
                    <ul className="card-calm-notes">
                      {calmNotes.map((note) => (
                        <li
                          key={`${note.title}-${note.detail}`}
                          className={`card-calm-note card-calm-note--${note.tone}`}
                        >
                          <strong>{note.title}:</strong> {note.detail}
                        </li>
                      ))}
                    </ul>
                  )}
                  {canFlip && (
                    <button
                      type="button"
                      className="card-inline-flip"
                      data-testid={`card-flip-${entry.index + 1}`}
                      aria-pressed={flipped}
                      tabIndex={frontTabIndex}
                      onClick={onToggleFlip}
                    >
                      <Icon name="swap" size={14} /> Compare route by day
                    </button>
                  )}
                </div>
              </details>
            </div>
          </div>

          {canFlip && (
            <div className="plan-face plan-face-back" aria-hidden={!flipped} inert={flipped ? undefined : ''}>
              <div className="plan-back-media">
                {image && (
                  <img
                    src={image}
                    alt={`${destination} landscape`}
                    loading="lazy"
                    decoding="async"
                    onError={(e) => {
                      e.currentTarget.style.display = 'none'
                    }}
                  />
                )}
                <div className="plan-back-media-copy">
                  <span className="card-index-label">Option {entry.index + 1} · compared</span>
                  <strong>{destination || plan.destinationId}</strong>
                  <span className={statusClass(status)}>{candidateStatusLabel(status)}</span>
                </div>
              </div>

              <div className="plan-back-body">
                <div className="plan-back-intro">
                  <div className="plan-back-intro-head">
                    <span className="plan-back-kicker">What’s different</span>
                    <span className={`plan-back-diff-chip plan-back-diff-chip--${diffMeta.tone}`}>
                      <Icon name={diffMeta.icon} size={13} />
                      {diffMeta.label}
                    </span>
                  </div>
                  <p>{entry.difference}</p>
                </div>

                {uniqueNames.length > 0 && (
                  <div className="plan-back-unique">
                    <span className="plan-back-section-label">
                      <Icon name="sparkle" size={13} />
                      {uniqueNames.length === 1
                        ? 'Only in this plan'
                        : `Only in this plan · ${uniqueNames.length} stops`}
                    </span>
                    <ul className="plan-back-unique-list">
                      {uniqueNames.slice(0, 5).map((name, idx) => (
                        <li key={`${name}-${idx}`}>{name}</li>
                      ))}
                      {uniqueNames.length > 5 && (
                        <li className="plan-back-unique-more">
                          +{uniqueNames.length - 5} more
                        </li>
                      )}
                    </ul>
                  </div>
                )}

                <div className="plan-diff-grid">
                  <div className="plan-diff-cell">
                    <span className="plan-diff-label">
                      <Icon name="clock" size={13} />
                      Pace
                    </span>
                    <strong className="plan-diff-value">
                      {entry.paceLabel || 'Balanced pace'}
                    </strong>
                    <small className="plan-diff-sub">
                      {countLabel(activityCount, 'activity', 'activities')} · {dayCount}{' '}
                      {dayCount === 1 ? 'day' : 'days'}
                    </small>
                  </div>
                  <div className="plan-diff-cell">
                    <span className="plan-diff-label">
                      <Icon name="mapPin" size={13} />
                      Unique stops
                    </span>
                    <strong
                      className={`plan-diff-value ${
                        uniqueNames.length === 0 ? 'plan-diff-value--muted' : ''
                      }`}
                    >
                      {uniqueNames.length === 0 ? 'None' : uniqueNames.length}
                    </strong>
                    <small className="plan-diff-sub">
                      {uniqueNames.length === 0
                        ? 'Shared with other plans'
                        : 'Only in this plan'}
                    </small>
                  </div>
                  <div className="plan-diff-cell">
                    <span className="plan-diff-label">
                      <Icon name="wallet" size={13} />
                      Known cost
                    </span>
                    <strong className="plan-diff-value">
                      {hasKnownCost ? money(cost.knownTotal) : 'Price unverified'}
                    </strong>
                    <small className="plan-diff-sub">
                      {cost.complete
                        ? cost.estimated ? 'estimated total' : 'verified total'
                        : hasKnownCost
                          ? 'partial total'
                          : 'unverified'}
                    </small>
                  </div>
                </div>

                <BackRoutePanel
                  routes={entry.routes}
                  uniqueNames={uniqueNames}
                  onEditStop={
                    onEditStop
                      ? (dayNum, stop, stopIndex) => onEditStop(candidate, dayNum, stop, stopIndex)
                      : undefined
                  }
                />

                <button
                  type="button"
                  className="plan-flip-back"
                  data-testid={`card-flip-back-${entry.index + 1}`}
                  aria-label={`Back to full details for option ${entry.index + 1}`}
                  tabIndex={backTabIndex}
                  onClick={onToggleFlip}
                >
                  <Icon name="arrowLeft" size={15} />
                  <span>Back to full details</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card-footer-action">
        <div className="card-action-buttons">
          <Link className="btn btn-sm btn-outline" to={detailUrl}>
            View details
          </Link>
          <button
            type="button"
            className={`btn btn-sm ${
              selected ? 'btn-selected-active' : isInfeasible ? 'btn-disabled' : 'btn-primary'
            }`}
            disabled={isInfeasible}
            title={
              isInfeasible
                ? 'Cannot select an infeasible plan. Adjust your request first.'
                : selected
                  ? 'This plan is saved to My Trips'
                  : 'Choose this plan'
            }
            onClick={() => onSelect?.(candidate)}
          >
            {selected ? (
              <>
                <Icon name="check" size={15} />
                Chosen
              </>
            ) : (
              'Choose plan'
            )}
          </button>
        </div>
      </div>
    </article>
  )
}

export function PlanSkeletonCard() {
  return (
    <div className="card plan-card plan-card--skeleton" aria-hidden="true">
      <div className="skeleton-block skeleton-media" />
      <div className="card-body">
        <div className="skeleton-block skeleton-line skeleton-line--sm" />
        <div className="skeleton-block skeleton-line skeleton-line--lg" />
        <div className="skeleton-block skeleton-line skeleton-line--md" />
      </div>
      <div className="card-footer-action">
        <div className="card-action-buttons">
          <div className="skeleton-block skeleton-btn" />
          <div className="skeleton-block skeleton-btn" />
        </div>
      </div>
    </div>
  )
}

export default function CandidateComparison({
  candidates,
  ranking,
  selectedPlanId,
  placesById,
  onSelectPlan,
  onEditCandidateStop,
  notice,
  pendingSkeletonCount = 0,
  request = null,
}) {
  const entries = useMemo(
    () => compareCandidatePlans(candidates, placesById, request),
    [candidates, placesById, request]
  )
  const cardVisuals = useMemo(() => {
    const usedUrls = new Set()
    const usedArchetypes = new Set()
    const urlCounts = new Map()
    const raw = entries.map((entry) => {
      const plan = entry.plan || {}
      const resolvedDestination = resolveDestinationName(plan.destinationId, placesById)
      const destination =
        getDestinationLabel(plan.destinationId, resolvedDestination, plan.title) ||
        resolvedDestination ||
        plan.destinationId

      const candidatePlaceIds = [
        entry.leadPlaceId,
        ...(entry.uniquePlaceIds || []),
        ...(entry.sightseeingPlaceIds || []),
        ...(entry.placeIds || []),
      ].filter(Boolean)

      let chosen = null
      for (const pid of candidatePlaceIds) {
        const url = resolveCatalogPlaceImage(pid, placesById)
        if (url && !usedUrls.has(url)) {
          chosen = url
          break
        }
      }
      if (!chosen && entry.leadPlaceId) {
        chosen = resolveCatalogPlaceImage(entry.leadPlaceId, placesById)
      }
      if (!chosen) {
        chosen = plan.image || getDestinationImage(plan.destinationId, destination, plan.title)
      }
      if (chosen) {
        usedUrls.add(chosen)
        urlCounts.set(chosen, (urlCounts.get(chosen) || 0) + 1)
      }

      const archetypePool = []
      if (entry.uniquePlaceIds?.length > 0) archetypePool.push('Explorer')
      if (entry.paceLabel === 'Relaxed pace') archetypePool.push('Relaxed')
      else if (entry.paceLabel === 'Packed pace') archetypePool.push('Packed')
      else archetypePool.push('Balanced')
      archetypePool.push('Classic', 'Scenic', 'Curated')
      const archetype =
        archetypePool.find((label) => !usedArchetypes.has(label)) || `Style ${entry.index + 1}`
      usedArchetypes.add(archetype)

      return { key: `${entry.id}-${entry.index}`, url: chosen, archetype }
    })

    const map = new Map()
    for (const item of raw) {
      map.set(item.key, {
        url: item.url,
        sharedFallback: Boolean(item.url && (urlCounts.get(item.url) || 0) > 1),
        archetype: item.archetype,
      })
    }
    return map
  }, [entries, placesById])
  const [hoveredIndex, setHoveredIndex] = useState(null)
  const [flippedIndexes, setFlippedIndexes] = useState(() => new Set())

  useEffect(() => {
    setHoveredIndex(null)
    setFlippedIndexes(new Set())
  }, [candidates])

  const activeIndex = hoveredIndex
  const canFlip = entries.length > 1
  const allFlipped = canFlip && entries.every((_, index) => flippedIndexes.has(index))
  const toggleCardFlip = (index) => {
    if (!canFlip) return
    setFlippedIndexes((previous) => {
      const next = new Set(previous)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }
  const toggleAllFlips = () => {
    if (!canFlip) return
    setFlippedIndexes(allFlipped ? new Set() : new Set(entries.map((_, index) => index)))
  }

  if (entries.length === 0) {
    return <p className="muted">No itineraries to compare.</p>
  }

  const sameDestination = sharedDestination(entries)
  const destinationName = sameDestination
    ? getDestinationLabel(sameDestination) || sameDestination
    : ''
  const sameDestinationPlans = sameDestination && entries.length > 1
  const feasibleEntryIds = new Set(
    entries
      .filter((entry) => normalizeCandidateStatus(entry.candidate?.status) === 'FEASIBLE')
      .map((entry) => entry.candidate?.planId || entry.plan?.planId)
      .filter(Boolean)
  )
  const rankedList = Array.isArray(ranking?.ranked) ? ranking.ranked : []
  const recommendedPlanId =
    rankedList.find((item) => item?.planId && feasibleEntryIds.has(item.planId))?.planId || null

  return (
    <section
      className="results-list"
      id="generated-itineraries"
      aria-labelledby="candidate-results-heading"
    >
      <div className="section-head">
        <div>
          <h2 id="candidate-results-heading">Find the plan that feels like you</h2>
          <p className="muted">
            Compare recommended destinations, stops, and daily pace to find your best fit.
            Tap a card to flip and see what is different.
          </p>
        </div>
        <div className="plan-compare-actions">
          <span className="count-pill">
            <Icon name="route" size={15} />
            {entries.length} {entries.length === 1 ? 'plan' : 'plans'}
            {sameDestinationPlans ? ` · ${destinationName}` : ''}
          </span>
          {canFlip && (
            <button
              type="button"
              className="plan-flip-all"
              data-testid="compare-flip-all"
              aria-pressed={allFlipped}
              onClick={toggleAllFlips}
            >
              <span className="plan-flip-all-icon" aria-hidden="true">
                <Icon name="swap" size={18} />
              </span>
              <span className="plan-flip-all-text">
                <strong>{allFlipped ? 'Show plan details' : 'Show differences'}</strong>
                <small>{allFlipped ? 'Return to front of all cards' : 'Tap to flip and compare plans'}</small>
              </span>
            </button>
          )}
        </div>
      </div>

      <CompactStatusBar sameDestinationPlans={sameDestinationPlans} notice={notice} />

      <div className="cards plan-comparison-grid">
        {entries.map((entry) => {
          const visual = cardVisuals.get(`${entry.id}-${entry.index}`)
          return (
            <CandidateCard
              key={`${entry.id}-${entry.index}`}
              candidate={entry.candidate}
              entry={entry}
              entriesCount={entries.length}
              ranking={ranking}
              recommendedPlanId={recommendedPlanId}
              selected={Boolean(selectedPlanId && selectedPlanId === entry.id)}
              placesById={placesById}
              coverImage={visual?.url}
              sharedFallbackImage={visual?.sharedFallback}
              onSelect={onSelectPlan}
              showDifference={entries.length > 1}
              active={activeIndex == null ? null : activeIndex === entry.index}
              flipped={flippedIndexes.has(entry.index)}
              canFlip={canFlip}
              onHover={setHoveredIndex}
              onToggleFlip={() => toggleCardFlip(entry.index)}
              onEditStop={onEditCandidateStop}
            />
          )
        })}
        {pendingSkeletonCount > 0 &&
          Array.from({ length: pendingSkeletonCount }, (_, idx) => (
            <PlanSkeletonCard key={`pending-skeleton-${idx}`} />
          ))}
      </div>
    </section>
  )
}
