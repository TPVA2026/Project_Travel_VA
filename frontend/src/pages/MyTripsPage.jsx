import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.jsx'
import { deleteSavedTrip, fetchMyTrips } from '../services/api.js'
import Icon from '../components/common/Icon.jsx'
import Loading from '../components/common/Loading.jsx'
import ErrorMessage from '../components/common/ErrorMessage.jsx'
import { resetCurrentTrip } from '../services/planSelection.js'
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
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

function formatSavedDate(value) {
  if (!value) return 'No trips yet'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value))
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
  return getDestinationLabel(trip.destination, trip.title) || withoutDiacritics(trip.destination) || 'Saved itinerary'
}

export default function MyTripsPage() {
  const navigate = useNavigate()
  const { user, requestSignIn } = useAuth()
  const [trips, setTrips] = useState([])
  const [loading, setLoading] = useState(Boolean(user))
  const [error, setError] = useState(null)
  const [confirmingId, setConfirmingId] = useState(null)
  const [deletingId, setDeletingId] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

  const loadTrips = useCallback(async () => {
    if (!user) {
      setTrips([])
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      setTrips(await fetchMyTrips())
    } catch (err) {
      setTrips([])
      setError(err?.message || 'Could not load your saved trips.')
    } finally {
      setLoading(false)
    }
  }, [user])

  useEffect(() => { loadTrips() }, [loadTrips])

  const removeTrip = async (tripId) => {
    setDeletingId(tripId)
    setDeleteError(null)
    try {
      await deleteSavedTrip(tripId)
      setTrips((current) => current.filter((trip) => trip.id !== tripId))
      setConfirmingId(null)
    } catch (err) {
      if (err?.status === 404) {
        setTrips((current) => current.filter((trip) => trip.id !== tripId))
        setConfirmingId(null)
      } else {
        setDeleteError({ id: tripId, message: err?.message || 'Could not delete this trip.' })
      }
    } finally {
      setDeletingId(null)
    }
  }

  const startNewTrip = () => {
    resetCurrentTrip()
    navigate('/')
  }

  if (!user) {
    return (
      <section className="my-trips-page">
        <div className="my-trips-guest">
          <div className="my-trips-guest-copy">
            <p className="page-eyebrow">My Trips</p>
            <h1>Your saved itineraries, in one place.</h1>
            <p className="my-trips-lead">
              Sign in once and keep every itinerary you choose, ready to reopen whenever plans change.
            </p>
            <ul className="my-trips-perks">
              <li><Icon name="check" size={17} /> Reopen a chosen plan without generating it again.</li>
              <li><Icon name="check" size={17} /> Keep your trips together across browser sessions.</li>
              <li><Icon name="check" size={17} /> Start fresh whenever a new idea comes up.</li>
            </ul>
            <button type="button" className="btn btn-primary my-trips-cta my-trips-cta--ink" onClick={requestSignIn}>
              Sign in with Google
              <Icon name="arrowRight" size={17} />
            </button>
          </div>
          <div className="my-trips-guest-art" aria-hidden="true">
            <span className="my-trips-paper my-trips-paper--back" />
            <span className="my-trips-paper my-trips-paper--mid" />
            <span className="my-trips-paper my-trips-paper--front">
              <span className="my-trips-paper-eyebrow">SAVED ITINERARY</span>
              <span className="my-trips-paper-title">Hue, slowly</span>
              <span className="my-trips-paper-line" />
              <span className="my-trips-paper-line is-short" />
              <span className="my-trips-paper-line" />
            </span>
          </div>
        </div>
      </section>
    )
  }

  const destinationCount = new Set(trips.map((trip) => trip.destination).filter(Boolean)).size
  const latestTrip = trips[0]

  return (
    <section className="my-trips-page">
      <header className="my-trips-hero">
        <div className="my-trips-hero-copy">
          <p className="page-eyebrow">My Trips</p>
          <h1>Welcome back, {displayName(user.name)}</h1>
          <p className="my-trips-lead">
            Open a saved itinerary without generating it again, or start a new plan when the next trip calls.
          </p>
        </div>
        <div className="my-trips-hero-actions">
          <button type="button" className="my-trips-cta" onClick={startNewTrip}>
            <Icon name="sparkle" size={16} />
            Start a new trip
          </button>
        </div>
      </header>

      {trips.length > 0 && !loading && !error && (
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

      {loading && <Loading message="Loading your saved trips…" />}
      {!loading && error && <ErrorMessage title="Could not load My Trips" message={error} onRetry={loadTrips} />}

      {!loading && !error && trips.length === 0 && (
        <div className="my-trips-empty">
          <span className="my-trips-empty-icon" aria-hidden="true"><Icon name="bookmark" size={24} /></span>
          <div>
            <h2>No saved trips yet</h2>
            <p>Plan a trip, choose an itinerary, then save it here.</p>
          </div>
        </div>
      )}

      {!loading && !error && trips.length > 0 && (
        <div className="my-trips-grid" aria-label="Saved trips">
          {trips.map((trip) => {
            const tone = tripTone(trip.destination || trip.title)
            const media = getDestinationMedia(trip.destination, trip.title)
            return (
              <article
                className="my-trip-card"
                key={trip.id}
                style={{ '--trip-accent': tone.accent, '--trip-tint': tone.tint }}
              >
                <div className={`my-trip-cover${media?.image ? ' has-photo' : ''}`} aria-hidden="true">
                  {media?.image && (
                    <img className="my-trip-cover-img" src={media.image} alt="" loading="lazy" />
                  )}
                  <span className="my-trip-cover-label">{destinationLabel(trip)}</span>
                  <span className="my-trip-cover-mark" aria-hidden="true">{tripMark(trip)}</span>
                </div>
                <div className="my-trip-body">
                  <h2>{trip.title}</h2>
                  <p className="my-trip-updated">
                    <Icon name="clock" size={14} />
                    Updated {formatSavedAt(trip.updatedAt)}
                  </p>
                  {confirmingId === trip.id ? (
                    <div className="my-trip-confirm" role="group" aria-label={`Delete ${trip.title}?`}>
                      <p>Delete this trip? This cannot be undone.</p>
                      {deleteError?.id === trip.id && <p className="my-trip-confirm-error" role="alert">{deleteError.message}</p>}
                      <div className="my-trip-confirm-actions">
                        <button
                          type="button"
                          className="my-trip-confirm-cancel"
                          onClick={() => { setConfirmingId(null); setDeleteError(null) }}
                          disabled={deletingId === trip.id}
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          className="my-trip-confirm-delete"
                          onClick={() => removeTrip(trip.id)}
                          disabled={deletingId === trip.id}
                        >
                          <Icon name="trash" size={15} />
                          {deletingId === trip.id ? 'Deleting…' : 'Delete'}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="my-trip-actions">
                      <Link className="my-trip-open" to={`/selected?trip=${encodeURIComponent(trip.id)}`}>
                        Open trip
                        <Icon name="arrowRight" size={16} />
                      </Link>
                      <button
                        type="button"
                        className="my-trip-delete"
                        onClick={() => { setConfirmingId(trip.id); setDeleteError(null) }}
                        aria-label={`Delete ${trip.title}`}
                        title="Delete trip"
                      >
                        <Icon name="trash" size={16} />
                      </button>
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
