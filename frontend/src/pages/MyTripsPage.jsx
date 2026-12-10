import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.jsx'
import { deleteSavedTrip, fetchMyTrips } from '../services/api.js'
import Icon from '../components/common/Icon.jsx'
import Loading from '../components/common/Loading.jsx'
import ErrorMessage from '../components/common/ErrorMessage.jsx'
import {
  deleteLocalTrip,
  deriveTripTitle,
  getLocalTrips,
  openLocalTrip,
  resetCurrentTrip,
} from '../services/planSelection.js'
import { getDestinationLabel, getDestinationMedia } from '../services/destinationImages.js'

const TRIP_TONES = [
  { accent: '#a45b28', tint: '#f7e9dc' },
  { accent: '#1f5f7a', tint: '#e6f0f5' },
  { accent: '#2f6b4f', tint: '#e7f2ec' },
  { accent: '#8a6418', tint: '#f7efdc' },
]

function withoutDiacritics(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, (letter) => (letter === 'đ' ? 'd' : 'D'))
    .replace(/\s+/g, ' ')
    .trim()
}

function displayName(name) {
  return withoutDiacritics(name) || 'traveler'
}

function formatSavedAt(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}

function formatSavedDate(value) {
  if (!value) return 'No trips yet'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)
}

function formatShortIsoDate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || '').trim())
  if (!match) return ''
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  }).format(date)
}

function formatDatesMeta(request, selectedPlan) {
  const period = request?.travelPeriod
  const start = formatShortIsoDate(period?.startDate)
  const end = formatShortIsoDate(period?.endDate)
  const daysNum =
    Number(request?.durationDays) ||
    (Array.isArray(selectedPlan?.days) && selectedPlan.days.length > 0 ? selectedPlan.days.length : 0)
  const daysText = daysNum > 0 ? `${daysNum} ${daysNum === 1 ? 'day' : 'days'}` : ''

  if (start && end) {
    const range = start === end ? start : `${start} – ${end}`
    return daysText ? `${range} · ${daysText}` : range
  }
  if (start) return daysText ? `${start} · ${daysText}` : start
  if (period?.month) return daysText ? `${period.month} · ${daysText}` : period.month
  return daysText || null
}

function formatTravelersMeta(request, selectedPlan) {
  const count = Number(request?.travelers?.count ?? selectedPlan?.request?.travelers?.count)
  if (!Number.isFinite(count) || count <= 0) return null
  return `${count} ${count === 1 ? 'traveler' : 'travelers'}`
}

function formatBudgetMeta(request, selectedPlan) {
  const budget = request?.budget || selectedPlan?.request?.budget
  const amount = Number(budget?.amount)
  if (!Number.isFinite(amount) || amount <= 0) return null
  const scope = budget?.scope === 'perPerson' ? 'per person' : 'whole group'
  return `${amount.toLocaleString('en-US')} VND · ${scope}`
}

function timestampValue(value) {
  if (!value) return 0
  const parsed = Date.parse(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function tripTone(value) {
  const text = String(value || 'trip')
  let hash = 0
  for (let index = 0; index < text.length; index += 1) {
    hash = (hash * 31 + text.charCodeAt(index)) % 9973
  }
  return TRIP_TONES[hash % TRIP_TONES.length]
}

function tripMark(trip) {
  const source = withoutDiacritics(trip.destination || trip.title || 'Trip')
  const words = source.split(' ').filter(Boolean)
  if (words.length === 0) return 'TR'
  if (words.length === 1) return words[0].slice(0, 2).toUpperCase()
  return `${words[0][0]}${words[1][0]}`.toUpperCase()
}

function destinationLabel(trip) {
  return (
    getDestinationLabel(trip.destinationId, trip.destination, trip.title) ||
    withoutDiacritics(trip.destination) ||
    'Saved trip'
  )
}

function mergeLocalAndCloudTrips(localTrips, cloudTrips) {
  const cloudById = new Map(
    (Array.isArray(cloudTrips) ? cloudTrips : [])
      .filter((trip) => trip && trip.id != null)
      .map((trip) => [String(trip.id), trip])
  )
  const seenCloudIds = new Set()

  const merged = (Array.isArray(localTrips) ? localTrips : []).map((localTrip) => {
    const savedTripId = localTrip.savedTripId != null ? String(localTrip.savedTripId) : null
    const matchedCloud = savedTripId ? cloudById.get(savedTripId) || null : null
    if (savedTripId) seenCloudIds.add(savedTripId)

    const request = localTrip.request || localTrip.selectedPlan?.request || null
    const destination =
      localTrip.selectedPlan?.destination ||
      request?.preferences?.destination ||
      localTrip.destination ||
      matchedCloud?.destination ||
      ''
    const destinationId =
      localTrip.selectedPlan?.destinationId ||
      localTrip.pipeline?.candidates?.[0]?.plan?.destinationId ||
      ''
    const title =
      localTrip.title ||
      deriveTripTitle(request, destination) ||
      matchedCloud?.title ||
      'Saved trip'

    const updatedAt =
      timestampValue(matchedCloud?.updatedAt) > timestampValue(localTrip.updatedAt)
        ? matchedCloud.updatedAt
        : localTrip.updatedAt

    return {
      key: `local:${localTrip.id}`,
      isLocal: true,
      localId: localTrip.id,
      savedTripId,
      isSynced: Boolean(matchedCloud),
      destination,
      destinationId,
      title,
      request,
      pipeline: localTrip.pipeline || null,
      selectedPlan: localTrip.selectedPlan || null,
      hasChosenPlan: Boolean(localTrip.selectedPlan),
      updatedAt,
    }
  })

  for (const cloudTrip of cloudById.values()) {
    const id = String(cloudTrip.id)
    if (seenCloudIds.has(id)) continue
    merged.push({
      key: `cloud:${id}`,
      isLocal: false,
      localId: null,
      savedTripId: id,
      isSynced: true,
      destination: cloudTrip.destination || '',
      destinationId: '',
      title: cloudTrip.title || cloudTrip.destination || 'Saved itinerary',
      request: null,
      pipeline: null,
      selectedPlan: null,
      hasChosenPlan: true,
      updatedAt: cloudTrip.updatedAt,
    })
  }

  return merged.sort((a, b) => timestampValue(b.updatedAt) - timestampValue(a.updatedAt))
}

export default function MyTripsPage() {
  const navigate = useNavigate()
  const { user, requestSignIn } = useAuth()
  const [localTrips, setLocalTrips] = useState(() => getLocalTrips())
  const [cloudTrips, setCloudTrips] = useState([])
  const [loading, setLoading] = useState(Boolean(user))
  const [error, setError] = useState(null)
  const [confirmingId, setConfirmingId] = useState(null)
  const [deletingId, setDeletingId] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

  const refreshLocalTrips = useCallback(() => {
    setLocalTrips(getLocalTrips())
  }, [])

  const loadCloudTrips = useCallback(async () => {
    if (!user) {
      setCloudTrips([])
      setLoading(false)
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const data = await fetchMyTrips()
      setCloudTrips(Array.isArray(data) ? data : [])
    } catch (err) {
      setCloudTrips([])
      setError(err?.message || 'Could not load cloud-synced trips.')
    } finally {
      setLoading(false)
    }
  }, [user])

  useEffect(() => {
    refreshLocalTrips()
    const onTripsChange = () => refreshLocalTrips()
    window.addEventListener('tpva-local-trips-changed', onTripsChange)
    window.addEventListener('tpva-trip-saved', onTripsChange)
    window.addEventListener('storage', onTripsChange)
    return () => {
      window.removeEventListener('tpva-local-trips-changed', onTripsChange)
      window.removeEventListener('tpva-trip-saved', onTripsChange)
      window.removeEventListener('storage', onTripsChange)
    }
  }, [refreshLocalTrips])

  useEffect(() => {
    loadCloudTrips()
  }, [loadCloudTrips])

  const trips = useMemo(
    () => mergeLocalAndCloudTrips(localTrips, cloudTrips),
    [localTrips, cloudTrips]
  )

  // Merged trips have no `id` field: `key` identifies the card, `savedTripId` the cloud copy.
  const removeTrip = async (trip) => {
    const { key, savedTripId } = trip
    setDeletingId(key)
    setDeleteError(null)
    try {
      if (savedTripId && user) {
        try {
          await deleteSavedTrip(savedTripId)
        } catch (err) {
          if (err?.status !== 404) throw err // already gone on the server: carry on
        }
        setCloudTrips((current) => current.filter((item) => String(item.id) !== String(savedTripId)))
      }
      if (trip.isLocal) {
        deleteLocalTrip(trip.localId)
        refreshLocalTrips()
      }
      setConfirmingId(null)
    } catch (err) {
      setDeleteError({ id: key, message: err?.message || 'Could not delete this trip.' })
    } finally {
      setDeletingId(null)
    }
  }

  const startNewTrip = () => {
    resetCurrentTrip()
    navigate('/')
  }

  const handleOpenItinerary = (trip) => {
    if (trip.isLocal) {
      openLocalTrip(trip.localId)
      const planId = trip.selectedPlan?.planId || trip.selectedPlan?.id
      if (planId) {
        navigate(`/selected?id=${encodeURIComponent(planId)}`)
      } else if (trip.savedTripId) {
        navigate(`/selected?trip=${encodeURIComponent(trip.savedTripId)}`)
      } else {
        navigate('/selected')
      }
      return
    }
    if (trip.savedTripId) {
      navigate(`/selected?trip=${encodeURIComponent(trip.savedTripId)}`)
    }
  }

  const handleCompareOptions = (trip) => {
    if (!trip.isLocal) return
    openLocalTrip(trip.localId)
    navigate('/results')
  }

  const handleDeleteLocal = (trip) => {
    if (!trip.isLocal) return
    deleteLocalTrip(trip.localId)
    refreshLocalTrips()
  }

  const destinationCount = new Set(trips.map((trip) => trip.destination).filter(Boolean)).size
  const latestTrip = trips[0]

  return (
    <section className="my-trips-page">
      <header className="my-trips-hero">
        <div className="my-trips-hero-copy">
          <p className="page-eyebrow">My Trips</p>
          <h1>
            {user ? `Welcome back, ${displayName(user.name)}` : 'Your saved trips & drafts'}
          </h1>
          <p className="my-trips-lead">
            Open a chosen itinerary and map, jump back into comparing options, or start a new trip
            whenever plans change.
          </p>
        </div>
        <div className="my-trips-hero-actions">
          <button type="button" className="my-trips-cta" onClick={startNewTrip}>
            <Icon name="sparkle" size={16} />
            Start a new trip
          </button>
        </div>
      </header>

      {!user && (
        <aside className="my-trips-sync-banner" aria-label="Optional cloud sync">
          <div className="my-trips-sync-copy">
            <span className="my-trips-sync-badge">Saved in this browser</span>
            <p>
              <strong>No account required.</strong> Your trips stay saved in this browser. Sign in
              with Google anytime if you want to sync chosen itineraries across devices.
            </p>
          </div>
          <button
            type="button"
            className="btn my-trips-sync-btn"
            onClick={requestSignIn}
          >
            Sign in for cloud sync
            <Icon name="arrowRight" size={15} />
          </button>
        </aside>
      )}

      {trips.length > 0 && (
        <dl className="my-trips-stats">
          <div className="my-trips-stat">
            <dt>Saved trips</dt>
            <dd>{trips.length}</dd>
          </div>
          <div className="my-trips-stat">
            <dt>Destinations</dt>
            <dd>{destinationCount || '—'}</dd>
          </div>
          <div className="my-trips-stat">
            <dt>Last updated</dt>
            <dd className="is-date">{formatSavedDate(latestTrip?.updatedAt)}</dd>
          </div>
        </dl>
      )}

      {loading && <Loading message="Syncing your account trips…" />}
      {!loading && error && (
        <ErrorMessage
          title="Could not sync account trips"
          message={`${error} Browser-saved trips are still shown below.`}
          onRetry={loadCloudTrips}
        />
      )}

      {!loading && trips.length === 0 && (
        <div className="my-trips-empty">
          <span className="my-trips-empty-icon" aria-hidden="true">
            <Icon name="bookmark" size={24} />
          </span>
          <div>
            <h2>No saved trips yet</h2>
            <p>
              Plan a trip, compare generated options, or choose an itinerary — everything saves
              right here in your browser.
            </p>
          </div>
          <Link to="/" className="btn btn-primary">
            Plan a trip
            <Icon name="arrowRight" size={16} />
          </Link>
        </div>
      )}

      {trips.length > 0 && (
        <div className="my-trips-grid" aria-label="Saved trips">
          {trips.map((trip) => {
            const tone = tripTone(trip.destination || trip.title)
            const media = getDestinationMedia(trip.destinationId, trip.destination, trip.title)
            const candidateCount = Array.isArray(trip.pipeline?.candidates)
              ? trip.pipeline.candidates.length
              : 0
            const datesMeta = formatDatesMeta(trip.request, trip.selectedPlan)
            const travelersMeta = formatTravelersMeta(trip.request, trip.selectedPlan)
            const budgetMeta = formatBudgetMeta(trip.request, trip.selectedPlan)
            const chosenTitle = trip.selectedPlan?.title || (!trip.isLocal ? trip.title : '')

            return (
              <article
                className="my-trip-card"
                key={trip.key}
                style={{ '--trip-accent': tone.accent, '--trip-tint': tone.tint }}
              >
                <div className={`my-trip-cover${media?.image ? ' has-photo' : ''}`} aria-hidden="true">
                  {media?.image && (
                    <img className="my-trip-cover-img" src={media.image} alt="" loading="lazy" />
                  )}
                  <span className="my-trip-cover-label">{destinationLabel(trip)}</span>
                  <span className="my-trip-cover-mark" aria-hidden="true">
                    {tripMark(trip)}
                  </span>
                </div>

                <div className="my-trip-body">
                  <h2>{trip.title}</h2>

                  <dl className="my-trip-meta-list" aria-label="Trip details">
                    {datesMeta && (
                      <div className="my-trip-meta-item">
                        <dt>Dates</dt>
                        <dd>
                          <Icon name="calendar" size={13} />
                          <span>{datesMeta}</span>
                        </dd>
                      </div>
                    )}
                    {travelersMeta && (
                      <div className="my-trip-meta-item">
                        <dt>Travelers</dt>
                        <dd>
                          <Icon name="users" size={13} />
                          <span>{travelersMeta}</span>
                        </dd>
                      </div>
                    )}
                    {budgetMeta && (
                      <div className="my-trip-meta-item">
                        <dt>Budget</dt>
                        <dd>
                          <Icon name="wallet" size={13} />
                          <span>{budgetMeta}</span>
                        </dd>
                      </div>
                    )}
                    {candidateCount > 0 && (
                      <div className="my-trip-meta-item">
                        <dt>Options</dt>
                        <dd>
                          <Icon name="route" size={13} />
                          <span>
                            {candidateCount} {candidateCount === 1 ? 'plan' : 'plans'}
                          </span>
                        </dd>
                      </div>
                    )}
                  </dl>

                  <div
                    className={`my-trip-status${trip.hasChosenPlan ? ' is-chosen' : ' is-draft'}`}
                  >
                    <Icon name={trip.hasChosenPlan ? 'check' : 'compass'} size={14} />
                    <span>
                      {trip.hasChosenPlan
                        ? `Chosen itinerary: ${chosenTitle || 'Selected plan'}`
                        : candidateCount > 0
                          ? `Trip draft · ${candidateCount} ${candidateCount === 1 ? 'plan' : 'plans'} to compare`
                          : 'Trip draft · Details saved'}
                    </span>
                  </div>

                  <p className="my-trip-updated">
                    <Icon name="clock" size={14} />
                    <span>Updated {formatSavedAt(trip.updatedAt)}</span>
                    {trip.isSynced && <span className="my-trip-sync-tag">Synced</span>}
                  </p>
                  {confirmingId === trip.key ? (
                    <div className="my-trip-confirm" role="group" aria-label={`Delete ${trip.title}?`}>
                      <p>Delete this trip? This cannot be undone.</p>
                      {deleteError?.id === trip.key && <p className="my-trip-confirm-error" role="alert">{deleteError.message}</p>}
                      <div className="my-trip-confirm-actions">
                        <button
                          type="button"
                          className="my-trip-confirm-cancel"
                          onClick={() => { setConfirmingId(null); setDeleteError(null) }}
                          disabled={deletingId === trip.key}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          className="my-trip-confirm-delete"
                          onClick={() => removeTrip(trip)}
                          disabled={deletingId === trip.key}
                        >
                          <Icon name="trash" size={15} />
                          {deletingId === trip.key ? 'Deleting…' : 'Delete'}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="my-trip-actions">
                      {trip.hasChosenPlan ? (
                        <button
                          type="button"
                          className="my-trip-action-btn my-trip-action-btn--primary"
                          onClick={() => handleOpenItinerary(trip)}
                        >
                          <span>Open itinerary &amp; map</span>
                          <Icon name="arrowRight" size={15} />
                        </button>
                      ) : !trip.isLocal ? (
                        <Link className="my-trip-open" to={`/selected?trip=${encodeURIComponent(trip.savedTripId)}`}>
                          Open trip
                          <Icon name="arrowRight" size={16} />
                        </Link>
                      ) : null}

                      {candidateCount > 0 && trip.isLocal && (
                        <button
                          type="button"
                          className={`my-trip-action-btn${trip.hasChosenPlan ? '' : ' my-trip-action-btn--primary'}`}
                          onClick={() => handleCompareOptions(trip)}
                        >
                          <Icon name="route" size={15} />
                          <span>Compare options</span>
                        </button>
                      )}

                      {trip.isLocal ? (
                        <button
                          type="button"
                          className="my-trip-action-btn my-trip-action-btn--danger"
                          onClick={() => (trip.savedTripId && user ? (setConfirmingId(trip.key), setDeleteError(null)) : handleDeleteLocal(trip))}
                          aria-label={`Delete ${trip.title}`}
                        >
                          <Icon name="trash" size={14} />
                          <span>Delete</span>
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="my-trip-delete"
                          onClick={() => { setConfirmingId(trip.key); setDeleteError(null) }}
                          aria-label={`Delete ${trip.title}`}
                          title="Delete trip"
                        >
                          <Icon name="trash" size={16} />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
