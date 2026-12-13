import { useEffect, useMemo, useRef, useState } from 'react'
import L from 'leaflet'
import { resolvePlaceCoords } from '../../data/curatedPlaceCoords.js'
import { getPlaceImageUrl } from '../../services/placeImages.js'
import { buildGoogleMapsUrl, resolveActivityPrice } from './ActivityCard.jsx'
import { buildStopKey } from '../../services/itineraryEdit.js'
import Icon from '../common/Icon.jsx'

export const DAY_COLORS = ['#a45b28', '#1d6f72', '#4f46e5', '#b45309']

export function getDayColor(dayNumber) {
  const index = Math.max(0, (Number(dayNumber) || 1) - 1) % DAY_COLORS.length
  return DAY_COLORS[index]
}

function isBrowserMapSupported() {
  if (typeof window === 'undefined' || typeof document === 'undefined') return false
  const ua = String(window.navigator?.userAgent || '')
  if (/jsdom/i.test(ua)) return false
  return true
}

function escapeHtml(value) {
  return String(value || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function buildNumberedIcon(stopIndex, dayNumber, isActive) {
  const color = getDayColor(dayNumber)
  const cls = `itinerary-map-pin${isActive ? ' is-active' : ''}`
  return L.divIcon({
    className: 'itinerary-map-pin-wrapper',
    html: `<span class="${cls}" style="--pin-color:${color}">${escapeHtml(stopIndex)}</span>`,
    iconSize: isActive ? [36, 36] : [30, 30],
    iconAnchor: isActive ? [18, 18] : [15, 15],
  })
}

export default function ItineraryMap({
  days = [],
  placesById,
  diningEstimateByKey,
  destinationId,
  destinationLabel,
  selectedScheduleDay = 'all',
  activeStopKey = null,
  onSelectStop,
  onClearActiveStop,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const routeLayerRef = useRef(null)
  const markersByKeyRef = useRef(new Map())
  const rafRef = useRef(null)
  const viewportScopeRef = useRef('')
  const [mapReady, setMapReady] = useState(false)

  const visibleDays = useMemo(() => {
    if (!Array.isArray(days)) return []
    if (selectedScheduleDay === 'all') return days
    return days.filter((d) => Number(d.day || d.dayNumber) === Number(selectedScheduleDay))
  }, [days, selectedScheduleDay])

  const stops = useMemo(() => {
    const items = []
    for (const day of visibleDays) {
      const dayNumber = Number(day.day || day.dayNumber) || 1
      const activities = Array.isArray(day.activities) ? day.activities : []
      activities.forEach((act, idx) => {
        const stopIndex = idx + 1
        const key = buildStopKey(dayNumber, stopIndex)
        const place =
          placesById?.get?.(String(act.placeId)) || placesById?.[act.placeId] || null
        const coords = resolvePlaceCoords(act.placeId, place, act, destinationId)
        if (!coords) return
        const rawName = place?.name || act.name || 'Unnamed stop'
        const name = String(rawName).split(';')[0].trim() || rawName
        const rawActivityKey = act.activityId ? String(act.activityId) : key
        const diningEstimate = diningEstimateByKey?.get?.(rawActivityKey) || null
        items.push({
          key,
          dayNumber,
          stopIndex,
          activity: act,
          place,
          name,
          lat: coords.lat,
          lng: coords.lng,
          approximate: coords.approximate,
          startTime: act.start || act.startTime || '--:--',
          endTime: act.end || act.endTime || '--:--',
          openingHours: place?.openingHours || null,
          thumbImage: place?.images?.[0]?.url || getPlaceImageUrl(act.placeId),
          price: resolveActivityPrice(act, place, diningEstimate),
          mapsUrl: buildGoogleMapsUrl(name, place, act, destinationLabel, destinationId),
        })
      })
    }
    return items
  }, [visibleDays, placesById, diningEstimateByKey, destinationId, destinationLabel])

  const activeStop = useMemo(
    () => stops.find((s) => s.key === activeStopKey) || null,
    [stops, activeStopKey]
  )

  const dayLegend = useMemo(() => {
    const seen = new Map()
    for (const stop of stops) {
      if (!seen.has(stop.dayNumber)) {
        seen.set(stop.dayNumber, {
          dayNumber: stop.dayNumber,
          color: getDayColor(stop.dayNumber),
          count: 0,
        })
      }
      seen.get(stop.dayNumber).count += 1
    }
    return [...seen.values()]
  }, [stops])

  const fitAllStops = () => {
    const map = mapRef.current
    if (!map || stops.length === 0) return
    try {
      if (stops.length === 1) {
        map.setView([stops[0].lat, stops[0].lng], 14, { animate: true })
        return
      }
      const bounds = L.latLngBounds(stops.map((s) => [s.lat, s.lng]))
      map.fitBounds(bounds, { padding: [42, 42], maxZoom: 15, animate: true })
    } catch {
      // Ignore map resize errors during teardown.
    }
  }

  // Initialize Leaflet map once on mount (guarded for SSR / jsdom)
  useEffect(() => {
    if (!isBrowserMapSupported()) return undefined
    const el = containerRef.current
    if (!el || mapRef.current) return undefined

    let map = null
    try {
      map = L.map(el, {
        zoomControl: true,
        scrollWheelZoom: false,
      })
      const primaryTiles = L.tileLayer('/osm-tiles/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        maxZoom: 19,
      })
      let fellBack = false
      primaryTiles.on('tileerror', () => {
        if (fellBack || !mapRef.current) return
        fellBack = true
        L.tileLayer(
          'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
          {
            attribution: 'Tiles © Esri',
            maxZoom: 19,
          }
        ).addTo(mapRef.current)
      })
      primaryTiles.addTo(map)
      const layerGroup = L.layerGroup().addTo(map)
      mapRef.current = map
      routeLayerRef.current = layerGroup
      setMapReady(true)
    } catch {
      return undefined
    }

    return () => {
      if (rafRef.current != null && typeof window !== 'undefined') {
        window.cancelAnimationFrame?.(rafRef.current)
        rafRef.current = null
      }
      markersByKeyRef.current.clear()
      routeLayerRef.current = null
      if (mapRef.current) {
        try {
          mapRef.current.remove()
        } catch {
          // Ignore Leaflet DOM teardown errors when container is already detached.
        }
        mapRef.current = null
      }
      setMapReady(false)
    }
  }, [])

  // Rebuild polylines and markers when stops or day filter changes
  useEffect(() => {
    const map = mapRef.current
    const layer = routeLayerRef.current
    if (!map || !layer || !mapReady) return

    try {
      layer.clearLayers()
      markersByKeyRef.current.clear()

      if (stops.length === 0) return

      const byDay = new Map()
      for (const stop of stops) {
        if (!byDay.has(stop.dayNumber)) byDay.set(stop.dayNumber, [])
        byDay.get(stop.dayNumber).push(stop)
      }

      for (const [dayNumber, dayStops] of byDay.entries()) {
        if (dayStops.length >= 2) {
          const latLngs = dayStops.map((s) => [s.lat, s.lng])
          const hasApprox = dayStops.some((s) => s.approximate)
          L.polyline(latLngs, {
            color: getDayColor(dayNumber),
            weight: 3.5,
            opacity: 0.82,
            dashArray: hasApprox ? '6 6' : undefined,
          }).addTo(layer)
        }
      }

      for (const stop of stops) {
        const marker = L.marker([stop.lat, stop.lng], {
          icon: buildNumberedIcon(stop.stopIndex, stop.dayNumber, stop.key === activeStopKey),
          title: `${stop.name} (Day ${stop.dayNumber} #${stop.stopIndex})`,
          zIndexOffset: stop.key === activeStopKey ? 600 : stop.stopIndex,
        })
        marker.on('click', () => {
          onSelectStop?.(stop.key, stop.dayNumber)
        })
        marker.addTo(layer)
        markersByKeyRef.current.set(stop.key, { marker, stop })
      }

      const viewportScope = `${destinationId || ''}:${selectedScheduleDay}:${stops.length}`
      const scopeChanged = viewportScopeRef.current !== viewportScope
      viewportScopeRef.current = viewportScope

      if (scopeChanged || !activeStop) {
        if (stops.length === 1) {
          map.setView([stops[0].lat, stops[0].lng], 14, { animate: true })
        } else {
          const bounds = L.latLngBounds(stops.map((s) => [s.lat, s.lng]))
          map.fitBounds(bounds, { padding: [42, 42], maxZoom: 15, animate: true })
        }
      }
      if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
        rafRef.current = window.requestAnimationFrame(() => {
          rafRef.current = null
          mapRef.current?.invalidateSize?.()
        })
      }
    } catch {
      // Ignore transient Leaflet errors if container unmounts mid-update.
    }
  }, [stops, mapReady]) // eslint-disable-line react-hooks/exhaustive-deps

  // 2-way sync: update highlighted marker icon & pan smoothly when activeStopKey changes
  useEffect(() => {
    const map = mapRef.current
    if (!map || !mapReady) return
    try {
      for (const [key, entry] of markersByKeyRef.current.entries()) {
        const isActive = key === activeStopKey
        entry.marker.setIcon(
          buildNumberedIcon(entry.stop.stopIndex, entry.stop.dayNumber, isActive)
        )
        entry.marker.setZIndexOffset(isActive ? 700 : entry.stop.stopIndex)
      }
      if (activeStop) {
        map.panTo([activeStop.lat, activeStop.lng], { animate: true, duration: 0.35 })
      }
    } catch {
      // Ignore transient Leaflet errors.
    }
  }, [activeStopKey, activeStop, mapReady])

  return (
    <div className="itinerary-map-shell" aria-label="Interactive route map">
      <div className="itinerary-map-toolbar">
        <div className="itinerary-map-legend" aria-label="Map day colors">
          {dayLegend.map((entry) => (
            <span key={entry.dayNumber} className="map-legend-pill">
              <span
                className="map-legend-dot"
                style={{ backgroundColor: entry.color }}
                aria-hidden="true"
              />
              Day {entry.dayNumber}
              <small>({entry.count})</small>
            </span>
          ))}
          {stops.length === 0 && (
            <span className="map-legend-empty">No mapped stops for this selection</span>
          )}
        </div>
        {stops.length > 0 && (
          <button
            type="button"
            className="map-fit-btn"
            onClick={fitAllStops}
            title="Fit all visible stops on the map"
          >
            <Icon name="compass" size={14} />
            <span>Fit route</span>
          </button>
        )}
      </div>

      <div className="itinerary-map-viewport">
        <div
          ref={containerRef}
          className="itinerary-map-canvas"
          data-testid="itinerary-leaflet-map"
        />

        {stops.length === 0 && (
          <div className="itinerary-map-empty">
            <Icon name="mapPin" size={24} />
            <p>Map pins will appear here once stops are loaded.</p>
          </div>
        )}

        {activeStop && (
          <div
            className="map-stop-preview"
            role="region"
            aria-label={`Selected stop: ${activeStop.name}`}
          >
            {activeStop.thumbImage && (
              <img
                className="map-stop-preview-thumb"
                src={activeStop.thumbImage}
                alt=""
                loading="lazy"
              />
            )}
            <div className="map-stop-preview-body">
              <div className="map-stop-preview-head">
                <span
                  className="map-stop-preview-badge"
                  style={{ backgroundColor: getDayColor(activeStop.dayNumber) }}
                >
                  Day {activeStop.dayNumber} · #{activeStop.stopIndex}
                </span>
                {activeStop.approximate && (
                  <span className="map-stop-approx">Approx. area</span>
                )}
                {onClearActiveStop && (
                  <button
                    type="button"
                    className="map-stop-preview-close"
                    aria-label="Close stop preview"
                    onClick={onClearActiveStop}
                  >
                    <Icon name="close" size={14} />
                  </button>
                )}
              </div>
              <strong className="map-stop-preview-title">{activeStop.name}</strong>
              <div className="map-stop-preview-meta">
                <span>
                  <Icon name="clock" size={12} />
                  {activeStop.startTime} – {activeStop.endTime}
                </span>
                {activeStop.openingHours && (
                  <span>Open {activeStop.openingHours}</span>
                )}
              </div>
              <div className="map-stop-preview-footer">
                <span className={`map-stop-preview-price cost-status--${activeStop.price.statusKey}`}>
                  {activeStop.price.value}
                  {activeStop.price.unit ? ` ${activeStop.price.unit}` : ''}
                </span>
                <div className="map-stop-preview-actions">
                  {onSelectStop && (
                    <button
                      type="button"
                      className="map-stop-jump-btn"
                      onClick={() => onSelectStop(activeStop.key, activeStop.dayNumber)}
                    >
                      View in schedule
                    </button>
                  )}
                  <a
                    className="map-stop-gmaps-link"
                    href={activeStop.mapsUrl}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    Google Maps ↗
                  </a>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
