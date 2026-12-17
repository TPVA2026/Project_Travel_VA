import { useEffect, useMemo, useRef, useState } from 'react'
import { isCuratedPlace } from '../../services/itineraryEdit.js'
import { fmtMoney, roundVnd100k } from '../../utils/money.js'
import Icon from '../common/Icon.jsx'

function cleanDisplayName(name) {
  const raw = String(name || '').trim()
  if (!raw) return ''
  return raw.split(';')[0].trim() || raw
}

function priceLabel(place, isDining = false) {
  if (isDining) {
    // The amount the backend counts in the total; a missing price stays unknown.
    const amount = place?.priceVnd ?? place?.planningPriceVnd
    if (amount == null || !Number.isFinite(Number(amount))) return 'Price not available'
    const average = String(place?.priceType || '').toLowerCase() === 'range' ? ' (average)' : ''
    return `${Math.round(Number(amount)).toLocaleString('en-US')} VND/person${average}`
  }

  if (place?.priceVnd != null && Number.isFinite(Number(place.priceVnd))) {
    const val = Number(place.priceVnd)
    if (val === 0) {
      return place.costStatus === 'KNOWN' ? 'Free' : 'Price unverified'
    }
    if (val > 0) return fmtMoney(val)
  }
  const ev = place?.diningEstimateEvidence
  const min = ev?.min != null && Number(ev.min) > 0 ? Number(ev.min) : null
  const max = ev?.max != null && Number(ev.max) > 0 ? Number(ev.max) : null
  if (min != null && max != null) {
    const rMin = roundVnd100k(min)
    const rMax = roundVnd100k(max)
    return rMin === rMax
      ? `${rMin.toLocaleString('en-US')} VND`
      : `${rMin.toLocaleString('en-US')}–${rMax.toLocaleString('en-US')} VND`
  }
  if (max != null) return `Up to ${roundVnd100k(max).toLocaleString('en-US')} VND`
  const fallbackPositive = [
    place?.planningPriceVnd,
    place?.avgPricePerPersonVnd,
    place?.unitPriceVnd,
    place?.ticketPricesVnd?.adult,
  ].find((n) => n != null && Number.isFinite(Number(n)) && Number(n) > 0)
  if (fallbackPositive != null) {
    return fmtMoney(fallbackPositive)
  }
  if (place?.priceDisplay && !/^0(\s*vnd)?$/i.test(String(place.priceDisplay).trim())) {
    return place.priceDisplay
  }
  return place?.costStatus === 'UNVERIFIED' ? 'Price unverified' : 'No price data'
}

function costStatusClass(place, isDining = false) {
  if (isDining) {
    const amount = place?.priceVnd ?? place?.planningPriceVnd
    if (amount == null || place?.costStatus === 'UNVERIFIED') return 'cost-status--unverified'
  }
  const status = String(place?.costStatus || 'NO_DATA').toLowerCase().replace('_', '-')
  return `cost-status--${status}`
}

function stopKindLabel(activity) {
  const type = activity?.type
  if (type === 'dining' || type === 'meal') return 'dining'
  return 'sightseeing'
}

export default function StopAlternativesDialog({
  dayNumber,
  activity,
  currentName,
  alternatives = [],
  loading = false,
  status = 'idle',
  error = '',
  confirmWarning = null,
  infeasibleWarning = null,
  onConfirmWarning,
  onCancelWarning,
  onConfirmInfeasible,
  onCancelInfeasible,
  onConfirm,
  onClose,
}) {
  const [selectedId, setSelectedId] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const dialogRef = useRef(null)
  const updating = status === 'updating' || status === 'checking'
  const confirmationPending = Boolean(confirmWarning || infeasibleWarning)

  useEffect(() => {
    const previouslyFocused = document.activeElement
    dialogRef.current?.focus()
    return () => {
      if (previouslyFocused && typeof previouslyFocused.focus === 'function') {
        previouslyFocused.focus()
      }
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !updating) onClose()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [onClose, updating])

  const filteredAlternatives = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return alternatives
    return alternatives.filter((place) => {
      const hay = [place.name, place.nameEn, place.address]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
      return hay.includes(q)
    })
  }, [alternatives, searchQuery])

  const selected = useMemo(
    () => alternatives.find((place) => String(place.id) === String(selectedId)) || null,
    [alternatives, selectedId]
  )
  const infeasibleReasons = (infeasibleWarning?.groups || [])
    .flatMap((group) => group.reasons || [])
    .map((reason) => reason.userMessage || reason.message || reason.code)
    .filter(Boolean)
  const travelOnly = Boolean(infeasibleWarning?.travelOnly)
  const shownInfeasibleReasons = infeasibleReasons.slice(0, 3)
  const startLabel = activity?.startTime || activity?.start || ''
  const endLabel = activity?.endTime || activity?.end || ''
  const isDiningSlot = stopKindLabel(activity) === 'dining'

  return (
    <div
      className="stop-dialog-backdrop"
      onMouseDown={() => {
        if (!updating) onClose()
      }}
    >
      <div
        className="stop-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="stop-dialog-title"
        tabIndex={-1}
        ref={dialogRef}
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header className="stop-dialog-head">
          <div>
            <p className="page-eyebrow">Edit stop · Day {dayNumber}</p>
            <h2 id="stop-dialog-title">Change this {stopKindLabel(activity)} stop</h2>
          </div>
          <button
            type="button"
            className="stop-dialog-close"
            aria-label="Close"
            onClick={onClose}
            disabled={updating}
          >
            <Icon name="close" size={18} />
          </button>
        </header>

        <div className="stop-dialog-current">
          <span className="stop-current-label">Current stop</span>
          <strong className="stop-current-name">{cleanDisplayName(currentName) || 'Unknown place'}</strong>
          {(startLabel || endLabel) && (
            <span className="stop-current-time">
              <Icon name="clock" size={14} />
              {startLabel}
              {endLabel ? `–${endLabel}` : ''}
            </span>
          )}
        </div>

        {!loading && alternatives.length > 0 && !confirmationPending && (
          <div className="stop-dialog-search">
            <input
              type="search"
              className="stop-dialog-search-input"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search alternatives by name or address..."
              aria-label="Search alternatives by name or address"
              disabled={updating}
            />
          </div>
        )}

        <div className="stop-dialog-list">
          {infeasibleWarning ? (
            <div className="stop-dialog-infeasible" role="alert">
              <div className="stop-dialog-warning-head">
                <Icon name="alert" size={16} />
                <strong>
                  {travelOnly
                    ? `${cleanDisplayName(infeasibleWarning.place?.name)} is far from your route.`
                    : `Changing to ${cleanDisplayName(infeasibleWarning.place?.name)} makes this itinerary infeasible.`}
                </strong>
              </div>
              {!travelOnly && (
                <div className="stop-dialog-status-pill" aria-label="Status INFEASIBLE">
                  INFEASIBLE
                </div>
              )}
              {shownInfeasibleReasons.length > 0 ? (
                <ul className="stop-dialog-infeasible-reasons">
                  {shownInfeasibleReasons.map((reason, index) => (
                    <li key={index} title={reason}>{reason}</li>
                  ))}
                </ul>
              ) : (
                <p className="stop-dialog-warning-text">
                  The evaluator did not return a specific reason.
                </p>
              )}
              <strong className="stop-dialog-risk">
                {travelOnly
                  ? 'You may arrive late. Do you still want to change to this place?'
                  : 'You can still change it, but the itinerary will stay not feasible.'}
              </strong>
            </div>
          ) : confirmWarning ? (
            <div className="stop-dialog-warning" role="alert">
              <div className="stop-dialog-warning-head">
                <Icon name="alert" size={16} />
                <strong>Far from your current route</strong>
              </div>
              <p className="stop-dialog-warning-text">
                {cleanDisplayName(confirmWarning.place?.name)} is about{' '}
                {confirmWarning.distanceKm.toFixed(1)} km from the nearest itinerary stop.
              </p>
            </div>
          ) : loading ? (
            <p className="stop-dialog-empty" role="status">
              {isDiningSlot ? 'Checking restaurants for this time slot…' : 'Loading alternatives…'}
            </p>
          ) : alternatives.length === 0 && !error ? (
            <p className="stop-dialog-empty">
              <Icon name="info" size={16} />
              No alternatives are available for this time slot.
            </p>
          ) : filteredAlternatives.length === 0 && !error ? (
            <p className="stop-dialog-empty">
              <Icon name="info" size={16} />
              No places match &ldquo;{searchQuery.trim()}&rdquo;. Clear the search to see all {alternatives.length} options.
            </p>
          ) : alternatives.length > 0 && (
            <fieldset className="stop-options">
              <legend className="stop-options-legend">
                Alternatives for this time slot ({filteredAlternatives.length})
              </legend>
              {filteredAlternatives.map((place) => {
                const isSelected = String(place.id) === String(selectedId)
                const curated = place.assessment ? place.assessment.curated : !isDiningSlot && isCuratedPlace(place) && place.nearCurrentStop === true
                const notes = place.assessment?.notes || []
                const distanceKm = place?.distanceWarningKm
                return (
                  <label
                    key={place.id}
                    className={`stop-option${isSelected ? ' is-selected' : ''}`}
                  >
                    <input
                      type="radio"
                      name="stop-alternative"
                      value={place.id}
                      checked={isSelected}
                      onChange={() => setSelectedId(place.id)}
                      disabled={updating || confirmationPending}
                    />
                    <span className="stop-option-body">
                      <span className="stop-option-name-row">
                        <span className="stop-option-name">{cleanDisplayName(place.name)}</span>
                        {curated && <span className="stop-option-curated">Curated</span>}
                        {!curated && Number.isFinite(distanceKm) && (
                          <span className="stop-option-distance-warn">Far from route</span>
                        )}
                      </span>
                      {place.address && (
                        <span className="stop-option-address">{place.address}</span>
                      )}
                      <span className="stop-option-meta">
                        {place.openingHours && (
                          <span className="stop-option-meta-item">
                            <Icon name="clock" size={13} />
                            {place.openingHours}
                          </span>
                        )}
                        <span className={`cost-status ${costStatusClass(place, isDiningSlot)}`}>
                          {priceLabel(place, isDiningSlot)}
                        </span>
                        {!curated && Number.isFinite(distanceKm) && (
                          <span className="stop-option-distance-note">
                            <Icon name="mapPin" size={13} />
                            ~{distanceKm.toFixed(1)} km from nearby stops
                          </span>
                        )}
                      </span>
                      {notes.length > 0 && (
                        <span className="stop-option-notes">
                          {notes.map((note) => (
                            <span key={note}>{note}</span>
                          ))}
                        </span>
                      )}
                    </span>
                  </label>
                )
              })}
            </fieldset>
          )}
        </div>

        {error && !confirmWarning && !infeasibleWarning && (
          <p className="stop-dialog-error" role="alert">
            <Icon name="alert" size={15} />
            {error}
          </p>
        )}

        <footer className="stop-dialog-actions">
          {infeasibleWarning ? (
            <>
              <button
                type="button"
                className="btn btn-outline"
                onClick={onCancelInfeasible}
                disabled={updating}
              >
                Keep current stop
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={onConfirmInfeasible}
                disabled={updating}
              >
                {travelOnly ? 'Yes, change it' : 'Apply anyway'}
              </button>
            </>
          ) : confirmWarning ? (
            <>
              <button
                type="button"
                className="btn btn-outline"
                onClick={onCancelWarning}
                disabled={updating}
              >
                Keep current stop
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={onConfirmWarning}
                disabled={updating}
              >
                Yes, change it
              </button>
            </>
          ) : (
            <>
            <button
              type="button"
              className="btn btn-outline"
              onClick={onClose}
              disabled={updating}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onConfirm(selected)}
              disabled={!selected || updating || filteredAlternatives.length === 0}
            >
              {updating ? (
                <>
                  <Icon name="refresh" size={16} className="spin" />
                  {status === 'checking' ? 'Checking feasibility…' : 'Updating…'}
                </>
              ) : (
                <>
                  <Icon name="check" size={16} />
                  Apply change
                </>
              )}
            </button>
            </>
          )}
        </footer>
      </div>
    </div>
  )
}
