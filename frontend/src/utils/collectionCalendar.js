import { saveBlob } from './download'

const timestamp = value => new Date(value).toISOString().replace(/[-:]|\.\d{3}/g, '')
const escapeText = value => value.replace(/\\/g, '\\\\').replace(/\r\n|[\r\n]/g, '\\n').replace(/[,;]/g, '\\$&')

function foldLine(line) {
  const encoder = new TextEncoder()
  let size = 0
  let result = ''
  for (const character of line) {
    const bytes = encoder.encode(character).length
    if (size + bytes > 75) {
      result += '\r\n '
      size = 1
    }
    result += character
    size += bytes
  }
  return result
}

export function collectionCalendar(booking, title, now = new Date()) {
  return [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//SmartRation//Collection//EN',
    'BEGIN:VEVENT', `UID:${booking.id}@smartration`, `DTSTAMP:${timestamp(now)}`,
    `DTSTART:${timestamp(booking.starts_at)}`, `DTEND:${timestamp(booking.ends_at)}`,
    `SUMMARY:${escapeText(title)}`, `LOCATION:${escapeText(booking.shop_name)}`,
    'END:VEVENT', 'END:VCALENDAR', '',
  ].map(foldLine).join('\r\n')
}

export function downloadCollectionCalendar(booking, title) {
  const calendar = collectionCalendar(booking, title)
  saveBlob(new Blob([calendar], { type: 'text/calendar;charset=utf-8' }), 'smartration-collection.ics')
}
