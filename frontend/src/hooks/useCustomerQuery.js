import { useCallback, useEffect, useState } from 'react'
import { useAuth } from '../context/auth'
import { readCustomer, readDistricts } from '../services/customer'

const loading = { status: 'loading', data: null }

export function useCustomerQuery(path) {
  return useResourceQuery(path, loadCustomer)
}

function loadCustomer(token, path, signal) {
  return path === '/districts' ? readDistricts(token, signal) : readCustomer(token, path, signal)
}

export function useResourceQuery(path, load) {
  const { authorized } = useAuth()
  const [result, setResult] = useState(loading)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!path) {
      setResult(loading)
      return
    }
    const controller = new AbortController()
    const { signal } = controller
    setResult(loading)
    authorized(token => load(token, path, signal)).then(
      data => { if (!signal.aborted) setResult({ status: 'ready', data }) },
      error => {
        if (!signal.aborted) setResult({ status: error.response?.status === 404 ? 'missing' : 'failed', data: null })
      },
    )
    return () => controller.abort()
  }, [authorized, path, load, attempt])

  const retry = useCallback(() => setAttempt(previous => previous + 1), [])
  return { ...result, retry }
}
