import { resetPipelineSession } from '../services/pipelineSession.js'
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { clearSelectedPlan } from '../services/planSelection.js'
import {
  clearAuthToken,
  getTokenUser,
  setAuthToken,
} from '../services/authSession.js'

const anonymousAuth = {
  user: null,
  isGoogleConfigured: false,
  requestSignIn: () => window.dispatchEvent(new window.CustomEvent('tpva-auth-required')),
  signOut: () => {},
  authError: null,
  clearAuthError: () => {},
  renderGoogleButton: () => {},
}
const AuthContext = createContext(anonymousAuth)
const GOOGLE_SCRIPT_ID = 'google-identity-services'

let googleIdentityLoad = null

function loadGoogleIdentity() {
  if (window.google?.accounts?.id) return Promise.resolve()
  if (googleIdentityLoad) return googleIdentityLoad

  googleIdentityLoad = new Promise((resolve, reject) => {
    // A script left behind by a failed/partial load must not trap a new
    // render waiting for a "load" event that has already fired.
    document.getElementById(GOOGLE_SCRIPT_ID)?.remove()
    const script = document.createElement('script')
    script.id = GOOGLE_SCRIPT_ID
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    script.defer = true
    script.onload = () => {
      if (window.google?.accounts?.id) resolve()
      else {
        script.remove()
        reject(new Error('Google Identity Services API is unavailable'))
      }
    }
    script.onerror = () => {
      script.remove()
      reject(new Error('Could not load Google Identity Services'))
    }
    document.head.appendChild(script)
  }).catch((error) => {
    googleIdentityLoad = null // Permit retry without refreshing the whole page.
    throw error
  })
  return googleIdentityLoad
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getTokenUser())
  const [authError, setAuthError] = useState(null)
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID
  const googleReadyRef = useRef(false)

  const requestSignIn = useCallback(() => {
    setAuthError(null)
    window.dispatchEvent(new CustomEvent('tpva-auth-required'))
  }, [])

  const clearAuthError = useCallback(() => setAuthError(null), [])

  const signOut = useCallback(() => {
    const current = getTokenUser()
    if (current?.email) window.google?.accounts?.id?.disableAutoSelect?.()
    clearAuthToken()
    resetPipelineSession()
    sessionStorage.removeItem('tpva-ai-plan')
    sessionStorage.removeItem('tpva-generation-id')
    clearSelectedPlan()
    setUser(null)
    window.dispatchEvent(new CustomEvent('tpva-auth-changed'))
  }, [])

  const renderGoogleButton = useCallback((container, options = {}) => {
    if (!container) return () => {}
    if (!clientId) {
      if (import.meta.env.DEV) {
        console.warn('Google Sign-In is disabled: VITE_GOOGLE_CLIENT_ID is not set.')
      }
      return () => {}
    }
    let cancelled = false
    loadGoogleIdentity().then(() => {
      if (cancelled || !container) return
      if (!googleReadyRef.current) {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: ({ credential }) => {
            if (!credential) {
              setAuthError('Google did not return a sign-in credential.')
              return
            }
            setAuthToken(credential)
    resetPipelineSession()
    sessionStorage.removeItem('tpva-ai-plan')
    sessionStorage.removeItem('tpva-generation-id')
    clearSelectedPlan()
            setUser(getTokenUser(credential))
            setAuthError(null)
            window.dispatchEvent(new CustomEvent('tpva-auth-changed'))
          },
        })
        googleReadyRef.current = true
      }
      container.replaceChildren()
      window.google.accounts.id.renderButton(container, {
        theme: options.theme || 'outline',
        size: options.size || 'large',
        width: options.width || 320,
        shape: options.shape || 'pill',
        text: options.text || 'continue_with',
        logo_alignment: options.logo_alignment || 'left',
      })
    }).catch(() => {
      if (!cancelled) setAuthError('Could not load Google Sign-In. Check your connection.')
    })
    return () => { cancelled = true }
  }, [clientId])

  return (
    <AuthContext.Provider
      value={{
        user,
        isGoogleConfigured: Boolean(clientId),
        requestSignIn,
        signOut,
        authError,
        clearAuthError,
        renderGoogleButton,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
