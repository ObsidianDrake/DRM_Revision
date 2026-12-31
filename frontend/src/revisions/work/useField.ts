import {
  createContext,
  useCallback,
  useContext,
  useId,
  useLayoutEffect,
  useState,
  type ChangeEvent,
  type CompositionEvent,
} from 'react'
import { api } from '../../api'
import { FieldQueue, type Phase } from './fieldQueue'

type Track = (key: string, phase?: Phase) => void

// Keep edits local to the field. Only navigation and the status indicator need a shared signal.
export function useWorkGuard() {
  const [active, setActive] = useState<Record<string, Phase>>({})
  const track = useCallback<Track>((key, phase) => {
    setActive((previous) => {
      if (previous[key] === phase) return previous
      const next = { ...previous }
      if (phase) next[key] = phase
      else delete next[key]
      return next
    })
  }, [])
  const phases = Object.values(active)
  const blocked = phases.length > 0
  useLayoutEffect(() => {
    if (!blocked) return
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [blocked])
  const priority: Phase[] = ['conflict', 'failed', 'composing', 'saving', 'draft']
  return { track, blocked, phase: priority.find((p) => phases.includes(p)) }
}

export type Guard = ReturnType<typeof useWorkGuard>
export const EditContext = createContext<{
  rid: string
  readOnly: boolean
  track: Track
  invalidate: (field: string, value: Value) => void
} | null>(null)

type Target =
  | { work: string; field: 'owner' | 'status' | 'qa'; position: 1 | 2 }
  | { work: string; field: 'review' | 'second' }
  | { change: string; field: 'note' }
type Value = number | boolean | string | null

async function patch<T extends Value>(rid: string, target: Target, value: T, version: number) {
  const path =
    'work' in target ? 'work/' + target.work : 'changes/' + target.change + '/' + target.field
  const body =
    'work' in target
      ? { field: target.field, position: 'position' in target ? target.position : undefined, value }
      : { body: value }
  return api<{ value: T; version: number }>('v1/revisions/' + rid + '/' + path, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', 'X-DRM-Client': 'web' },
    body: JSON.stringify({ ...body, version }),
  })
}

export function useField<T extends Value>(target: Target, initial: T, version: number) {
  const { rid, readOnly, track, invalidate } = useContext(EditContext)!
  const id = useId()
  const [value, setValue] = useState(initial)
  const [phase, setPhase] = useState<Phase>()
  // Rows are keyed by revision, work and owner. Freeze that address for every
  // queued write. ACKs never assign to the input or move its selection.
  const [queue] = useState(() => {
    const writer: FieldQueue<T> = new FieldQueue<T>(
      initial,
      version,
      (next, counter) => patch(rid, target, next, counter),
      () => {
        setPhase(writer.phase)
        track(id, writer.phase)
        if (!writer.phase) invalidate(target.field, writer.latest)
      },
    )
    return writer
  })

  function commit(next: T) {
    if (readOnly) return
    setValue(next)
    queue.enqueue(next)
  }

  return {
    value,
    phase,
    readOnly,
    setValue,
    commit,
    queue,
    locked: !!queue.error || (target.field === 'second' && phase === 'saving'),
    issue:
      phase !== 'composing' && queue.error
        ? {
            message: queue.error.message,
            field: target.field,
            value,
            current: queue.current,
            retry: () => queue.retry(),
            discard: () => setValue(queue.discard()),
          }
        : undefined,
  }
}

type TextControl = HTMLInputElement | HTMLTextAreaElement
type TextTarget =
  | { work: string; field: 'owner'; position: 1 | 2 }
  | { change: string; field: 'note' }

export function useTextField(target: TextTarget, initial: string | null, version: number) {
  const { queue, setValue, value, phase, issue, readOnly } = useField(target, initial, version)
  const flush = () => queue.flush()
  // Keep the field's acknowledged version, but detach edit and IME handlers while viewing.
  if (readOnly) return { phase, issue, flush, input: { value: value ?? '' } }

  function input(text: string) {
    // Owner is trimmed by the API. Keep spaces and the caret intact while the
    // user is still typing a multi-word name.
    setValue(text)
    if (target.field === 'note') queue.stage(text)
    else queue.enqueue(text.trim() || null)
  }

  return {
    phase,
    issue,
    flush,
    input: {
      value: value ?? '',
      onCompositionStart: () => queue.beginComposition(),
      onCompositionEnd: (event: CompositionEvent<TextControl>) => input(event.currentTarget.value),
      onChange(event: ChangeEvent<TextControl>) {
        const text = event.currentTarget.value
        if ((event.nativeEvent as InputEvent).isComposing || queue.phase === 'composing') {
          if (queue.phase !== 'composing') queue.beginComposition()
          setValue(text)
        } else input(text)
      },
      onBlur() {
        if (target.field === 'owner' && queue.phase !== 'composing') setValue(queue.latest)
      },
    },
  }
}

export type Issue = NonNullable<ReturnType<typeof useField>['issue']>
