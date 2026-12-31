import { CheckCheck, CircleAlert, LoaderCircle, LockKeyhole, PencilLine } from 'lucide-react'
import { states } from '../data'
import type { Guard, Issue } from './useField'

export const fields: Record<string, string> = {
  owner_label: 'Owner',
  owner: 'Owner',
  status_code: 'Status',
  status: 'Status',
  qa_checked: 'QA',
  qa: 'QA',
  reviewed: 'Review',
  review: 'Review',
  second_state: '2nd Owner',
  second: '2nd Owner',
  note: 'Note',
}
export function display(field: string, value: unknown) {
  if (value == null || value === '') return '（空白）'
  if (typeof value === 'boolean') return value ? '已勾選' : '未勾選'
  if (fields[field] === 'Status') return states[Number(value)]
  if (fields[field] === '2nd Owner')
    return value === 'required' ? '需要' : value === 'none' ? '不需要' : '待確認'
  return String(value)
}

export function FieldIssue({ issue }: { issue?: Issue }) {
  if (!issue) return null
  const { field, value, current, message, discard, retry } = issue
  return (
    <div role="alert" className="field-issue">
      <strong>
        {fields[field]} · {message}
      </strong>
      {current && (
        <>
          <p>資料庫 {display(field, current.value)}</p>
          <p>我的輸入 {display(field, value)}</p>
        </>
      )}
      <div>
        <button onClick={discard}>{current ? '採用資料庫版本' : '捨棄變更'}</button>
        {!(field === 'second' && current?.value === 'required') && (
          <button onClick={retry}>{current ? '重新送出我的值' : '重試'}</button>
        )}
      </div>
    </div>
  )
}

export function EditStatus({ phase, readOnly }: { phase: Guard['phase']; readOnly: boolean }) {
  if (readOnly)
    return (
      <span className="work-feedback">
        <LockKeyhole />
        唯讀
      </span>
    )
  return (
    <span className={'work-feedback ' + (phase || 'ready')} aria-live="polite">
      {phase === 'saving' ? (
        <>
          <LoaderCircle className="spin" />
          儲存中
        </>
      ) : phase === 'conflict' ? (
        <>
          <CircleAlert />
          編輯衝突，請比對欄位內容
        </>
      ) : phase === 'failed' ? (
        <>
          <CircleAlert />
          儲存失敗，請處理標示的欄位
        </>
      ) : phase === 'composing' || phase === 'draft' ? (
        <>
          <PencilLine />
          {phase === 'composing' ? '組字中' : '關閉時儲存'}
        </>
      ) : (
        <>
          <CheckCheck />
          已儲存
        </>
      )}
    </span>
  )
}
