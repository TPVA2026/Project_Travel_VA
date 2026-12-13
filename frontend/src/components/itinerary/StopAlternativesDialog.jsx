import { useEffect, useMemo, useRef, useState } from 'react'
import { isCuratedPlace } from '../../services/itineraryEdit.js'
import { fmtMoney, roundVnd100k } from '../../services/mockData.js'
import Icon from '../common/Icon.jsx'

function cleanDisplayName(name) {
  const raw = String(name || '').trim()
  if (!raw) return ''
  return raw.split(';')[0].trim() || raw
}

function priceLabel(place) {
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
    place?.avgPricePerPersonVnd,
    place?.unitPriceVnd,
    place?.ticketPricesVnd?.adult,
  ].find((n) => n != null && Number.isFinite(Number(n)) && Number(n) > 0)
  if (fallbackPositive != null) return fmtMoney(fallbackPositive)
  if (place?.priceDisplay && !/^0(\s*vnd)?$/i.test(String(place.priceDisplay).trim())) {
    return place.priceDisplay
  }
  return place?.costStatus === 'UNVERIFIED' ? 'Price unverified' : 'No price data'
}

function costStatusClass(place) {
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
  onConfirm,
  onClose,
}) {
  const [selectedId, setSelectedId] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const dialogRef = useRef(null)
  const updating = status === 'updating'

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

  const startLabel = activity?.startTime || activity?.start || ''
  const endLabel = activity?.endTime || activity?.end || ''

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

        {!loading && alternatives.length > 0 && (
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
          {loading ? (
            <p className="stop-dialog-empty" role="status">Loading places…</p>
          ) : alternatives.length === 0 && !error ? (
            <p className="stop-dialog-empty">
              <Icon name="info" size={16} />
              No valid alternatives are open at this time. Your itinerary stays the same.
            </p>
          ) : filteredAlternatives.length === 0 && !error ? (
            <p className="stop-dialog-empty">
              <Icon name="info" size={16} />
              No places match &ldquo;{searchQuery.trim()}&rdquo;. Clear the search to see all {alternatives.length} options.
            </p>
          ) : alternatives.length > 0 && (
            <fieldset className="stop-options">
              <legend className="stop-options-legend">
                Valid alternatives for this time slot ({filteredAlternatives.length})
              </legend>
              {filteredAlternatives.map((place) => {
                const isSelected = String(place.id) === String(selectedId)
                const curated = isCuratedPlace(place)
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
                      disabled={updating}
                    />
                    <span className="stop-option-body">
                      <span className="stop-option-name-row">
                        <span className="stop-option-name">{cleanDisplayName(place.name)}</span>
                        {curated && <span className="stop-option-curated">Curated</span>}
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
                        <span className={`cost-status ${costStatusClass(place)}`}>
                          {priceLabel(place)}
                        </span>
                      </span>
                    </span>
                  </label>
                )
              })}
            </fieldset>
          )}
        </div>

        {error && (
          <p className="stop-dialog-error" role="alert">
            <Icon name="alert" size={15} />
            {error}
          </p>
        )}

        <footer className="stop-dialog-actions">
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
                Updating…
              </>
            ) : (
              <>
                <Icon name="check" size={16} />
                Apply change
              </>
            )}
          </button>
        </footer>
      </div>
    </div>
  )
}
