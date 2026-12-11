import { Button } from '../components/ui'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { statusOf } from '../services/auth'
import { phoneEnabled } from '../services/phone'

export function CredentialsPage({ registering = false }) {
  const { t } = useLanguage()
  const { signIn } = useAuth()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setPending(true)
    setError(null)
    try {
      await signIn(registering ? 'register' : 'login', {
        email: form.get('email').trim(), password: form.get('password'),
      })
    } catch (failure) {
      const status = statusOf(failure)
      if (status === 401) setError('invalidLogin')
      else if (status === 429) setError('loginThrottled')
      else if (status === 409) setError('duplicate')
      else if (status === 422) setError('invalidDetails')
      else setError('unavailable')
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="form-content" aria-labelledby="form-title">
      <h1 id="form-title">{t(registering ? 'register' : 'signIn')}</h1>
      <p className="muted">{t(registering ? 'registerDetail' : 'signInDetail')}</p>
      <form onSubmit={submit} className="auth-form" aria-busy={pending}>
        <label htmlFor="email">{t('email')}</label>
        <input id="email" name="email" type="email" autoComplete="username" maxLength={254} required />
        <label htmlFor="password">{t('password')}</label>
        <input
          id="password" name="password" type="password" required maxLength={128}
          minLength={registering ? 12 : undefined}
          aria-describedby={registering ? 'password-help' : undefined}
          autoComplete={registering ? 'new-password' : 'current-password'}
        />
        {registering && <p className="field-hint" id="password-help">{t('passwordHelp')}</p>}
        {error && <p className="error" role="alert">{t(error)}</p>}
        <Button disabled={pending}>{t(pending ? 'working' : registering ? 'create' : 'signIn')}</Button>
      </form>
      <p className="form-footer">
        {t(registering ? 'alreadyRegistered' : 'newHere')}{' '}
        <Link to={registering ? '/sign-in' : '/register'}>{t(registering ? 'signIn' : 'create')}</Link>
      </p>
      {!registering && phoneEnabled && <Link className="phone-link" to="/sign-in/phone">{t('phoneSignIn')}</Link>}
    </section>
  )
}
