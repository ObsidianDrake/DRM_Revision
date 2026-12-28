import type { ApiError } from '../../api'

type Result<T> = { value: T; version: number }
export type Phase = 'composing' | 'saving' | 'failed' | 'conflict'

// A field has one writer. Only a successful response advances the version, and
// the head stays in the queue until that response arrives, including on failure.
export class FieldQueue<T> {
  private pending: T[] = []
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
  }

  get latest(): T {
    return this.pending.length ? this.pending[this.pending.length - 1] : this.confirmed.value
  }

  beginComposition() {
    this.composing = true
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
    while (this.running) await this.running
    return !this.phase
  }

  retry() {
    if (!this.error || this.composing) return
    // Rebasing after a conflict requires an explicit choice. Only the draft
    // the user compared is authorized, never the superseded intermediate edits.
    if (this.current) {
      const draft = this.latest
      this.confirmed = this.current
      this.pending = [draft]
    } else if (this.error.data.code === 'invalid_input') {
      this.pending = [this.latest]
    }
    this.error = undefined
    this.start()
  }

  discard() {
    if (!this.error || this.composing) return this.latest
    this.confirmed = this.current ?? this.confirmed
    this.pending = []
    this.error = undefined
    this.notify()
    return this.confirmed.value
  }
}
