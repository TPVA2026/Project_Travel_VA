import { useRef, useState } from 'react'
import { safeSourceUrl } from '../../services/api.js'
import { getPlaceImageUrl } from '../../services/placeImages.js'
import { resolvePlaceCoords } from '../../data/curatedPlaceCoords.js'
import { FREE_LABEL, roundVnd100k } from '../../utils/money.js'
import Icon from '../common/Icon.jsx'

const TYPE_LABEL = {
  dining: 'Dining',
  meal: 'Dining',
  sightseeing: 'Sightseeing',
  attraction: 'Sightseeing',
}

/** value/unit pair for a price; 0 (also after rounding) reads "Free" with no unit. */
function priceText(amount) {
  return Number(amount) === 0
    ? { value: FREE_LABEL, unit: '' }
    : { value: Number(amount).toLocaleString('en-US'), unit: 'VND' }
}

const COST_STATUS_LABEL = {
  KNOWN: 'Price verified',
  UNVERIFIED: 'Price unverified',
  NO_DATA: 'No price data',
}
const MIN_DINING_PRICE_VND = 50000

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
  const minutes =
    rawMinutes != null && Number.isFinite(Number(rawMinutes)) && Number(rawMinutes) >= 0
      ? Math.round(Number(rawMinutes))
      : null
  const distance =
    rawDistance != null && Number.isFinite(Number(rawDistance)) && Number(rawDistance) >= 0
      ? Number(rawDistance)
      : null
  const parts = []
  if (minutes != null) parts.push(`${minutes} min`)
  if (distance != null) parts.push(`${Number(distance.toFixed(1))} km`)
  return parts.length > 0 ? parts.join(' · ') : null
}

export function buildGoogleMapsUrl(name, place, activity, destinationLabel, destinationId) {
  const safeGoogleUrl = safeSourceUrl(place?.googlemapid)
  if (safeGoogleUrl) return safeGoogleUrl
  const coords = resolvePlaceCoords(activity?.placeId, place, activity, destinationId)
  if (coords && !coords.approximate) {
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${coords.lat},${coords.lng}`)}`
  }
  const locationHint = place?.address || place?.city || destinationLabel || ''
  const query = [name, locationHint].filter(Boolean).join(', ')
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query || 'Vietnam')}`
}

function positiveNum(val) {
  if (val == null || val === '') return null
  const num = Number(val)
  return Number.isFinite(num) && num > 0 ? num : null
}

/**
 * Resolve display price for an activity card or map preview.
 * Guarantees unknown/unverified prices NEVER render as "0 VND".
 */
export function resolveActivityPrice(activity, place, diningEstimate = null) {
  const isDiningActivity = activity?.type === 'dining' || activity?.type === 'meal'
  const rawCost = activity?.cost ?? activity?.estimatedCostVnd
  const numeric = rawCost == null || rawCost === '' ? null : Number(rawCost)
  const reportedCostStatus = activity?.costStatus || (rawCost == null ? 'NO_DATA' : 'KNOWN')
  // Dining is budgeted at 50,000 VND minimum even if a stale plan says zero.
  const unsupportedDiningPrice = isDiningActivity && numeric != null && numeric < MIN_DINING_PRICE_VND
  const costStatus = unsupportedDiningPrice ? 'UNVERIFIED' : reportedCostStatus

  if (costStatus === 'KNOWN' && numeric === 0 && !isDiningActivity) {
    return {
      value: 'Free',
      unit: '',
      statusLabel: COST_STATUS_LABEL.KNOWN,
      statusKey: 'known',
    }
  }

  if (numeric != null && Number.isFinite(numeric) && numeric > 0) {
    const diningFloor = positiveNum(place?.planningPriceVnd) ?? MIN_DINING_PRICE_VND
    const displayAmount = isDiningActivity ? Math.max(numeric, diningFloor) : numeric
    return {
      ...priceText(Math.round(isDiningActivity ? displayAmount : roundVnd100k(numeric))),
      statusLabel: COST_STATUS_LABEL[unsupportedDiningPrice || place?.costStatus === 'UNVERIFIED' ? 'UNVERIFIED' : costStatus] || COST_STATUS_LABEL.KNOWN,
      statusKey: costStatusClass(unsupportedDiningPrice || place?.costStatus === 'UNVERIFIED' ? 'UNVERIFIED' : costStatus),
    }
  }

  const planningPrice = isDiningActivity
    ? Math.max(positiveNum(place?.planningPriceVnd) ?? positiveNum(place?.avgPricePerPersonVnd) ?? 0, MIN_DINING_PRICE_VND)
    : null
  if (planningPrice != null) {
    const planningStatus =
      place?.costStatus === 'UNVERIFIED' || costStatus === 'UNVERIFIED'
        ? 'UNVERIFIED'
        : costStatus
    return {
      ...priceText(Math.round(planningPrice)),
      statusLabel: COST_STATUS_LABEL[planningStatus] || COST_STATUS_LABEL.KNOWN,
      statusKey: costStatusClass(planningStatus),
    }
  }

  const ev = place?.diningEstimateEvidence
  const min = positiveNum(ev?.min)
  const max = positiveNum(ev?.max)
  const upper = positiveNum(ev?.upperPerPersonVnd)
  const unitPrice = positiveNum(place?.unitPriceVnd)
  const avgPrice = positiveNum(place?.avgPricePerPersonVnd ?? place?.priceVnd)
  const estAmount = positiveNum(diningEstimate?.perPersonVnd ?? diningEstimate?.amountVnd)
  const ticketAdult = positiveNum(place?.ticketPricesVnd?.adult)

  if (min != null && max != null) {
    const rMin = roundVnd100k(min)
    const rMax = roundVnd100k(max)
    return {
      ...(rMin === rMax
        ? priceText(rMin)
        : { value: `${rMin === 0 ? FREE_LABEL : rMin.toLocaleString('en-US')}–${rMax.toLocaleString('en-US')}`, unit: 'VND' }),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (upper != null && unitPrice != null && upper !== unitPrice) {
    const lo = roundVnd100k(Math.min(unitPrice, upper))
    const hi = roundVnd100k(Math.max(unitPrice, upper))
    return {
      ...(lo === hi
        ? priceText(lo)
        : { value: `${lo === 0 ? FREE_LABEL : lo.toLocaleString('en-US')}–${hi.toLocaleString('en-US')}`, unit: 'VND' }),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (upper != null) {
    return {
      ...(roundVnd100k(upper) === 0
        ? priceText(0)
        : { value: `Up to ${roundVnd100k(upper).toLocaleString('en-US')}`, unit: 'VND' }),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (estAmount != null) {
    return {
      ...(roundVnd100k(estAmount) === 0
        ? priceText(0)
        : { value: `~${roundVnd100k(estAmount).toLocaleString('en-US')}`, unit: 'VND' }),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (unitPrice != null) {
    return {
      ...priceText(roundVnd100k(unitPrice)),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (avgPrice != null) {
    return {
      ...priceText(roundVnd100k(avgPrice)),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  if (ticketAdult != null) {
    return {
      ...priceText(roundVnd100k(ticketAdult)),
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  const ref = typeof place?.priceDisplay === 'string' ? place.priceDisplay.trim() : ''
  if (ref && !/^0(\s*vnd)?$/i.test(ref)) {
    return {
      value: ref,
      unit: '',
      statusLabel: 'Estimated · Unverified',
      statusKey: 'unverified',
    }
  }

  return {
    value: costStatus === 'UNVERIFIED' ? 'Price unverified' : 'Price unknown',
    unit: '',
    statusLabel: costStatus === 'UNVERIFIED' ? 'Price unverified' : 'Price unknown',
    statusKey: costStatus === 'UNVERIFIED' ? 'unverified' : 'no-data',
    isEmpty: true,
  }
}

export default function ActivityCard({
  activity,
  place,
  travelLeg,
  prevEndTime = null,
  showConnector = Boolean(travelLeg),
  destinationLabel,
  destinationId,
  source,
  dayNumber = 1,
  stopIndex,
  stopKey,
  isHighlighted = false,
  diningEstimate = null,
  showPriceStatus = true,
  onHoverStop,
  onFocusMapStop,
  onEditStop,
}) {
  const [thumbFailed, setThumbFailed] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [previewAbove, setPreviewAbove] = useState(false)
  const [detailsOpen, setDetailsOpen] = useState(false)
  const thumbRef = useRef(null)
  if (!activity) return null

  const isSightseeing = activity.type === 'sightseeing' || activity.type === 'attraction'
  const isDining = activity.type === 'dining' || activity.type === 'meal'
  const canEdit = Boolean(onEditStop && (isSightseeing || isDining))
  const thumbImage = thumbFailed
    ? null
    : place?.images?.[0]?.url || getPlaceImageUrl(activity.placeId)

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
  const rawName = place?.name || activity.name || 'Unnamed place'
  const name = String(rawName).split(';')[0].trim() || rawName
  const sourceUrl = safeSourceUrl(source?.url)
  const sourceLabel = source?.label || 'source'
  const openingHours = place?.openingHours || null
  const connectorMeta = formatConnectorMeta(travelLeg)
  const transferWarning = formatTransferWarning(prevEndTime, startTime, travelLeg)
  const mapsUrl = buildGoogleMapsUrl(name, place, activity, destinationLabel, destinationId)
  const price = resolveActivityPrice(activity, place, diningEstimate)

  const cleanTag = (text) =>
    rawName.includes(';') ? String(text).replaceAll(rawName, name) : text
  const rawIntro = cleanTag(
    place?.intro || place?.descriptionEn || place?.description || activity.reason || ''
  )
  const isRoboticOsmIntro = /\bis mapped as a\b/i.test(rawIntro)
  const shortIntro = isRoboticOsmIntro ? '' : rawIntro
  const fullDesc = cleanTag(
    place?.descriptionEn || place?.description || (isRoboticOsmIntro ? rawIntro : '')
  )
  const hasExtraDetails = Boolean(
    place?.address ||
      (fullDesc && fullDesc !== shortIntro) ||
      place?.ticketPriceNotes ||
      place?.priceScopeNotes ||
      sourceUrl
  )
  const dayColorIndex = ((Number(dayNumber) - 1) % 4) + 1

  return (
    <div className="activity-item" id={stopKey ? `stop-card-${stopKey}` : undefined}>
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
        className={`activity-card ${cardTypeClass}${isHighlighted ? ' is-highlighted' : ''}`}
        data-place-id={activity.placeId}
        data-stop-key={stopKey}
        onClick={(event) => {
          if (!stopKey || !onFocusMapStop) return
          if (event.target.closest('a, button')) return
          onFocusMapStop(stopKey, dayNumber)
        }}
        onMouseEnter={() => stopKey && onHoverStop?.(stopKey)}
        onMouseLeave={() => stopKey && onHoverStop?.(null)}
        onFocusCapture={() => stopKey && onHoverStop?.(stopKey)}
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
            {stopIndex != null && (
              <span
                className={`stop-pin-badge stop-pin-badge--day-${dayColorIndex}`}
                title={`Day ${dayNumber}, stop #${stopIndex} on map`}
              >
                {stopIndex}
              </span>
            )}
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
            <div className="activity-kind-row">
              <span className={`activity-kind ${kindClass}`}>{typeLabel}</span>
              {place?.address && (
                <span className="activity-address-inline" title={place.address}>
                  {place.address}
                </span>
              )}
            </div>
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
                  <a
                    className="activity-name activity-name-map-link"
                    href={mapsUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                    title={`Open ${name} in Google Maps`}
                    aria-label={`${name} — open in Google Maps`}
                  >
                    {name}
                    <Icon name="external" size={12} />
                  </a>
                )}
              </span>
            </div>
            <div className="activity-time-row">
              <Icon name="clock" size={14} />
              <span className="activity-time">
                {startTime} – {endTime}
              </span>
              {durationLabel && <span className="activity-duration">· {durationLabel}</span>}
            </div>
          </div>

          <div className="activity-price">
            {!price.isEmpty && (
              <span className="activity-price-amount">
                <span className="activity-price-value">{price.value}</span>
                {price.unit && <span className="activity-price-unit">{price.unit}</span>}
              </span>
            )}
            {showPriceStatus && (
              <span className={`activity-price-status cost-status--${price.statusKey}`}>
                {price.statusLabel}
              </span>
            )}
          </div>
        </div>

        {shortIntro && (
          <p className="activity-desc activity-intro-clamp">{shortIntro}</p>
        )}

        {hasExtraDetails && detailsOpen && (
          <div className="activity-more-panel">
            {fullDesc && fullDesc !== shortIntro && <p className="activity-more-text">{fullDesc}</p>}
            {place?.address && (
              <p className="activity-more-meta">
                <strong>Address:</strong> {place.address}
              </p>
            )}
            {(place?.ticketPriceNotes || place?.priceScopeNotes) && (
              <p className="activity-more-meta">
                <strong>Price note:</strong> {place.ticketPriceNotes || place.priceScopeNotes}
              </p>
            )}
            {sourceUrl && (
              <p className="activity-more-meta">
                <strong>Source:</strong>{' '}
                <a href={sourceUrl} target="_blank" rel="noreferrer noopener">
                  {sourceLabel}
                </a>
              </p>
            )}
          </div>
        )}

        <div className="activity-divider" aria-hidden="true" />

        <div className="activity-footer">
          <span className="activity-hours">
            <Icon name="clock" size={14} />
            {openingHours ? `Open ${openingHours}` : 'Opening hours unknown'}
          </span>
          <div className="activity-actions">
            {hasExtraDetails && (
              <button
                type="button"
                className="activity-details-toggle"
                aria-expanded={detailsOpen}
                onClick={() => setDetailsOpen((open) => !open)}
              >
                {detailsOpen ? 'Less details' : 'More details'}
              </button>
            )}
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
