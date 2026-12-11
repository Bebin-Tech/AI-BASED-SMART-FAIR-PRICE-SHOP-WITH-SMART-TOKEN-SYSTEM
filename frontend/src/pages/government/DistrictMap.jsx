import boundaries from './tamil-nadu-districts.json'

const normalize = name => name.toLowerCase().replace(/[^a-z]/g, '')
const aliases = {
  chengalpattu: 'chengalputtu', kanchipuram: 'kancheepuram', kanyakumari: 'kanniyakumari',
  nilgiris: 'thenilgiris', tiruvallur: 'thiruvallur', tiruvarur: 'thiruvarur', villupuram: 'viluppuram',
  thoothukudi: 'thoothukkudi', tirupattur: 'tirupathur',
}
const districtKey = name => aliases[normalize(name)] || normalize(name)

export default function DistrictMap({ districts, rows, selected, onSelect }) {
  const directory = new Map(districts.map(district => [districtKey(district.name), district]))
  const counts = new Map(rows.map(row => [districtKey(row.name), row.distributions]))
  const maximum = Math.max(1, ...counts.values())
  return <>
    <svg viewBox="0 0 500 580" aria-label="Tamil Nadu district map" className="mx-auto block w-full max-w-lg">
      {Object.entries(boundaries).map(([name, path]) => {
        const key = districtKey(name)
        const district = directory.get(key)
        const count = counts.get(key) || 0
        const active = !!district && district.id === selected
        const choose = () => onSelect(active ? '' : district.id)
        return <path key={name} d={path} fillRule="evenodd"
          fill={active ? '#134e4a' : district ? '#0f766e' : '#e5e7eb'}
          fillOpacity={active || !district ? 1 : 0.24 + 0.76 * Math.sqrt(count / maximum)}
          stroke={active ? '#111827' : '#ffffff'} strokeWidth={active ? 2 : 0.65}
          role={district ? 'button' : undefined} tabIndex={district ? 0 : undefined}
          aria-label={district ? district.name + ', ' + count + ' distributions' : undefined}
          aria-pressed={district ? active : undefined}
          onClick={district ? choose : undefined}
          onKeyDown={district ? event => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault()
              choose()
            }
          } : undefined}>
          <title>{name}{district ? ' · ' + count + ' distributions' : ''}</title>
        </path>
      })}
    </svg>
    <p className="muted">Darker districts recorded more distributions. Select a district to compare its shops.</p>
    <p><a href="https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/">District boundaries by geoBoundaries</a> · 2021 · <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a></p>
  </>
}
