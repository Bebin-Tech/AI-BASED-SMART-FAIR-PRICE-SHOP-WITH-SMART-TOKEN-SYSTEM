import { useEffect, useState } from 'react'
import { useAuth } from '../context/auth'
import { readCustomer, readDistricts } from '../services/customer'

const loading = { status: 'loading', data: null }

export function useCustomerQuery(path) {
  const { authorized } = useAuth()
  const [result, setResult] = useState(loading)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setResult(loading)
    authorized(token => path === '/districts'
      ? readDistricts(token, signal)
      : readCustomer(token, path, signal),
    ).then(
      data => { if (!signal.aborted) setResult({ status: 'ready', data }) },
      error => {
        if (!signal.aborted) setResult({ status: error.response?.status === 404 ? 'missing' : 'failed', data: null })
      },
    )
    return () => controller.abort()
  }, [authorized, path, attempt])

  return {
    ...result,
    retry: () => setAttempt(previous => previous + 1),
  }
}
