// Remembers who is logged in and shares it with every page (React "context").
import { createContext, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!getToken())

  useEffect(() => {
    if (!getToken()) return
    api('/auth/me')
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false))
  }, [])

  const login = (tokenResponse) => {
    setToken(tokenResponse.access_token)
    setUser(tokenResponse.user)
  }
  const logout = () => {
    setToken(null)
    setUser(null)
  }
  const isHR = user && (user.role === 'hr' || user.role === 'owner')

  return <AuthContext.Provider value={{ user, loading, login, logout, isHR }}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)
