import type { ApiError } from '../../api'

type Result<T> = { value: T; version: number }
export type Phase = 'composing' | 'draft' | 'saving' | 'failed' | 'conflict'

// A field has one writer. Only a successful response advances the version, and
// the head stays in the queue until that response arrives, including on failure.
export class FieldQueue<T> {
  private pending: T[] = []
  private draft?: { value: T }
  private running?: Promise<boolean>
  private confirmed: Result<T>
  private composing = false
  error?: ApiError

  constructor(
    initial: T,
    version: number,
    private send: (value: T, version: number) => Promise<Result<T>>,
    private notify: () => void,
  ) {
    this.confirmed = { value: initial, version }
  }

  get current() {
    return this.error?.data.current as Result<T> | undefined
  }

  get phase(): Phase | undefined {
    if (this.composing) return 'composing'
    if (this.error) return this.current ? 'conflict' : 'failed'
    if (this.pending.length) return 'saving'
    if (this.draft) return 'draft'
  }

  get latest(): T {
    return this.pending.length ? this.pending[this.pending.length - 1] : this.confirmed.value
  }

  beginComposition() {
    this.composing = true
    this.notify()
  }

  // A Note is one edit per dialog. Keep typing out of the write queue until close.
  stage(value: T) {
    this.composing = false
    this.draft = value === this.latest ? undefined : { value }
    this.notify()
  }

  enqueue(value: T) {
    this.composing = false
    // Compare against the tail, not the last ACK. A → AB → A is three edits.
    if (value !== this.latest) this.pending.push(value)
    this.start()
  }

  private start() {
    if (!this.running && !this.error && this.pending.length) this.running = this.drain()
    this.notify()
  }

  private async drain() {
    try {
      while (this.pending.length) {
        this.confirmed = await this.send(this.pending[0], this.confirmed.version)
        this.pending.shift()
      }
      return true
    } catch (error) {
      this.error = error as ApiError
      return false
    } finally {
      this.running = undefined
      this.notify()
    }
  }

  async flush(): Promise<boolean> {
    if (this.phase === 'draft' && this.draft) {
      const { value } = this.draft
      this.draft = undefined
      this.enqueue(value)
    }
    while (this.running) await this.running
    return !this.phase
  }

  retry() {
    if (!this.error || this.composing) return
    // Send only the compared or corrected draft. Even a correction back to the
    // original must check the version in case the first response was lost.
    if (this.current || this.draft || this.error.data.code === 'invalid_input') {
      const value = this.draft ? this.draft.value : this.latest
      this.confirmed = this.current ?? this.confirmed
      this.pending = [value]
      this.draft = undefined
    }
    this.error = undefined
    this.start()
  }

  discard() {
    if (!this.error || this.composing) return this.latest
    this.confirmed = this.current ?? this.confirmed
    this.pending = []
    this.draft = undefined
    this.error = undefined
    this.notify()
    return this.confirmed.value
  }
}
