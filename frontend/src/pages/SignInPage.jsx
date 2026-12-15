import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.jsx'
import { getLocalTrips, getSavedLocalTrips } from '../services/planSelection.js'
import Icon from '../components/common/Icon.jsx'
import busImage from './images/image 6.png'

const TRIP_EXAMPLES = [
  {
    title: 'Huế heritage & food',
    meta: '2 days · 10 activities',
    chip: 'Ready',
    chipClass: 'ready',
    color: '#b5562a',
  },
  {
    title: 'Đà Nẵng & Hội An',
    meta: '4 days · 18 activities',
    chip: 'Planning',
    chipClass: 'planning',
    color: '#d98a4f',
  },
  {
    title: 'Sapa in autumn',
    meta: '3 days · 12 activities',
    chip: 'Planning',
    chipClass: 'planning',
    color: '#3b6a8f',
  },
]

function resolveGuestReturnPath(fromState) {
  if (
    typeof fromState === 'string' &&
    fromState.startsWith('/') &&
    !fromState.startsWith('/signin')
  ) {
    return fromState
  }
  try {
    if (window.sessionStorage?.getItem('tpva-ai-plan')) return '/results'
  } catch {
    // Ignore storage errors and fall back to planner home.
  }
  return '/'
}

export default function SignInPage() {
  const { user, isGoogleConfigured, authError, clearAuthError, renderGoogleButton } = useAuth()
  const googleBtnRef = useRef(null)
  const fileInputRef = useRef(null)
  const [backupStatus, setBackupStatus] = useState(null)
  const [legalModal, setLegalModal] = useState(null)
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = location.state?.from || '/my-trips'
  const guestReturnTo = resolveGuestReturnPath(location.state?.from)

  useEffect(() => {
    if (!legalModal) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setLegalModal(null)
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [legalModal])

  const handleExportBackup = () => {
    const saved = getSavedLocalTrips()
    if (!saved.length) {
      setBackupStatus({ kind: 'info', text: 'No saved trips in this browser to export yet.' })
      return
    }
    const payload = JSON.stringify(
      { exportedAt: new Date().toISOString(), app: 'Travel Planning Assistant', trips: saved },
      null,
      2
    )
    const blob = new Blob([payload], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'travel-assistant-trips-backup.json'
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    setBackupStatus({
      kind: 'success',
      text: `Exported ${saved.length} saved ${saved.length === 1 ? 'trip' : 'trips'} to JSON.`,
    })
  }

  const handleImportBackup = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    let parsed
    try {
      parsed = JSON.parse(await file.text())
    } catch {
      setBackupStatus({
        kind: 'error',
        text: 'Could not read that file. Choose a JSON backup exported from Travel Assistant.',
      })
      return
    }
    const incoming = Array.isArray(parsed) ? parsed : parsed?.trips
    if (!Array.isArray(incoming)) {
      setBackupStatus({ kind: 'error', text: 'Invalid backup format. Expected a list of saved trips.' })
      return
    }
    const valid = incoming.filter((item) => {
      if (!item || typeof item !== 'object' || Array.isArray(item)) return false
      const validId =
        (typeof item.id === 'string' && item.id.trim() !== '') ||
        (typeof item.id === 'number' && Number.isFinite(item.id))
      if (!validId) return false
      if (item.selectedPlan !== undefined && item.selectedPlan !== null) {
        if (
          typeof item.selectedPlan !== 'object' ||
          Array.isArray(item.selectedPlan) ||
          !Array.isArray(item.selectedPlan.days)
        ) {
          return false
        }
      }
      const hasValidSavedTripId =
        (typeof item.savedTripId === 'string' && item.savedTripId.trim() !== '') ||
        (typeof item.savedTripId === 'number' && Number.isFinite(item.savedTripId))
      const hasValidDestination = typeof item.destination === 'string' && item.destination.trim() !== ''
      return Boolean(
        (item.selectedPlan && Array.isArray(item.selectedPlan.days)) ||
          hasValidSavedTripId ||
          hasValidDestination
      )
    })
    if (!valid.length) {
      setBackupStatus({ kind: 'error', text: 'No valid saved trips found in that backup file.' })
      return
    }
    try {
      const existing = getLocalTrips()
      const merged = new Map(existing.map((trip) => [String(trip.id), trip]))
      for (const item of valid) {
        merged.set(String(item.id), item)
      }
      window.localStorage.setItem('tpva_local_trips', JSON.stringify([...merged.values()]))
      window.dispatchEvent(new Event('tpva-local-trips-changed'))
      setBackupStatus({
        kind: 'success',
        text: `Imported ${valid.length} ${valid.length === 1 ? 'trip' : 'trips'} into My Trips.`,
      })
    } catch {
      setBackupStatus({
        kind: 'error',
        text: 'Could not save imported trips to browser storage (storage may be full).',
      })
    }
  }

  useEffect(() => {
    if (user) navigate(redirectTo, { replace: true })
  }, [user, navigate, redirectTo])

  useEffect(() => {
    clearAuthError()
    if (!isGoogleConfigured) return undefined
    const frameWidth = googleBtnRef.current?.parentElement?.clientWidth || 360
    const buttonWidth = Math.max(280, Math.min(400, frameWidth))
    const cleanup = renderGoogleButton(googleBtnRef.current, {
      width: buttonWidth,
      size: 'large',
      theme: 'outline',
      shape: 'pill',
      text: 'continue_with',
    })
    return cleanup
  }, [clearAuthError, isGoogleConfigured, renderGoogleButton])

  return (
    <section className="signin-page" aria-labelledby="signin-title">
      <div className="signin-card">
        <aside className="signin-brand" aria-label="About optional cloud sync">
          <p className="signin-eyebrow">Optional cloud sync</p>
          <h2>Sync your saved trips across devices.</h2>
          <p className="signin-lede">
            Saving trips in this browser already works without signing in. Connect Google only if
            you want cross-device backup for your chosen itineraries.
          </p>

          <section className="signin-trips" aria-label="Example of saved trips">
            <div className="signin-trips-head">
              <span>My Trips</span>
              <span className="signin-synced"><i aria-hidden="true" />Synced</span>
            </div>
            <ul>
              {TRIP_EXAMPLES.map((trip) => (
                <li className="signin-trip" key={trip.title}>
                  <span className="signin-thumb" style={{ background: trip.color }} aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0Z" />
                      <circle cx="12" cy="10" r="3" />
                    </svg>
                  </span>
                  <span className="signin-trip-text">
                    <span className="signin-trip-title">{trip.title}</span>
                    <span className="signin-trip-meta">{trip.meta}</span>
                  </span>
                  <span className={`signin-chip ${trip.chipClass}`}>{trip.chip}</span>
                </li>
              ))}
            </ul>
            <hr />
            <p className="signin-trips-foot">Optional backup for your phone, tablet, or laptop.</p>
          </section>

          <img className="signin-brand-visual" src={busImage} alt="" width="260" height="139" loading="lazy" />
        </aside>

        <div className="signin-form" aria-label="Sign in form">
          <div>
            <p className="signin-eyebrow signin-eyebrow-form">Optional account</p>
            <h1 id="signin-title">Sign in</h1>
            <p className="signin-sub">
              Google Sign-In is optional for cross-device sync — saving trips in this browser works
              without signing in.
            </p>
          </div>

          {authError && (
            <p className="signin-error" role="alert">{authError}</p>
          )}

          {isGoogleConfigured ? (
            <div className="signin-action">
              <div className="signin-google-frame">
                <div className="signin-google-btn">
                  <span className="signin-google-pill" aria-hidden="true">
                    <span className="signin-google-chip">
                      <img src="/assets/google-icon.svg" alt="" width="18" height="18" />
                    </span>
                    <span>Continue with Google</span>
                  </span>
                  <div ref={googleBtnRef} className="signin-google-hitbox" aria-label="Continue with Google" />
                </div>
              </div>
              <p className="signin-note">
                Optional cross-device sync via Google. We never see your password.
              </p>
            </div>
          ) : (
            <div className="signin-backup-card">
              <div className="signin-backup-copy">
                <h2>Browser backup &amp; transfer</h2>
                <p>
                  Google Sign-In is not enabled in this preview. Your chosen itineraries already save
                  in this browser — export or import a JSON file anytime to move trips between devices.
                </p>
              </div>
              <div className="signin-backup-actions">
                <button type="button" className="btn btn-primary signin-backup-btn" onClick={handleExportBackup}>
                  <Icon name="copy" size={16} />
                  Export backup (.json)
                </button>
                <button
                  type="button"
                  className="btn btn-outline signin-backup-btn"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <Icon name="refresh" size={16} />
                  Import backup (.json)
                </button>
              </div>
            </div>
          )}

          {isGoogleConfigured && (
            <div className="signin-backup-inline">
              <button type="button" className="btn btn-outline btn-sm" onClick={handleExportBackup}>
                Export JSON backup
              </button>
              <button type="button" className="btn btn-outline btn-sm" onClick={() => fileInputRef.current?.click()}>
                Import JSON backup
              </button>
            </div>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept="application/json,.json"
            hidden
            style={{ display: 'none' }}
            aria-label="Import saved trips JSON backup"
            onChange={handleImportBackup}
          />

          {backupStatus && (
            <p className={`signin-backup-status is-${backupStatus.kind}`} role="status">
              {backupStatus.text}
            </p>
          )}

          <div className="signin-divider" role="separator"><span>or</span></div>

          <div className="signin-action">
            <Link to={guestReturnTo} className="signin-guest-btn">
              {guestReturnTo.startsWith('/my-trips')
                ? '← Back to My Trips'
                : guestReturnTo.startsWith('/welcome')
                  ? '← Back to overview'
                  : '← Back to your trip'}
            </Link>
            <p className="signin-note">
              Your drafts, comparisons, and chosen itineraries stay saved in this browser without an
              account.
            </p>
          </div>

          <p className="signin-legal">
            By continuing, you agree to the project&apos;s{' '}
            <button type="button" className="signin-legal-btn" onClick={() => setLegalModal('terms')}>
              terms
            </button>{' '}
            and{' '}
            <button type="button" className="signin-legal-btn" onClick={() => setLegalModal('privacy')}>
              privacy notice
            </button>
            .
          </p>
        </div>
      </div>

      {legalModal && (
        <div
          className="new-trip-backdrop no-print"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) setLegalModal(null)
          }}
        >
          <div
            className="new-trip-dialog signin-legal-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="signin-legal-modal-title"
          >
            <p className="new-trip-dialog-eyebrow">Project policy</p>
            <h2 id="signin-legal-modal-title">
              {legalModal === 'terms' ? 'Terms of Use' : 'Privacy Notice'}
            </h2>
            {legalModal === 'terms' ? (
              <p className="new-trip-dialog-copy">
                Travel Planning Assistant generates sample travel itineraries and reference cost
                estimates for planning and coursework demonstration. Always confirm room rates,
                transport fares, and opening hours directly with providers before booking.
              </p>
            ) : (
              <p className="new-trip-dialog-copy">
                Without signing in, your drafts and saved itineraries stay strictly inside your
                current browser&apos;s storage. If you choose optional Google Sign-In when configured,
                only your basic profile identifier and saved trip JSON are synced for backup.
              </p>
            )}
            <div className="new-trip-dialog-actions">
              <button
                type="button"
                className="new-trip-btn new-trip-btn--save"
                onClick={() => setLegalModal(null)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
