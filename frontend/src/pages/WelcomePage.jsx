import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Icon from '../components/common/Icon.jsx'
import {
  INTRO_AIRPLANE,
  INTRO_CLOUD,
  INTRO_STORAGE_KEY,
} from '../components/intro/introAssets.js'
import { getDestinationImage } from '../services/destinationImages.js'
import { getLocalTrips, hasActiveDraftOrTrip } from '../services/planSelection.js'
import { openSampleWelcomeItinerary } from '../data/sampleWelcomePlan.js'

const previewImage = getDestinationImage('H')

function readWelcomeCtaState() {
  const hasActive = hasActiveDraftOrTrip()
  let hasAiPlan = false
  try {
    hasAiPlan = Boolean(window.sessionStorage?.getItem('tpva-ai-plan'))
  } catch {
    hasAiPlan = false
  }
  const localTripsCount = getLocalTrips().filter((trip) =>
    Boolean(trip.selectedPlan || trip.savedTripId)
  ).length
  return { hasActive, hasAiPlan, localTripsCount }
}

export default function WelcomePage() {
  const [ctaState, setCtaState] = useState(readWelcomeCtaState)

  useEffect(() => {
    try {
      localStorage.setItem('tpva-welcome-seen', '1')
    } catch {}
  }, [])

  useEffect(() => {
    const syncCta = () => setCtaState(readWelcomeCtaState())
    window.addEventListener('tpva-local-trips-changed', syncCta)
    window.addEventListener('tpva-trip-saved', syncCta)
    window.addEventListener('tpva-plan-selected', syncCta)
    window.addEventListener('storage', syncCta)
    return () => {
      window.removeEventListener('tpva-local-trips-changed', syncCta)
      window.removeEventListener('tpva-trip-saved', syncCta)
      window.removeEventListener('tpva-plan-selected', syncCta)
      window.removeEventListener('storage', syncCta)
    }
  }, [])

  useEffect(() => {
    ;[INTRO_AIRPLANE, INTRO_CLOUD].forEach((src) => {
      const img = new Image()
      img.src = src
    })
  }, [])

  const handleStartPlanning = () => {
    try {
      sessionStorage.setItem(INTRO_STORAGE_KEY, '1')
    } catch {}
  }

  const handleReviewSampleItinerary = () => {
    handleStartPlanning()
    openSampleWelcomeItinerary()
  }

  return (
    <div className="welcome-page">
      <section className="welcome-hero" data-enter>
        <div className="welcome-copy">
          <p className="welcome-eyebrow">
            <span className="welcome-eyebrow-dot" aria-hidden="true" />
            Travel planning assistant
          </p>
          <h1 className="welcome-title">
            A trip that fits your{' '}
            <span className="welcome-highlight">dates, budget, and pace.</span>
          </h1>
          <p className="welcome-lead">
            Tell us the rough shape of your trip. We turn it into a day-by-day plan with known
            costs, travel times, and the trade-offs written down — so you can compare and keep the
            one that works.
          </p>
          <div className="welcome-actions">
            <Link to="/" className="btn btn-primary" onClick={handleStartPlanning}>
              Start planning
              <Icon name="arrowRight" size={17} />
            </Link>
            {ctaState.hasActive ? (
              <Link to={ctaState.hasAiPlan ? '/results' : '/'} className="welcome-link">
                Continue current trip
                <Icon name="arrowRight" size={15} />
              </Link>
            ) : ctaState.localTripsCount > 0 ? (
              <Link to="/my-trips" className="welcome-link">
                Open My Trips ({ctaState.localTripsCount})
                <Icon name="arrowRight" size={15} />
              </Link>
            ) : null}
          </div>
          <ul className="welcome-facts">
            <li>
              <Icon name="check" size={14} />
              Interactive route map
            </li>
            <li>
              <Icon name="check" size={14} />
              Verified cost checks
            </li>
            <li>
              <Icon name="check" size={14} />
              Optional Google sync
            </li>
          </ul>
          <div className="welcome-steps">
            <p className="welcome-steps-label">How it works</p>
            <ol className="welcome-flow" aria-label="How it works">
              <li>
                <span className="welcome-flow-index">01</span>
                <strong>Tell us the trip</strong>
                <small>Dates, budget, pace</small>
              </li>
              <li>
                <span className="welcome-flow-index">02</span>
                <strong>Compare plans</strong>
                <small>Costs and trade-offs</small>
              </li>
              <li>
                <span className="welcome-flow-index">03</span>
                <strong>Keep your trip</strong>
                <small>Revise, print, or copy</small>
              </li>
            </ol>
          </div>
        </div>

        <div className="welcome-stage">
          <Link to="/selected" className="welcome-plan-card" onClick={handleReviewSampleItinerary}>
            <div className="welcome-plan-media">
              <img src={previewImage} alt="Huế landscape" decoding="async" />
              <span className="welcome-plan-badge">
                <Icon name="check" size={13} />
                Backend checked
              </span>
              <span className="welcome-plan-location">
                <span>Sample itinerary</span>
                <strong>Huế · 2 days</strong>
              </span>
            </div>
            <div className="welcome-plan-body">
              <div className="welcome-plan-head">
                <p className="welcome-plan-kicker">Pre-generated itinerary</p>
                <h2>Hue Imperial Culture &amp; Riverfront</h2>
              </div>
              <dl className="welcome-plan-stats">
                <div>
                  <dt>Estimated total</dt>
                  <dd>3,200,000 VND</dd>
                </div>
                <div>
                  <dt>Trip size</dt>
                  <dd>2 days · 2 travelers</dd>
                </div>
                <div>
                  <dt>Status</dt>
                  <dd className="is-good">Feasible</dd>
                </div>
              </dl>
              <ol className="welcome-plan-days">
                <li>
                  <span className="welcome-plan-day">Day 1</span>
                  <span className="welcome-plan-activity">Tomb of Khai Dinh · O Le Hue Rice Cakes</span>
                  <span className="welcome-plan-time">08:30–17:00</span>
                </li>
                <li>
                  <span className="welcome-plan-day">Day 2</span>
                  <span className="welcome-plan-activity">An Dinh Palace · Ben Xua Vy Da</span>
                  <span className="welcome-plan-time">08:30–16:00</span>
                </li>
              </ol>
              <p className="welcome-plan-more">Click to review the full day-by-day itinerary and route map.</p>
            </div>
          </Link>

          <div className="welcome-note">
            <span className="welcome-note-icon">
              <Icon name="sparkle" size={14} />
            </span>
            <p>
              <strong>Plans stay editable.</strong> Change the dates or budget and the itinerary
              updates with you.
            </p>
          </div>
        </div>
      </section>
    </div>
  )
}
