import { useCallback, useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  deriveTripTitle,
  getSavedLocalTrips,
  getSelectedPlan,
  hasActiveDraftOrTrip,
  resetCurrentTrip,
  saveCurrentTripSnapshot,
} from '../../services/planSelection.js'
import Icon from './Icon.jsx'
import { useAuth } from '../../auth/AuthContext.jsx'

const NAV_LINKS = [
  { to: '/', label: 'Plan', icon: 'compass', end: true },
  { to: '/results', label: 'Compare', icon: 'route', requires: 'canCompare', hint: 'Enter trip details first' },
  { to: '/selected', label: 'Itinerary', icon: 'mapPin', requires: 'canItinerary', hint: 'Choose a plan first' },
  { to: '/my-trips', label: 'My Trips', icon: 'bookmark', showBadge: true },
]

function readNavUnlocks() {
  try {
    const hasReq = Boolean(
      window.sessionStorage?.getItem('tpva-travel-request') ||
      window.sessionStorage?.getItem('tpva-ai-plan')
    )
    const hasSel = hasReq && Boolean(getSelectedPlan())
    return { canCompare: hasReq, canItinerary: hasSel }
  } catch {
    return { canCompare: false, canItinerary: false }
  }
}

function readActiveTripSummary() {
  try {
    const rawReq = window.sessionStorage?.getItem('tpva-travel-request')
    const request = rawReq ? JSON.parse(rawReq) : null
    const selectedPlan = getSelectedPlan()
    if (request || selectedPlan) {
      return deriveTripTitle(request, selectedPlan?.destination || selectedPlan?.title || '')
    }
    if (window.sessionStorage?.getItem('tpva-wizard-draft')) {
      return 'Unsaved trip draft'
    }
  } catch {
    // Ignore storage read errors
  }
  return 'Current trip draft'
}

export default function Navbar() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [open, setOpen] = useState(false)
  const [confirmNewOpen, setConfirmNewOpen] = useState(false)
  const [activeTripSummary, setActiveTripSummary] = useState('')
  const [hasChosenToSave, setHasChosenToSave] = useState(false)
  const countSavedLocal = () => getSavedLocalTrips().length
  const [localTripCount, setLocalTripCount] = useState(countSavedLocal)
  const [navUnlocks, setNavUnlocks] = useState(readNavUnlocks)
  const headerRef = useRef(null)
  const toggleRef = useRef(null)
  const firstLinkRef = useRef(null)
  const saveModalBtnRef = useRef(null)
  const isWelcome = location.pathname === '/welcome'

  const refreshLocalCount = useCallback(() => {
    setLocalTripCount(countSavedLocal())
    setNavUnlocks(readNavUnlocks())
  }, [])

  useEffect(() => {
    setOpen(false)
    refreshLocalCount()
  }, [location.pathname, location.search, refreshLocalCount])

  useEffect(() => {
    const onTripsChange = () => refreshLocalCount()
    window.addEventListener('tpva-local-trips-changed', onTripsChange)
    window.addEventListener('tpva-trip-saved', onTripsChange)
    window.addEventListener('tpva-plan-selected', onTripsChange)
    window.addEventListener('storage', onTripsChange)
    return () => {
      window.removeEventListener('tpva-local-trips-changed', onTripsChange)
      window.removeEventListener('tpva-trip-saved', onTripsChange)
      window.removeEventListener('tpva-plan-selected', onTripsChange)
      window.removeEventListener('storage', onTripsChange)
    }
  }, [refreshLocalCount])

  useEffect(() => {
    if (!open) return

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpen(false)
        toggleRef.current?.focus()
      }
    }
    const onPointerDown = (event) => {
      if (headerRef.current && !headerRef.current.contains(event.target)) {
        setOpen(false)
      }
    }
    const desktop = window.matchMedia('(min-width: 1041px)')
    const onDesktop = (event) => {
      if (event.matches) setOpen(false)
    }
    const header = headerRef.current
    const onFocusOut = (event) => {
      if (!header?.contains(event.relatedTarget)) setOpen(false)
    }

    document.addEventListener('keydown', onKeyDown)
    document.addEventListener('pointerdown', onPointerDown)
    desktop.addEventListener?.('change', onDesktop)
    header?.addEventListener('focusout', onFocusOut)
    document.body.style.overflow = 'hidden'
    firstLinkRef.current?.focus()

    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('pointerdown', onPointerDown)
      desktop.removeEventListener?.('change', onDesktop)
      header?.removeEventListener('focusout', onFocusOut)
      document.body.style.overflow = ''
    }
  }, [open])

  useEffect(() => {
    if (!confirmNewOpen) return undefined
    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setConfirmNewOpen(false)
      }
    }
    document.addEventListener('keydown', onKeyDown)
    document.body.style.overflow = 'hidden'
    saveModalBtnRef.current?.focus()
    return () => {
      document.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = ''
    }
  }, [confirmNewOpen])

  const completeResetAndNavigate = () => {
    resetCurrentTrip()
    setConfirmNewOpen(false)
    setOpen(false)
    refreshLocalCount()
    navigate('/')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  const handleRequestNewTrip = () => {
    setOpen(false)
    if (hasActiveDraftOrTrip()) {
      setActiveTripSummary(readActiveTripSummary())
      setHasChosenToSave(Boolean(getSelectedPlan()))
      setConfirmNewOpen(true)
      return
    }
    completeResetAndNavigate()
  }

  const handleSaveAndStartNew = () => {
    try {
      if (getSelectedPlan()) {
        saveCurrentTripSnapshot()
      }
    } catch {}
    completeResetAndNavigate()
  }

  const handleDiscardAndStartNew = () => {
    completeResetAndNavigate()
  }

  const navClass = ({ isActive }) => `header-nav-link${isActive ? ' is-active' : ''}`

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className={`site-header no-print${open ? ' is-menu-open' : ''}`} ref={headerRef}>
        <div className={`site-header-inner${isWelcome ? ' is-wide' : ''}`}>
          <NavLink to="/welcome" className="site-brand" aria-label="Travel Assistant home">
            <span className="brand-mark" aria-hidden="true">
              <Icon name="compass" size={20} />
            </span>
            <span className="brand-copy">
              <strong>Travel Assistant</strong>
              <span>Plan, compare, save</span>
            </span>
          </NavLink>

          <nav className="header-nav" aria-label="Primary">
            {NAV_LINKS.map((link) => {
              const disabled = Boolean(link.requires && !navUnlocks[link.requires])
              if (disabled) {
                return (
                  <span
                    key={link.to}
                    className="header-nav-link is-disabled"
                    aria-disabled="true"
                    title={link.hint}
                  >
                    <Icon name={link.icon} size={16} />
                    <span>{link.label}</span>
                  </span>
                )
              }
              return (
                <NavLink key={link.to} to={link.to} end={Boolean(link.end)} className={navClass}>
                  <Icon name={link.icon} size={16} />
                  <span>{link.label}</span>
                  {link.showBadge && localTripCount > 0 && (
                    <span className="nav-trip-count" aria-label={`${localTripCount} saved`}>
                      {localTripCount}
                    </span>
                  )}
                </NavLink>
              )
            })}
          </nav>

          <div className="header-actions">
            {user ? (
              <button type="button" className="header-account-button" onClick={signOut}>
                Sign out
              </button>
            ) : (
              <NavLink
                to="/signin"
                state={location.pathname !== '/signin' ? { from: `${location.pathname}${location.search}` } : location.state}
                className="header-account-button header-account-button--signin"
              >
                Sign in
              </NavLink>
            )}
            <button
              type="button"
              className="header-cta"
              onClick={handleRequestNewTrip}
              title="Start planning a new trip"
            >
              <Icon name="refresh" size={16} />
              New trip
            </button>
            <button
              type="button"
              ref={toggleRef}
              className="menu-toggle"
              aria-expanded={open}
              aria-controls="mobile-menu"
              aria-label={open ? 'Close menu' : 'Open menu'}
              onClick={() => setOpen((value) => !value)}
            >
              <Icon name={open ? 'close' : 'menu'} size={22} />
            </button>
          </div>
        </div>

        {open && (
          <div
            className="mobile-menu-backdrop"
            aria-hidden="true"
            onClick={() => setOpen(false)}
          />
        )}

        <div id="mobile-menu" className={`mobile-menu${open ? ' is-open' : ''}`}>
          <nav className="mobile-nav" aria-label="Mobile">
            {NAV_LINKS.map((link, index) => {
              const disabled = Boolean(link.requires && !navUnlocks[link.requires])
              if (disabled) {
                return (
                  <span
                    key={link.to}
                    className="mobile-nav-link is-disabled"
                    aria-disabled="true"
                    title={link.hint}
                  >
                    <Icon name={link.icon} size={18} />
                    <span className="mobile-nav-copy">
                      <strong>{link.label}</strong>
                    </span>
                  </span>
                )
              }
              return (
                <NavLink
                  key={link.to}
                  to={link.to}
                  end={Boolean(link.end)}
                  ref={index === 0 ? firstLinkRef : undefined}
                  className={({ isActive }) => `mobile-nav-link${isActive ? ' is-active' : ''}`}
                  onClick={() => setOpen(false)}
                >
                  <Icon name={link.icon} size={18} />
                  <span className="mobile-nav-copy">
                    <strong>{link.label}</strong>
                  </span>
                  {link.showBadge && localTripCount > 0 && (
                    <span className="nav-trip-count nav-trip-count--mobile" aria-label={`${localTripCount} saved`}>
                      {localTripCount}
                    </span>
                  )}
                  <Icon name="arrowRight" size={16} />
                </NavLink>
              )
            })}
          </nav>

          <div className="mobile-account">
            {user ? (
              <button
                type="button"
                className="mobile-auth-btn"
                onClick={() => {
                  signOut()
                  setOpen(false)
                }}
              >
                Sign out
              </button>
            ) : (
              <NavLink
                to="/signin"
                state={location.pathname !== '/signin' ? { from: `${location.pathname}${location.search}` } : location.state}
                className="mobile-auth-btn mobile-auth-btn--primary"
                onClick={() => setOpen(false)}
              >
                Sign in
              </NavLink>
            )}
            <button type="button" className="mobile-cta" onClick={handleRequestNewTrip}>
              <Icon name="refresh" size={17} />
              New trip
            </button>
          </div>
        </div>
      </header>

      {confirmNewOpen && (
        <div
          className="new-trip-backdrop no-print"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) setConfirmNewOpen(false)
          }}
        >
          <div
            className="new-trip-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-trip-dialog-title"
            aria-describedby="new-trip-dialog-desc"
          >
            <div className="new-trip-dialog-head">
              <div>
                <p className="new-trip-dialog-eyebrow">Active trip in progress</p>
                <h2 id="new-trip-dialog-title">Start a new trip?</h2>
              </div>
              <button
                type="button"
                className="new-trip-dialog-close"
                aria-label="Cancel"
                onClick={() => setConfirmNewOpen(false)}
              >
                <Icon name="close" size={16} />
              </button>
            </div>

            <p id="new-trip-dialog-desc" className="new-trip-dialog-copy">
              {hasChosenToSave ? (
                <>
                  You currently have <strong>{activeTripSummary}</strong> open. Save it to My Trips in
                  this browser before starting fresh, or discard it.
                </>
              ) : (
                <>
                  You currently have an unsaved draft (<strong>{activeTripSummary}</strong>). Choose an
                  itinerary first if you want to save it to My Trips, or discard this draft to start
                  fresh.
                </>
              )}
            </p>

            <div className="new-trip-dialog-actions">
              {hasChosenToSave && (
                <button
                  ref={saveModalBtnRef}
                  type="button"
                  className="new-trip-btn new-trip-btn--save"
                  onClick={handleSaveAndStartNew}
                >
                  <Icon name="bookmark" size={16} />
                  Save trip to My Trips &amp; start new
                </button>
              )}
              <button
                ref={hasChosenToSave ? undefined : saveModalBtnRef}
                type="button"
                className="new-trip-btn new-trip-btn--discard"
                onClick={handleDiscardAndStartNew}
              >
                <Icon name="trash" size={16} />
                {hasChosenToSave ? 'Discard & start new' : 'Discard draft & start new'}
              </button>
              <button
                type="button"
                className="new-trip-btn new-trip-btn--cancel"
                onClick={() => setConfirmNewOpen(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
