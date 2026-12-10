import { useEffect, useState } from 'react'
import { checkReadiness } from '../services/health'

const messages = {
  checking: 'Checking the database connection…',
  connected: 'The API is connected to the database.',
  unavailable: 'The API is responding, but the database is unavailable.',
  unknown: 'The API did not return a verifiable health response.',
}

export function ServiceStatus() {
  const [attempt, setAttempt] = useState(0)
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    const controller = new AbortController()
    checkReadiness(controller.signal)
      .then(result => {
        if (!controller.signal.aborted) setStatus(result)
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('unknown')
      })
    return () => controller.abort()
  }, [attempt])

  return (
    <>
      <header className="bg-[#102854] text-white">
        <div className="mx-auto max-w-5xl px-5 py-5 text-sm font-semibold tracking-wide sm:px-8">
          Public Distribution System
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-5 py-12 sm:px-8 sm:py-20">
        <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-slate-950 sm:text-6xl">
          AI-Based Smart Fair Price Shop with Smart Token System
        </h1>
        <section className="mt-10 max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8" aria-labelledby="service-heading">
          <h2 id="service-heading" className="text-xl font-semibold">Development service status</h2>
          <p className="mt-3 text-slate-700" role="status">{messages[status]}</p>
          <button
            className="mt-6 rounded-lg bg-blue-700 px-4 py-2.5 font-medium text-white hover:bg-blue-800 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-blue-700 disabled:opacity-60"
            disabled={status === 'checking'}
            onClick={() => {
              setStatus('checking')
              setAttempt(previous => previous + 1)
            }}
          >
            Check again
          </button>
        </section>
      </main>
    </>
  )
}
