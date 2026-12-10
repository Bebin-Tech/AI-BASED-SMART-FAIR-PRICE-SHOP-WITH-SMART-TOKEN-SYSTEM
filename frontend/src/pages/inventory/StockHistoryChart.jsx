import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useLanguage } from '../../context/language'
import { quantityText } from './InventoryShared'

export default function StockHistoryChart({ history, unit }) {
  const { language, t } = useLanguage()
  const locale = language === 'ta' ? 'ta-IN' : 'en-IN'
  const month = new Intl.DateTimeFormat(locale, { month: 'short', year: '2-digit', timeZone: 'UTC' })
  const format = value => quantityText(value, unit, language, t)
  const data = history.map(period => ({
    month: month.format(new Date(period.month)),
    received: Number(period.received), distributed: Number(period.distributed),
  }))

  return (
    <div className="stock-history-chart" aria-label={t('monthlyUtilization')}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data} margin={{ top: 10, right: 8, bottom: 2, left: 4 }}>
          <CartesianGrid vertical={false} stroke="#dbe5f2" />
          <XAxis dataKey="month" tickLine={false} tick={{ fill: '#40516b', fontSize: 11 }} />
          <YAxis width={44} tickLine={false} tick={{ fill: '#40516b', fontSize: 11 }} />
          <Tooltip formatter={format} />
          <Legend />
          <Bar dataKey="received" name={t('INCOMING')} fill="#426ca5" radius={[4, 4, 0, 0]} />
          <Bar dataKey="distributed" name={t('distributed')} fill="#177b75" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
