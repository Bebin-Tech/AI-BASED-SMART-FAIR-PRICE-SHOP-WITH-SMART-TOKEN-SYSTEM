import { useRef } from 'react'
import { Button, Panel } from '../../components/ui'
import { useLanguage } from '../../context/language'
import { useLiveQueue } from '../../hooks/useLiveQueue'
import { OperatorShop } from '../../layouts/OperatorShop'
import { messages } from '../../utils/messages'

function QueueScreen({ shopId }) {
  const { t } = useLanguage()
  const screen = useRef(null)
  const queue = useLiveQueue(`/shops/${shopId}/queue`, `/api/v1/ws/queues/shops/${shopId}`)
  const data = queue.data
  const fullscreen = typeof screen.current?.requestFullscreen === 'function' || document.fullscreenEnabled

  return <Panel className="public-queue-screen" ref={screen} as="section">
    <header className="page-heading"><h2>{data?.shop_name || t('liveQueue')}</h2>
      {fullscreen && <Button type="button" variant="secondary" onClick={() => {
        const action = document.fullscreenElement ? document.exitFullscreen() : screen.current.requestFullscreen()
        action.catch(() => {})
      }}>{t('queueFullscreen')}</Button>}
    </header>
    <p role="status">{t(queue.connection === 'live' ? 'queueLive' : queue.failed ? 'queueDenied' : 'queueConnecting')}</p>
    {data && <>
      <div className="public-queue-serving" aria-live="polite">
        <h2>{t('nowServing')}</h2><p>{data.serving?.token_number || t('counterIdle')}</p>
      </div>
      <h2>{t('nextToken')}</h2>
      {data.waiting.length ? <ol>{data.waiting.slice(0, 5).map(entry => <li key={entry.id}>{entry.token_number}</li>)}</ol>
        : <p>{t('noWaitingTokens')}</p>}
      <footer><span lang="en">{messages.en.publicService}</span> · <span lang="ta">{messages.ta.publicService}</span></footer>
    </>}
  </Panel>
}

export function PublicQueueDisplay() {
  return <OperatorShop title="queueDisplay">{shopId => <QueueScreen key={shopId} shopId={shopId} />}</OperatorShop>
}
