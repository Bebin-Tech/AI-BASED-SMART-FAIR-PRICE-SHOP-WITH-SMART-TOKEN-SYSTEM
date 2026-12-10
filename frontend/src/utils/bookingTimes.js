const timeZone = 'Asia/Kolkata'

export function collectionDate(daysAhead = 0) {
  const date = new Date(Date.now() + daysAhead * 86_400_000)
  return new Intl.DateTimeFormat('en-CA', {
    timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(date)
}

export function formatSlot(slot, language) {
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const date = new Date(slot.starts_at)
  const day = new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone }).format(date)
  const time = new Intl.DateTimeFormat(locale, { hour: 'numeric', minute: '2-digit', timeZone })
  return `${day} · ${time.format(date)} – ${time.format(new Date(slot.ends_at))}`
}
