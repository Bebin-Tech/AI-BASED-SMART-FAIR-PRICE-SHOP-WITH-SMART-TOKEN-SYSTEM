import { createContext, useContext, useEffect, useState } from 'react'
import { authenticate, endSession, refreshSession, statusOf } from '../services/auth'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: 'checking', session: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let mounted = true
    refreshSession().then(
      session => { if (mounted) setState({ status: 'ready', session }) },
      () => { if (mounted) setState({ status: 'error', session: null }) },
    )
    return () => { mounted = false }
  }, [attempt])

  const signIn = async (method, details) => {
    const session = await authenticate(method, details)
    setState({ status: 'ready', session })
  }

  const authorized = async action => {
    if (!state.session) return
    try {
      return await action(state.session.token)
    } catch (error) {
      if (statusOf(error) !== 401) throw error
      const session = await refreshSession()
      if (!session) {
        setState(current => current.session === state.session ? { status: 'ready', session: null } : current)
        throw error
      }
      setState(current => current.session === state.session ? { status: 'ready', session } : current)
      return action(session.token)
    }
  }

  const signOut = async () => {
    try {
      await authorized(endSession)
    } catch (error) {
      if (statusOf(error) !== 401) throw error
    }
    setState({ status: 'ready', session: null })
  }

  const retry = () => {
    setState({ status: 'checking', session: null })
    setAttempt(previous => previous + 1)
  }

  return (
    <AuthContext.Provider value={{ ...state, signIn, signOut, authorized, retry }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
