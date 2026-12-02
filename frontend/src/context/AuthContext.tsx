import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { api, clearSession, getToken, setSession } from '../lib/api'
import { cachedUser } from '../lib/api'
import type { AuthResponse, User } from '../lib/types'

interface AuthContextValue {
  user: User | null
  token: string | null
  loading: boolean
  error: string | null
  login: (email: string, password: string) => Promise<void>
  demo: () => Promise<void>
  logout: () => void
  canWrite: boolean
  isAdmin: boolean
  refresh: () => Promise<void>
  clearError: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => {
    const cached = cachedUser()
    return cached ? (cached as User) : null
  })
  const [token, setToken] = useState<string | null>(() => getToken())
  // Start in the loading state: identity is resolved from /auth/me, which
  // works without a token while authentication is bypassed.
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)

  const applySession = useCallback((response: AuthResponse) => {
    setSession(response.access_token, response.user)
    setToken(response.access_token)
    setUser(response.user)
    setError(null)
  }, [])

  const login = useCallback(
    async (email: string, password: string) => {
      setError(null)
      try {
        const response = await api.post<AuthResponse>('/auth/login', { email, password })
        applySession(response)
      } catch (cause) {
        const message = cause instanceof Error ? cause.message : 'Login failed'
        setError(message)
        throw cause
      }
    },
    [applySession],
  )

  const demo = useCallback(async () => {
    setError(null)
    try {
      const response = await api.post<AuthResponse>('/auth/demo')
      applySession(response)
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Demo login failed'
      setError(message)
      throw cause
    }
  }, [applySession])

  const logout = useCallback(() => {
    clearSession()
    setToken(null)
    setUser(null)
    setError(null)
  }, [])

  const refresh = useCallback(async () => {
    try {
      const response = await api.get<{ user: User; auth_required?: boolean }>('/auth/me')
      if (response.auth_required === false) {
        // Authentication bypass is active on the backend. Discard any stored
        // token (for example a leftover read-only demo token) so the session
        // is the implicit local administrator with full write access.
        clearSession()
        setToken(null)
        setUser(response.user)
      } else {
        setUser(response.user)
        if (getToken()) setSession(getToken() ?? '', response.user)
      }
    } catch {
      if (getToken()) {
        logout()
      } else {
        setUser(null)
      }
    } finally {
      setLoading(false)
    }
  }, [logout])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    const onUnauthorized = () => {
      setUser(null)
      setToken(null)
      setError('Your session expired. Sign in again to continue.')
    }
    window.addEventListener('skyquake:unauthorized', onUnauthorized)
    return () => window.removeEventListener('skyquake:unauthorized', onUnauthorized)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      error,
      login,
      demo,
      logout,
      canWrite: Boolean(user && ['administrator', 'researcher', 'analyst'].includes(user.role)),
      isAdmin: user?.role === 'administrator',
      refresh,
      clearError: () => setError(null),
    }),
    [user, token, loading, error, login, demo, logout, refresh],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
