import { useId, useState } from 'react'
import { createPortal } from 'react-dom'
import { History } from 'lucide-react'
import { Modal } from '../../Modal'
import { useLoad, type Change, type Detail, type Tool } from '../data'
import { EditStatus, FieldIssue } from './Feedback'
import { RuleHistory } from './RuleHistory'
import { useTextField } from './useField'

type Actions = {
  rid: string
  row: Change
  tools: Tool[]
  readOnly: boolean
}

export const notePreviewLength = 20
const noteCharacters = new Intl.Segmenter(undefined, { granularity: 'grapheme' })

// Apply the same visual limit to the list response and to a freshly saved full note.
function notePreview(body: string) {
  let count = 0
  for (const { index } of noteCharacters.segment(body)) {
    if (count === notePreviewLength) return body.slice(0, index) + '…'
    count++
  }
  return body
}

function NoteEditor({
  row,
  readOnly,
  close,
}: {
  row: Detail
  readOnly: boolean
  close: (body: string) => void
}) {
  const [closing, setClosing] = useState(false)
  const saved = row.annotations.find((n) => n.target === 'change' && n.kind === 'note')
  const note = useTextField(
    { change: row.id, field: 'note' },
    saved?.body ?? '',
    saved?.version ?? 0,
  )
  async function dismiss() {
    if (closing || note.phase === 'composing') return
    setClosing(true)
    if (await note.flush()) close(note.input.value)
    else setClosing(false)
  }
  function retryClose() {
    note.issue?.retry()
    void dismiss()
  }
  return (
    <Modal title="Note" className="rule-notes" close={dismiss} locked={closing} closeOnBackdrop>
      <div className="rule-context">{row.name}</div>
      <fieldset>
        <textarea
          aria-label="Note"
          autoFocus
          rows={5}
          maxLength={100000}
          placeholder={readOnly ? '無內容' : '輸入 Note…'}
          readOnly={readOnly || closing}
          {...note.input}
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
        <FieldIssue issue={note.issue && { ...note.issue, retry: retryClose }} />
      </fieldset>
      <footer>
        <EditStatus phase={note.phase} readOnly={readOnly} />
        <button className="outline" disabled={closing} onClick={dismiss}>
          返回工作表
        </button>
      </footer>
    </Modal>
  )
}

function LoadNote({
  rid,
  row,
  readOnly,
  close,
}: Omit<Actions, 'tools'> & {
  close: (body?: string) => void
}) {
  // Always edit the full, versioned value. The list preview may be shortened or stale.
  const { data, error } = useLoad<Detail>('revisions/' + rid + '/changes/' + row.id)
  if (data) return <NoteEditor row={data} readOnly={readOnly} close={close} />
  return (
    <Modal title="Note" close={() => close()} closeOnBackdrop>
      <div className="rule-context" role={error ? 'alert' : undefined}>
        {error || '載入 Note 中…'}
      </div>
    </Modal>
  )
}

export function RuleActions({ rid, row, tools, readOnly }: Actions) {
  const [active, open] = useState<'note' | 'history'>()
  const [note, setNote] = useState(() => notePreview(row.note_preview))
  const textId = useId()
  const close = () => open(undefined)
  return (
    <td className="rule-actions">
      <div>
        <button
          className={'rule-note' + (note ? '' : ' empty-note')}
          aria-label="Note"
          aria-describedby={textId}
          title={readOnly ? '檢視 Note' : '編輯 Note'}
          onClick={() => open('note')}
        >
          <span id={textId}>{note || (readOnly ? '—' : '新增 Note')}</span>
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
      {active === 'note' &&
        createPortal(
          <LoadNote
            rid={rid}
            row={row}
            readOnly={readOnly}
            close={(body) => {
              if (body !== undefined) setNote(notePreview(body))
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
