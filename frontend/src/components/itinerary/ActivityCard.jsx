import { useRef, useState } from 'react'
import { fmtMoney } from '../../services/mockData.js'
import { safeSourceUrl } from '../../services/api.js'
import { getPlaceImageUrl } from '../../services/placeImages.js'
import Icon from '../common/Icon.jsx'

const TYPE_LABEL = {
  dining: 'Dining',
  meal: 'Dining',
  sightseeing: 'Sightseeing',
  attraction: 'Sightseeing',
}

const COST_STATUS_LABEL = {
  KNOWN: 'Price verified',
  UNVERIFIED: 'Price unverified',
  NO_DATA: 'Price unknown',
}

function parseClockMinutes(value) {
  const match = /^(\d{1,2}):(\d{2})$/.exec(String(value || '').trim())
  if (!match) return null
  const hours = Number(match[1])
  const minutes = Number(match[2])
  if (hours > 23 || minutes > 59) return null
  return hours * 60 + minutes
}

function formatDuration(startTime, endTime) {
  const start = parseClockMinutes(startTime)
  const end = parseClockMinutes(endTime)
  if (start == null || end == null || end <= start) return null
  const total = end - start
  const hours = Math.floor(total / 60)
  const minutes = total % 60
  if (hours === 0) return `${minutes}m`
  if (minutes === 0) return `${hours}h`
  return `${hours}h ${minutes}m`
}

function formatTransferWarning(prevEndTime, startTime, travelLeg) {
  if (!travelLeg || typeof travelLeg !== 'object') return null
  const rawMinutes = travelLeg.durationMin ?? travelLeg.travel_minutes
  if (rawMinutes == null || !Number.isFinite(Number(rawMinutes))) return null
  const durationMin = Math.round(Number(rawMinutes))
  const prev = parseClockMinutes(prevEndTime)
  const next = parseClockMinutes(startTime)
  if (prev != null && next != null && next >= prev && next - prev < durationMin + 5) {
    return 'Tight transfer'
  }
  if (durationMin >= 45) return 'Long transfer'
  return null
}

function costStatusClass(status) {
  return String(status || 'NO_DATA').toLowerCase().replace('_', '-')
}

function formatConnectorMeta(travelLeg) {
  if (!travelLeg || typeof travelLeg !== 'object') return null
  const rawMinutes = travelLeg.durationMin ?? travelLeg.travel_minutes
  const rawDistance = travelLeg.distanceKm ?? travelLeg.distance_km
  const minutes = rawMinutes != null && Number.isFinite(Number(rawMinutes)) && Number(rawMinutes) >= 0
    ? Math.round(Number(rawMinutes))
    : null
  const distance = rawDistance != null && Number.isFinite(Number(rawDistance)) && Number(rawDistance) >= 0
    ? Number(rawDistance)
    : null
  const parts = []
  if (minutes != null) parts.push(`${minutes} min`)
  if (distance != null) parts.push(`${Number(distance.toFixed(1))} km`)
  return parts.length > 0 ? parts.join(' · ') : null
}

function buildGoogleMapsUrl(name, place, activity, destinationLabel) {
  const lat = place?.lat ?? place?.latitude ?? activity?.lat ?? activity?.latitude
  const lng = place?.lng ?? place?.longitude ?? activity?.lng ?? activity?.longitude
  if (
    lat != null &&
    lng != null &&
    Number.isFinite(Number(lat)) &&
    Number.isFinite(Number(lng))
  ) {
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${lat},${lng}`)}`
  }
  const locationHint = place?.address || place?.city || destinationLabel || ''
  const query = [name, locationHint].filter(Boolean).join(', ')
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query || 'Vietnam')}`
}

function resolvePrice(rawCost, costStatus, referencePrice) {
  if (rawCost == null) {
    if (referencePrice) return { value: referencePrice, unit: '' }
    return { value: 'No data', unit: '' }
  }
  const numeric = Number(rawCost)
  if (costStatus === 'KNOWN' && numeric === 0) return { value: 'Free', unit: '' }
  if (Number.isFinite(numeric)) {
    return { value: numeric.toLocaleString('en-US'), unit: 'VND' }
  }
  return { value: fmtMoney(rawCost), unit: '' }
}

export default function ActivityCard({
  activity,
  place,
  travelLeg,
  prevEndTime = null,
  showConnector = Boolean(travelLeg),
  destinationLabel,
  source,
  onEditStop,
}) {
  const [thumbFailed, setThumbFailed] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [previewAbove, setPreviewAbove] = useState(false)
  const thumbRef = useRef(null)
  if (!activity) return null

  const isSightseeing = activity.type === 'sightseeing' || activity.type === 'attraction'
  const isDining = activity.type === 'dining' || activity.type === 'meal'
  const canEdit = Boolean(onEditStop && (isSightseeing || isDining))
  const thumbImage = thumbFailed ? null : getPlaceImageUrl(activity.placeId)

  function openThumbPreview() {
    if (!thumbImage) return
    const rect = thumbRef.current?.getBoundingClientRect()
    if (rect) {
      const spaceBelow = window.innerHeight - rect.bottom
      const spaceAbove = rect.top
      setPreviewAbove(spaceBelow < 210 && spaceAbove > spaceBelow)
    }
    setPreviewOpen(true)
  }

  function closeThumbPreview() {
    setPreviewOpen(false)
  }

  const rawCost = activity.cost ?? activity.estimatedCostVnd
  const costStatus = activity.costStatus || (rawCost == null ? 'NO_DATA' : 'KNOWN')
  const costStatusLabel = COST_STATUS_LABEL[costStatus] || costStatus

  const typeLabel = TYPE_LABEL[activity.type] || activity.type || 'Activity'
  const typeIcon = isDining ? 'utensils' : isSightseeing ? 'landmark' : 'mapPin'
  const cardTypeClass = isDining
    ? 'activity-card-dining'
    : isSightseeing
      ? 'activity-card-attraction'
      : ''
  const kindClass = isDining ? 'activity-kind-dining' : isSightseeing ? 'activity-kind-sightseeing' : ''

  const startTime = activity.start || activity.startTime || '--:--'
  const endTime = activity.end || activity.endTime || '--:--'
  const durationLabel = formatDuration(startTime, endTime)
  const name = place?.name || activity.name || 'Unnamed place'
  const sourceUrl = safeSourceUrl(source?.url)
  const sourceLabel = source?.label || 'source'
  const openingHours = place?.openingHours || null
  const referencePrice = place?.priceDisplay || null
  const connectorMeta = formatConnectorMeta(travelLeg)
  const transferWarning = formatTransferWarning(prevEndTime, startTime, travelLeg)
  const mapsUrl = buildGoogleMapsUrl(name, place, activity, destinationLabel)
  const price = resolvePrice(rawCost, costStatus, referencePrice)

  return (
    <div className="activity-item">
      {showConnector && (
        <div className="tl-connector" aria-hidden={connectorMeta ? undefined : 'true'}>
          <span className="tl-connector-line" aria-hidden="true" />
          {connectorMeta && (
            <span className="tl-leg">
              <Icon name="bus" size={14} />
              <span className="tl-leg-text">{connectorMeta}</span>
              {transferWarning && (
                <span className="tl-leg-warn">
                  <Icon name="alert" size={12} />
                  {transferWarning}
                </span>
              )}
            </span>
          )}
        </div>
      )}

      <div
        className={`activity-card ${cardTypeClass}`}
        data-place-id={activity.placeId}
      >
        <div className="activity-top">
          <div
            className="activity-thumb"
            ref={thumbRef}
            onMouseEnter={openThumbPreview}
            onMouseLeave={closeThumbPreview}
            onFocusCapture={openThumbPreview}
            onBlurCapture={closeThumbPreview}
          >
            <span className="activity-thumb-media" aria-hidden="true">
              {thumbImage ? (
                <img
                  src={thumbImage}
                  alt=""
                  loading="lazy"
                  onError={() => setThumbFailed(true)}
                />
              ) : (
                <span className="activity-thumb-fallback">
                  <Icon name={typeIcon} size={22} />
                </span>
              )}
            </span>
            {thumbImage && previewOpen && (
              <div
                className={`activity-thumb-preview${previewAbove ? ' is-above' : ''}`}
                aria-hidden="true"
              >
                <img src={thumbImage} alt="" loading="lazy" />
                <span className="activity-thumb-preview-name">{name}</span>
              </div>
            )}
          </div>

          <div className="activity-title-block">
            <span className={`activity-kind ${kindClass}`}>{typeLabel}</span>
            <div className="activity-name-row">
              <span className="activity-name-anchor">
                {sourceUrl ? (
                  <a
                    className="activity-name source-name-link"
                    href={sourceUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    title={`Open source: ${sourceLabel}`}
                    aria-label={`${name} — open source ${sourceLabel}`}
                  >
                    {name}
                    <Icon name="external" size={12} />
                  </a>
                ) : (
                  <span className="activity-name">{name}</span>
                )}
              </span>
            </div>
            <div className="activity-time-row">
              <Icon name="clock" size={14} />
              <span className="activity-time">{startTime} – {endTime}</span>
              {durationLabel && <span className="activity-duration">· {durationLabel}</span>}
            </div>
          </div>

          <div className="activity-price">
            <span className="activity-price-amount">
              <span className="activity-price-value">{price.value}</span>
              {price.unit && <span className="activity-price-unit">{price.unit}</span>}
            </span>
            <span className={`activity-price-status cost-status--${costStatusClass(costStatus)}`}>
              {costStatusLabel}
            </span>
          </div>
        </div>

        {activity.reason && <p className="activity-desc muted small">{activity.reason}</p>}

        <div className="activity-divider" aria-hidden="true" />

        <div className="activity-footer">
          <span className="activity-hours">
            <Icon name="clock" size={14} />
            {openingHours ? `Open ${openingHours}` : 'Opening hours unknown'}
          </span>
          <div className="activity-actions">
            <a
              className="activity-maps-link"
              href={mapsUrl}
              target="_blank"
              rel="noreferrer noopener"
              aria-label={`Open ${name} in Google Maps`}
            >
              Maps <span aria-hidden="true">↗</span>
            </a>
            {canEdit && (
              <button
                type="button"
                className="activity-edit-btn"
                onClick={() => onEditStop(activity)}
                aria-label={`Change ${name} for another stop`}
                title={`Change ${name} for another stop`}
              >
                <Icon name="swap" size={14} />
                <span>Change</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
