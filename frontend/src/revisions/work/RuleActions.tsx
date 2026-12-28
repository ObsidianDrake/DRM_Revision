import { useState } from 'react'
import { createPortal } from 'react-dom'
import { History, MessageSquare, MessageSquareText } from 'lucide-react'
import { Modal } from '../../Modal'
import { useLoad, type Change, type Detail, type Tool } from '../data'
import { EditStatus, FieldIssue } from './Feedback'
import { RuleHistory } from './RuleHistory'
import { useTextField, type Guard } from './useField'

type Actions = {
  rid: string
  row: Change
  tools: Tool[]
  readOnly: boolean
  phase: Guard['phase']
}

function Notes({
  row,
  readOnly,
  phase,
  close,
}: {
  row: Detail
  readOnly: boolean
  phase: Guard['phase']
  close: (hasText: boolean) => void
}) {
  const [closing, setClosing] = useState(false)
  const find = (kind: string) =>
    row.annotations.find((n) => n.target === 'change' && n.kind === kind)
  const c = find('comment')
  const n = find('note')
  const comment = useTextField({ change: row.id, field: 'comment' }, c?.body ?? '', c?.version ?? 0)
  const note = useTextField({ change: row.id, field: 'note' }, n?.body ?? '', n?.version ?? 0)
  async function dismiss() {
    setClosing(true)
    const results = await Promise.all([comment.flush(), note.flush()])
    if (results.every(Boolean)) close(!!(comment.input.value || note.input.value))
    else setClosing(false)
  }
  return (
    <Modal
      title="Comment 與 Note"
      className="rule-notes"
      close={dismiss}
      locked={closing}
      closeOnBackdrop
    >
      <div className="rule-context">{row.name}</div>
      <fieldset>
        {(
          [
            ['Comment', comment],
            ['Note', note],
          ] as const
        ).map(([title, field]) => (
          <div key={title}>
            <label>
              {title}
              <textarea
                aria-label={title}
                rows={5}
                maxLength={100000}
                placeholder={readOnly ? '無內容' : '輸入' + title + '…'}
                readOnly={readOnly || closing}
                {...field.input}
                onKeyDown={(event) => {
                  if (
                    !event.nativeEvent.isComposing &&
                    (event.ctrlKey || event.metaKey) &&
                    event.key === 'Enter'
                  ) {
                    event.preventDefault()
                    event.currentTarget.blur()
                  }
                }}
              />
            </label>
            <FieldIssue issue={field.issue} />
          </div>
        ))}
      </fieldset>
      <footer>
        <EditStatus phase={phase} readOnly={readOnly} />
        <button className="outline" disabled={closing} onClick={dismiss}>
          返回工作表
        </button>
      </footer>
    </Modal>
  )
}

function LoadNotes({
  rid,
  row,
  phase,
  readOnly,
  close,
}: Omit<Actions, 'tools'> & {
  close: (hasText?: boolean) => void
}) {
  const { data, error } = useLoad<Detail>('revisions/' + rid + '/changes/' + row.id)
  if (data) return <Notes row={data} readOnly={readOnly} phase={phase} close={close} />
  return (
    <Modal title="Comment 與 Note" close={() => close()} closeOnBackdrop>
      <div className="rule-context" role={error ? 'alert' : undefined}>
        {error || '載入註記中…'}
      </div>
    </Modal>
  )
}

export function RuleActions({ rid, row, tools, readOnly, phase }: Actions) {
  const [active, open] = useState<'notes' | 'history'>()
  const [annotated, setAnnotated] = useState(row.has_annotation)
  const close = () => open(undefined)
  return (
    <td className="rule-actions">
      <div>
        <button
          className={'icon' + (annotated ? ' annotated' : '')}
          aria-label="Comment 與 Note"
          title={annotated ? '已有 Comment 或 Note' : 'Comment 與 Note'}
          onClick={() => open('notes')}
        >
          {annotated ? <MessageSquareText /> : <MessageSquare />}
        </button>
        <button
          className="icon"
          aria-label="修改紀錄"
          title="修改紀錄"
          onClick={() => open('history')}
        >
          <History />
        </button>
      </div>
      {active === 'notes' &&
        createPortal(
          <LoadNotes
            rid={rid}
            row={row}
            readOnly={readOnly}
            phase={phase}
            close={(hasText) => {
              if (hasText !== undefined) setAnnotated(hasText)
              close()
            }}
          />,
          document.body,
        )}
      {active === 'history' &&
        createPortal(
          <RuleHistory rid={rid} row={row} tools={tools} close={close} />,
          document.body,
        )}
    </td>
  )
}
