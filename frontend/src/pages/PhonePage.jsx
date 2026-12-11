import { Button, OTPInput } from '../components/ui'
import { useRef, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useAuth } from '../context/auth'
import { useLanguage } from '../context/language'
import { sendCode, phoneEnabled } from '../services/phone'

export function PhonePage() {
  const { signIn } = useAuth()
  const { language, t } = useLanguage()
  const requestButton = useRef(null)
  const [phone, setPhone] = useState('')
  const [confirm, setConfirm] = useState(null)
  const [verifiedToken, setVerifiedToken] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState(null)

  if (!phoneEnabled) return <Navigate to="/sign-in" replace />

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError(null)
    setPending(true)
    try {
      if (!confirm) {
        const verify = await sendCode(requestButton.current, phone, language)
        setConfirm(() => verify)
      } else {
        let token = verifiedToken
        if (!token) {
          token = await confirm(form.get('code'))
          setVerifiedToken(token)
        }
        await signIn('firebase', { id_token: token })
      }
    } catch (failure) {
      if (failure.response?.status === 429) setError('loginThrottled')
      else if (!confirm) setError('smsError')
      else if (['auth/invalid-verification-code', 'auth/code-expired', 'auth/session-expired'].includes(failure.code)) setError('invalidCode')
      else setError('unavailable')
    } finally {
      setPending(false)
    }
  }

  return (
    <section className="form-content" aria-labelledby="form-title">
      <h1 id="form-title">{t('phoneSignIn')}</h1>
      <p className="muted">{confirm ? phone : t('phoneDetail')}</p>
      <form className="auth-form" onSubmit={submit} aria-busy={pending}>
        {confirm && !verifiedToken && (
          <>
            <label htmlFor="otp">{t('code')}</label>
            <OTPInput id="otp" name="code" invalid={error === 'invalidCode'} />
          </>
        )}
        {!confirm && (
          <>
            <label htmlFor="phone">{t('phone')}</label>
            <input id="phone" name="phone" type="tel" autoComplete="tel" pattern="[+][1-9][0-9]{7,14}" placeholder="+91" value={phone} onChange={event => setPhone(event.target.value)} required />
          </>
        )}
        {error && <p className="error" role="alert">{t(error)}</p>}
        <Button ref={requestButton} loading={pending}>
          {t(pending ? 'working' : confirm ? 'verifyCode' : 'sendCode')}
        </Button>
        {confirm && <button type="button" className="secondary" disabled={pending} onClick={() => {
          setConfirm(null)
          setVerifiedToken('')
          setError(null)
        }}>{t('changePhone')}</button>}
      </form>
      <p className="form-footer"><Link to="/sign-in">{t('signIn')}</Link></p>
    </section>
  )
}
