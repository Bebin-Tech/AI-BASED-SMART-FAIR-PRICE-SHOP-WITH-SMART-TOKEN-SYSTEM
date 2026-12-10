import { Link } from 'react-router-dom'

export function Button({ variant = 'primary', className = '', ...props }) {
  return <button className={`${variant} ${className}`.trim()} {...props} />
}

export function ButtonLink({ variant = 'secondary', ...props }) {
  return <Link className={variant} {...props} />
}

export function Panel({ as: Element = 'section', className = '', ...props }) {
  return <Element className={`content-card ${className}`.trim()} {...props} />
}

export function PageHeader({ title, children }) {
  return <div className="page-heading"><h1>{title}</h1>{children}</div>
}

export function StatusBadge({ children, tone = 'neutral' }) {
  return <span className="status-badge" data-tone={tone}>{children}</span>
}

export function EmptyState({ children }) {
  return <p className="empty-state" role="status">{children}</p>
}
