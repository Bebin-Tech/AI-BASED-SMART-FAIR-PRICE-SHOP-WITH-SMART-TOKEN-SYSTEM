import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button, Panel } from '../../components/ui'
import { Brand } from '../../components/Brand'
import { LanguageSwitch } from '../../components/LanguageSwitch'
import { useAuth } from '../../context/auth'
import { useLanguage } from '../../context/language'
import { writeBooking } from '../../services/bookings'

const copy = {
  en: { question: 'Ask a question', shop: 'Shop name, ID, or district (optional)', ask: 'Ask',
    listen: 'Use microphone', listening: 'Listening…', stop: 'Stop listening', speak: 'Read answer aloud',
    hint: 'Ask about tokens, stock, entitlements, or shops.',
    mic: 'Your browser may send microphone audio to its speech provider. Review the transcript before submitting.',
    noMic: 'Microphone input is unavailable in this browser. You can type your question.',
    micError: 'Voice input failed. Check microphone access or type your question.',
    noVoice: 'No matching on-device voice is available. You can read the answer on screen.',
    noAnswer: 'No matching records were returned.', error: 'The assistant could not answer. Try again.',
    remaining: 'Remaining', allocated: 'Allocated' },
  ta: { question: 'கேள்வி கேளுங்கள்', shop: 'கடை பெயர், எண் அல்லது மாவட்டம் (விருப்பம்)', ask: 'கேட்கவும்',
    listen: 'ஒலிவாங்கியைப் பயன்படுத்தவும்', listening: 'கேட்கிறது…', stop: 'கேட்பதை நிறுத்தவும்',
    speak: 'பதிலை உரக்கப் படிக்கவும்', hint: 'டோக்கன், இருப்பு, ஒதுக்கீடு அல்லது கடை பற்றிக் கேளுங்கள்.',
    mic: 'உங்கள் உலாவி ஒலியைப் பேச்சுச் சேவைக்கு அனுப்பலாம். அனுப்புவதற்கு முன் உரையைச் சரிபார்க்கவும்.',
    noMic: 'இந்த உலாவியில் குரல் உள்ளீடு கிடைக்கவில்லை. கேள்வியைத் தட்டச்சு செய்யலாம்.',
    micError: 'குரல் உள்ளீடு தோல்வியடைந்தது. அனுமதியைச் சரிபார்க்கவும் அல்லது தட்டச்சு செய்யவும்.',
    noVoice: 'பொருத்தமான சாதனக் குரல் கிடைக்கவில்லை. பதிலைத் திரையில் படிக்கலாம்.',
    noAnswer: 'பொருந்தும் பதிவுகள் கிடைக்கவில்லை.', error: 'பதிலைப் பெற முடியவில்லை. மீண்டும் முயலவும்.',
    remaining: 'மீதம்', allocated: 'ஒதுக்கீடு' },
}

function AssistantForm({ personal, language }) {
  const { authorized } = useAuth()
  const { t } = useLanguage()
  const labels = copy[language]
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const [question, setQuestion] = useState('')
  const [shop, setShop] = useState('')
  const [result, setResult] = useState(null)
  const [pending, setPending] = useState(false)
  const [listening, setListening] = useState(false)
  const [error, setError] = useState('')
  const recognition = useRef(null)
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition

  useEffect(() => () => {
    if (recognition.current) {
      recognition.current.onend = null
      recognition.current.onerror = null
      recognition.current.onresult = null
      recognition.current.abort()
    }
    window.speechSynthesis?.cancel()
  }, [])

  async function ask(event) {
    event.preventDefault()
    setPending(true)
    setError('')
    setResult(null)
    const data = { question: question.trim(), language, shop: shop.trim() }
    try {
      setResult(personal
        ? await authorized(token => writeBooking(token, '/customer/assistant', data))
        : await writeBooking(undefined, '/assistant', data))
    } catch {
      setError(labels.error)
    } finally {
      setPending(false)
    }
  }

  function listen() {
    if (listening) {
      recognition.current?.stop()
      return
    }
    const input = new SpeechRecognition()
    recognition.current = input
    input.lang = locale
    input.onresult = event => setQuestion(event.results[0][0].transcript.slice(0, 400))
    input.onerror = () => setError(labels.micError)
    input.onend = () => setListening(false)
    setError('')
    try {
      input.start()
      setListening(true)
    } catch {
      setError(labels.micError)
    }
  }

  const date = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
  const lines = result?.items.map(row => {
    if (result.intent === 'tokens') return [row.token_number, row.shop_name, t(row.status), date.format(new Date(row.starts_at))]
    if (result.intent === 'shops') return [row.name, row.code, row.address, row.working_hours].filter(Boolean)
    if (result.intent === 'entitlements') return [
      (language === 'ta' && row.name_ta) || row.name,
      labels.allocated + ' ' + row.allocated_quantity + ' ' + row.unit,
      labels.remaining + ' ' + row.remaining_quantity + ' ' + row.unit,
    ]
    return [row.name, row.quantity + ' ' + row.unit]
  }) || []

  function readAloud() {
    setError('')
    const speech = window.speechSynthesis
    const voice = speech?.getVoices().find(item => item.localService && item.lang.toLowerCase() === locale.toLowerCase())
      || speech?.getVoices().find(item => item.localService && item.lang.toLowerCase().split('-')[0] === language)
    if (!voice || !window.SpeechSynthesisUtterance) {
      setError(labels.noVoice)
      return
    }
    const utterance = new SpeechSynthesisUtterance([result.answer, ...lines.map(line => line.join('. '))].join('. '))
    utterance.lang = locale
    utterance.voice = voice
    utterance.onerror = event => { if (!['canceled', 'interrupted'].includes(event.error)) setError(labels.noVoice) }
    speech.cancel()
    speech.speak(utterance)
  }

  return <>
    <p>{labels.hint}</p>
    <form className="auth-form customer-form service-form" onSubmit={ask}>
      <label htmlFor="assistant-question">{labels.question}</label>
      <textarea id="assistant-question" required maxLength={400} rows={3} value={question} onChange={event => setQuestion(event.target.value)} />
      {personal && <>
        <label htmlFor="assistant-shop">{labels.shop}</label>
        <input id="assistant-shop" value={shop} maxLength={120} onChange={event => setShop(event.target.value)} />
      </>}
      <div className="row-actions">
        <Button type="submit" disabled={pending || listening || !question.trim()}>{labels.ask}</Button>
        {SpeechRecognition && <Button type="button" variant="secondary" disabled={pending} onClick={listen}>
          {listening ? labels.stop : labels.listen}
        </Button>}
      </div>
      <p className="muted" role="status">{listening ? labels.listening : SpeechRecognition ? labels.mic : labels.noMic}</p>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <section aria-live="polite" className="section-top">
      <p>{result.answer}</p>
      {!personal && <Link to="/sign-in" state={{ from: '/portal/customer/assistant' }}>{t('signIn')}</Link>}
      {personal && !lines.length && (result.intent === 'tokens' || result.intent === 'entitlements') && <p>{labels.noAnswer}</p>}
      <ul className="service-records">{lines.map((line, index) => <li key={index}>{line.join(' · ')}</li>)}</ul>
      <Button type="button" variant="secondary" onClick={readAloud}>{labels.speak}</Button>
    </section>}
  </>
}

export function AssistantPage({ personal = false }) {
  const { language, t } = useLanguage()
  const content = <Panel>
    <h1>{t('rationAssistant')}</h1>
    <AssistantForm key={language} language={language} personal={personal} />
  </Panel>
  return personal ? content : <>
    <header className="public-header"><div className="header-content"><Brand /><LanguageSwitch /></div></header>
    <main className="portal-content mx-auto max-w-4xl">{content}</main>
  </>
}
