import { useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { Modal } from '../../Modal'
import { useLoad, type Change, type Tool } from '../data'
import { display, fields } from './Feedback'

type Event = {
  id: string
  target: string
  field: string
  time: string
  actor: string | null
  source: string
  old: unknown
  new: unknown
  version: number
}

const pageSize = 20

export function RuleHistory({
  rid,
  row,
  tools,
  close,
}: {
  rid: string
  row: Change
  tools: Tool[]
  close: () => void
}) {
  const [cursors, setCursors] = useState<string[]>([])
  const before = cursors.at(-1)
  const query = new URLSearchParams({ change_id: row.id, limit: String(pageSize + 1) })
  if (before) query.set('before', before)
  const { data, error } = useLoad<Event[]>('revisions/' + rid + '/history?' + query)
  function caption(event: Event) {
    const [, workId, position] = /^work\/(\d+)(?:\/owner\/([12]))?$/.exec(event.target) ?? []
    const work = row.work.find((w) => w.id === workId)
    const tool = tools.find((t) => t.id === work?.tool_id)
    const owner = position && (position === '1' ? '1st' : '2nd')
    return [tool?.name, owner, fields[event.field] || event.field].filter(Boolean).join(' · ')
  }
  return (
    <Modal title="修改紀錄" className="rule-history" close={close} closeOnBackdrop>
      <div className="rule-context">{row.name}</div>
      <div key={before ?? 'latest'} className="history-list">
        {error ? (
          <p role="alert">{error}</p>
        ) : !data ? (
          '載入中…'
        ) : !data.length ? (
          '尚無修改紀錄'
        ) : (
          data.slice(0, pageSize).map((event) => (
            <article key={event.id}>
              <strong>{caption(event)}</strong>
              <small>
                {new Date(event.time + 'Z').toLocaleString('zh-TW')} ·{' '}
                {event.actor ? '#' + event.actor : '未登入'} · {event.source} · v{event.version}
              </small>
              <div>
                <p>{display(event.field, event.old)}</p>
                <ArrowRight aria-label="變更為" />
                <p>{display(event.field, event.new)}</p>
              </div>
            </article>
          ))
        )}
      </div>
      <footer>
        <small>第 {cursors.length + 1} 頁</small>
        <button
          className="icon"
          disabled={!before}
          aria-label="較新紀錄"
          onClick={() => setCursors(cursors.slice(0, -1))}
        >
          <ChevronLeft />
        </button>
        <button
          className="icon"
          disabled={!data || data.length <= pageSize}
          aria-label="較舊紀錄"
          onClick={() => data && setCursors([...cursors, data[pageSize - 1].id])}
        >
          <ChevronRight />
        </button>
      </footer>
    </Modal>
  )
}
