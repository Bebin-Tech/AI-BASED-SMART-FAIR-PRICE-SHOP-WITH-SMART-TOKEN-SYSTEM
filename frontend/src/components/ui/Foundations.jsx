import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertBanner, Modal, Panel } from './index'

const fields = { input: 'input', select: 'select', textarea: 'textarea' }

function Control({ as = 'input', label, hint, error, id, children, ...props }) {
  const fallback = useId()
  const key = id || fallback
  const InputElement = fields[as]
  const describedBy = [hint && `${key}-hint`, error && `${key}-error`].filter(Boolean).join(' ')
  return <div className="civic-field">
    <label htmlFor={key}>{label}</label>
    <InputElement id={key} aria-describedby={describedBy || undefined} aria-invalid={error ? true : undefined} {...props}>
      {children}
    </InputElement>
    {hint && <small id={`${key}-hint`} className="muted">{hint}</small>}
    {error && <small id={`${key}-error`} className="field-error">{error}</small>}
  </div>
}

export const Input = props => <Control {...props} />
export const Select = props => <Control as="select" {...props} />
export const Textarea = props => <Control as="textarea" {...props} />
export const DatePicker = props => <Control type="date" {...props} />

export function Combobox({ options, ...props }) {
  const list = useId()
  return <>
    <Input list={list} {...props} />
    <datalist id={list}>{options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}</datalist>
  </>
}

export function Checkbox({ label, ...props }) {
  return <label className="civic-choice"><input type="checkbox" {...props} />{label}</label>
}

export function Radio({ label, ...props }) {
  return <label className="civic-choice"><input type="radio" {...props} />{label}</label>
}

export function Switch({ label, ...props }) {
  return <label className="civic-choice"><input type="checkbox" role="switch" {...props} />{label}</label>
}

export function Accordion({ items }) {
  return <div className="civic-accordion">{items.map(({ title, content }) => <details key={title}>
    <summary>{title}</summary>{content}
  </details>)}</div>
}

export function Breadcrumbs({ label, items }) {
  return <nav aria-label={label}><ol className="civic-breadcrumbs">
    {items.map(({ label: text, to }) => <li key={text}>
      {to ? <Link to={to}>{text}</Link> : <span aria-current="page">{text}</span>}
    </li>)}
  </ol></nav>
}

export function Drawer(props) {
  return <Modal className="civic-drawer" {...props} />
}

export function BottomSheet(props) {
  return <Modal className="civic-sheet" {...props} />
}

export function Badge({ children }) {
  return <span className="status-badge">{children}</span>
}

export function Avatar({ label, initials }) {
  return <span className="civic-avatar" role="img" aria-label={label}>{initials}</span>
}

export function Tooltip({ label, children }) {
  const id = useId()
  return <span className="civic-tooltip" aria-describedby={id}>{children}<span role="tooltip" id={id}>{label}</span></span>
}

export function Toast({ children, tone }) {
  return <div className="civic-toast"><AlertBanner tone={tone}>{children}</AlertBanner></div>
}

export function Divider() {
  return <hr className="civic-divider" />
}

export function FilterBar({ children, onSubmit }) {
  return <form className="government-filters" onSubmit={onSubmit}>{children}</form>
}

export function ChartCard({ title, actions, children }) {
  return <Panel><div className="page-heading"><h2>{title}</h2>{actions}</div>{children}</Panel>
}

export function Tabs({ label, items }) {
  const id = useId()
  const [active, setActive] = useState(0)
  function move(event) {
    const moves = { ArrowRight: (active + 1) % items.length, ArrowLeft: (active - 1 + items.length) % items.length,
      Home: 0, End: items.length - 1 }
    if (moves[event.key] === undefined) return
    event.preventDefault()
    const index = moves[event.key]
    setActive(index)
    event.currentTarget.querySelectorAll('[role="tab"]')[index]?.focus()
  }
  return <div className="civic-tabs">
    <div role="tablist" aria-label={label} onKeyDown={move}>
      {items.map((item, index) => <button key={item.label} type="button" role="tab" id={`${id}-tab-${index}`}
        aria-controls={`${id}-panel-${index}`} aria-selected={index === active} tabIndex={index === active ? 0 : -1}
        onClick={() => setActive(index)}>{item.label}</button>)}
    </div>
    {items.map((item, index) => <div key={item.label} role="tabpanel" id={`${id}-panel-${index}`}
      aria-labelledby={`${id}-tab-${index}`} hidden={index !== active} tabIndex={0}>{item.content}</div>)}
  </div>
}
