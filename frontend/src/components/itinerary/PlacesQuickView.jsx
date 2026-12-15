import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Icon from '../common/Icon.jsx'
import { fetchPlaceCatalog, indexPlaces, safeSourceUrl } from '../../services/api.js'
import { getPlaceImageUrl } from '../../services/placeImages.js'

const TYPE_LABEL = {
  dining: 'Dining',
  meal: 'Dining',
  sightseeing: 'Sightseeing',
  attraction: 'Sightseeing',
}

const TYPE_CHIP_CLASS = {
  dining: 'pqv-chip--dining',
  meal: 'pqv-chip--dining',
  sightseeing: 'pqv-chip--sightseeing',
  attraction: 'pqv-chip--sightseeing',
}

function normalizeType(type) {
  if (type === 'meal') return 'dining'
  if (type === 'attraction') return 'sightseeing'
  return type === 'dining' || type === 'sightseeing' ? type : 'sightseeing'
}

function formatStopTime(activity) {
  const start = activity?.start || activity?.startTime || '--:--'
  const end = activity?.end || activity?.endTime || '--:--'
  return `${start} – ${end}`
}

function buildStops(days, placesById, resolveName) {
  const ordered = Array.isArray(days) ? days : []
  const stops = []
  ordered.forEach((day, dayIndex) => {
    const dayNumber = Number(day?.day ?? day?.dayNumber) || dayIndex + 1
    ;(day?.activities || []).forEach((activity) => {
      if (!activity?.placeId && !activity?.name) return
      const place = placesById?.get?.(String(activity?.placeId)) || null
      const placeId = activity?.placeId == null ? '' : String(activity.placeId)
      const resolved = resolveName?.(activity?.placeId)
      const resolvedName = resolved && resolved !== placeId ? resolved : null
      const fallbackName = activity?.name && activity.name !== placeId ? activity.name : null
      const name = place?.name || resolvedName || fallbackName || 'Unnamed place'
      const type = normalizeType(activity?.type || place?.type)
      const hours = place?.openingHours || place?.openHours || null
      const image = place?.images?.[0]?.url || getPlaceImageUrl(activity?.placeId)
      stops.push({
        key: `${dayNumber}-${activity?.activityId || activity?.placeId || stops.length}`,
        dayNumber,
        placeId: activity?.placeId || null,
        name,
        type,
        typeLabel: TYPE_LABEL[type] || 'Sightseeing',
        timeLabel: `Day ${dayNumber} · ${formatStopTime(activity)}`,
        hours: hours ? `Open ${hours}` : 'Opening hours unknown',
        description: place?.intro || place?.description || place?.descriptionEn || activity?.reason || 'A memorable stop on your itinerary.',
        image,
      })
    })
  })
  return stops
}

function cardOffset(index, active, total) {
  if (total <= 0) return 0
  let diff = index - active
  const half = total / 2
  if (diff > half) diff -= total
  if (diff < -half) diff += total
  return diff
}

export default function PlacesQuickView({ days, placesById, resolveName, destinationId, catalogManaged = false }) {
  const [remotePlacesById, setRemotePlacesById] = useState(() => new Map())
  const [active, setActive] = useState(0)
  const [direction, setDirection] = useState(0)
  const touchStartX = useRef(null)
  const stageRef = useRef(null)
  const placeMap = useMemo(() => {
    const merged = new Map(placesById || [])
    for (const [id, place] of remotePlacesById) merged.set(id, place)
    return merged
  }, [placesById, remotePlacesById])
  const stops = useMemo(() => buildStops(days, placeMap, resolveName), [days, placeMap, resolveName])
  const photoStopsCount = useMemo(
    () => stops.filter((stop) => Boolean(stop.image)).length,
    [stops]
  )
  const stopIds = useMemo(
    () => [...new Set(stops.map((stop) => stop.placeId).filter(Boolean).map(String))],
    [stops]
  )
  const stopIdsKey = stopIds.join('|')
  const total = stops.length

  useEffect(() => {
    if (catalogManaged || !stopIdsKey) {
      if (!stopIdsKey) setRemotePlacesById(new Map())
      return undefined
    }
    const missingIds = stopIdsKey
      .split('|')
      .filter((id) => id && !placesById?.has?.(id))
    if (!missingIds.length) return undefined
    let cancelled = false
    fetchPlaceCatalog({ ids: missingIds, destination: destinationId })
      .then((places) => {
        if (!cancelled) setRemotePlacesById(indexPlaces(places))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [catalogManaged, stopIdsKey, destinationId, placesById])

  useEffect(() => {
    setActive((current) => (total === 0 ? 0 : Math.min(current, total - 1)))
  }, [total])

  const goTo = useCallback((nextIndex, dir = 0) => {
    if (total <= 0) return
    const normalized = ((nextIndex % total) + total) % total
    setDirection(dir)
    setActive(normalized)
  }, [total])

  const prev = useCallback(() => goTo(active - 1, -1), [active, goTo])
  const next = useCallback(() => goTo(active + 1, 1), [active, goTo])

  useEffect(() => {
    const node = stageRef.current
    if (!node || total <= 1) return undefined
    let accumulated = 0
    let lastWheelAt = 0
    let lockedUntil = 0

    function onWheel(event) {
      const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 100 : 1
      const horizontal = Math.abs(event.deltaX) > Math.abs(event.deltaY)
      const raw = (horizontal ? event.deltaX : event.deltaY) * unit
      if (Math.abs(raw) < 1) return
      event.preventDefault()
      const now = Date.now()
      if (now - lastWheelAt > 220) accumulated = 0
      accumulated += raw
      lastWheelAt = now
      if (now < lockedUntil || Math.abs(accumulated) < 40) return
      lockedUntil = now + 460
      const step = accumulated > 0 ? 1 : -1
      accumulated = 0
      if (step > 0) next()
      else prev()
    }

    node.addEventListener('wheel', onWheel, { passive: false })
    return () => node.removeEventListener('wheel', onWheel)
  }, [next, prev, total])

  useEffect(() => {
    function onKeyDown(event) {
      if (event.defaultPrevented) return
      if (typeof document !== 'undefined' && document.querySelector('[role="dialog"]')) return
      const tag = event.target?.tagName?.toLowerCase()
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || event.target?.isContentEditable) return
      if (event.key === 'ArrowLeft') {
        event.preventDefault()
        prev()
      } else if (event.key === 'ArrowRight') {
        event.preventDefault()
        next()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [next, prev])

  if (total === 0 || photoStopsCount < 2) return null

  const activeStop = stops[active]
  const activePlace = activeStop?.placeId ? placeMap.get(String(activeStop.placeId)) : null
  const activeUrl = safeSourceUrl(activePlace?.sourceUrl) || safeSourceUrl(activePlace?.googlemapid)

  function onTouchStart(event) {
    touchStartX.current = event.touches?.[0]?.clientX ?? null
  }

  function onTouchEnd(event) {
    const startX = touchStartX.current
    touchStartX.current = null
    if (startX == null) return
    const endX = event.changedTouches?.[0]?.clientX
    if (endX == null) return
    const delta = endX - startX
    if (Math.abs(delta) < 40) return
    if (delta > 0) prev()
    else next()
  }

  return (
    <section className="places-quick-view selected-wide" aria-label="Places on your itinerary">
      <div className="pqv-shell">
        <div className="pqv-header">
          <div className="pqv-heading">
            <p className="pqv-eyebrow">QUICK VIEW</p>
            <h2 className="pqv-title">Places on your itinerary</h2>
            <p className="pqv-subtitle">Swipe, scroll, click a photo or use the ← → keys to preview every stop of your trip.</p>
          </div>
          <div className="pqv-nav" aria-label="Carousel navigation">
            <button type="button" className="pqv-nav-btn" onClick={prev} aria-label="Previous place">
              <Icon name="arrowLeft" size={20} />
            </button>
            <button type="button" className="pqv-nav-btn" onClick={next} aria-label="Next place">
              <Icon name="arrowRight" size={20} />
            </button>
          </div>
        </div>

        <div
          ref={stageRef}
          className="pqv-stage"
          onTouchStart={onTouchStart}
          onTouchEnd={onTouchEnd}
          data-direction={direction}
        >
          {stops.map((stop, index) => {
            const offset = cardOffset(index, active, total)
            const abs = Math.abs(offset)
            const visible = abs <= 2
            const isActive = offset === 0
            const scale = abs === 0 ? 1.06 : abs === 1 ? 0.952 : abs === 2 ? 0.868 : 0.8
            const shift = offset === 0
              ? 0
              : Math.sign(offset) * (abs === 1 ? 214 : abs === 2 ? 380 : 438)
            return (
              <button
                key={stop.key}
                type="button"
                className={`pqv-card${isActive ? ' is-active' : ''}${visible ? '' : ' is-hidden'}`}
                style={{
                  '--pqv-shift': `${shift}px`,
                  '--pqv-scale': scale,
                  zIndex: 10 - abs,
                }}
                onClick={() => { if (!isActive) goTo(index, offset > 0 ? 1 : -1) }}
                aria-label={`${stop.name}, stop ${index + 1} of ${total}`}
                aria-current={isActive ? 'true' : undefined}
                tabIndex={visible ? 0 : -1}
              >
                {stop.image ? (
                  <img src={stop.image} alt="" loading="lazy" className="pqv-card-img" />
                ) : (
                  <span className={`pqv-card-fallback pqv-card-fallback--${stop.type}`} aria-hidden="true">
                    <Icon name={stop.type === 'dining' ? 'utensils' : 'landmark'} size={34} />
                  </span>
                )}
              </button>
            )
          })}
        </div>

        <div className="pqv-info" aria-live="polite" key={activeStop.key}>
          <div className="pqv-place">
            <p className="pqv-stop-count">STOP {active + 1} OF {total}</p>
            <h3 className="pqv-place-name">
              {activeUrl ? (
                <a href={activeUrl} target="_blank" rel="noreferrer noopener" className="source-name-link">
                  {activeStop.name}
                  <Icon name="external" size={14} />
                </a>
              ) : (
                activeStop.name
              )}
            </h3>
            <div className="pqv-meta">
              <span className="pqv-chip pqv-chip--time">
                <Icon name="clock" size={13} />
                {activeStop.timeLabel}
              </span>
              <span className={`pqv-chip pqv-chip--category ${TYPE_CHIP_CLASS[activeStop.type] || ''}`}>
                {activeStop.typeLabel}
              </span>
              <span className="pqv-hours">{activeStop.hours}</span>
            </div>
          </div>
          <div className="pqv-note">
            <span className="pqv-note-accent" aria-hidden="true" />
            <div className="pqv-note-body">
              <p className="pqv-note-label">ABOUT THIS STOP</p>
              <p className="pqv-note-text">{activeStop.description}</p>
            </div>
          </div>
        </div>

        <div className="pqv-dots" role="tablist" aria-label="Stops">
          {stops.map((stop, index) => (
            <button
              key={stop.key}
              type="button"
              role="tab"
              className={`pqv-dot${index === active ? ' is-active' : ''}`}
              aria-selected={index === active}
              aria-label={`Go to stop ${index + 1}: ${stop.name}`}
              onClick={() => goTo(index, index > active ? 1 : -1)}
            />
          ))}
        </div>
      </div>
    </section>
  )
}
