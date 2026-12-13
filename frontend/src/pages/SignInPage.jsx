import { useEffect, useRef } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.jsx'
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
  const navigate = useNavigate()
  const location = useLocation()
  const redirectTo = location.state?.from || '/my-trips'
  const guestReturnTo = resolveGuestReturnPath(location.state?.from)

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

          {!isGoogleConfigured && (
            <p className="signin-info-note" role="status">
              Google Sign-In is unavailable in this preview. Saving trips, comparing options, and
              viewing your itinerary in this browser still work without signing in.
            </p>
          )}

          <div className="signin-action">
            <div className="signin-google-frame">
              <div className={`signin-google-btn${isGoogleConfigured ? '' : ' signin-google-btn--disabled'}`}>
                <span className="signin-google-pill" aria-hidden="true">
                  <span className="signin-google-chip">
                    <img src="/assets/google-icon.svg" alt="" width="18" height="18" />
                  </span>
                  <span>Continue with Google</span>
                </span>
                {isGoogleConfigured ? (
                  <div ref={googleBtnRef} className="signin-google-hitbox" aria-label="Continue with Google" />
                ) : (
                  <button type="button" className="signin-google-hitbox" disabled aria-label="Continue with Google (Unavailable)" />
                )}
              </div>
            </div>
            <p className="signin-note">
              {isGoogleConfigured
                ? 'Optional cross-device sync via Google. We never see your password.'
                : 'Cross-device sync requires Google Sign-In when enabled; browser saving still works.'}
            </p>
          </div>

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
            By continuing, you agree to the project&apos;s terms and privacy notice.
          </p>
        </div>
      </div>
    </section>
  )
}
