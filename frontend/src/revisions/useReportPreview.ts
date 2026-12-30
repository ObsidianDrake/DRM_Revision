import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api } from '../api'
import {
  lineHeight,
  maxScroll,
  padding,
  positionFor,
  PreviewLayout,
  scrollToY,
} from './previewLayout'

type WindowData = {
  rows: string[]
  first_row: number
  first_line: number
  total_rows: number
  total_lines: number
}
type Row = { text: string; line: number }
type Batch = { first: number; last: number; rows: Row[]; total: number; lines: number }

// A JSON escape can expand a byte sixfold. Allow for the row delimiters and metadata.
const maxResponseBytes = 6 * 64 * 1024 + 3 * 2048 + 1024
const blank = { row: 1, within: 0, bottom: false }
const buffer = 16

export function unpack(data: WindowData): Batch {
  let line = data.first_line
  const rows = data.rows.map((text) => {
    const row = { text, line }
    if (/[\r\n\u2028\u2029]$/.test(text)) line++
    return row
  })
  return {
    first: data.first_row,
    last: data.first_row + rows.length - 1,
    rows,
    total: data.total_rows,
    lines: data.total_lines,
  }
}

function covering(pages: Batch[], row: number) {
  return pages.find((p) => row >= p.first && row <= p.last)
}

function needed(pages: Batch[], first: number, last: number) {
  const page = covering(pages, first)
  if (!page) return first
  // Request adjacent batches by their exact boundary. Repeated scroll events reuse the request.
  let next = page.last + 1
  while (next <= Math.min(page.total, last + buffer)) {
    const after = covering(pages, next)
    if (!after) return next
    next = after.last + 1
  }
  if (page.first > 1 && first - page.first < buffer && !covering(pages, page.first - 1))
    return page.first - 1
}

function retain(pages: Batch[], incoming: Batch, first: number, last: number) {
  const others = pages.filter((p) => p.first !== incoming.first)
  // Normally three batches. A very tall viewport may itself span more than three.
  const distance = (p: Batch) => Math.max(0, first - p.last, p.first - last)
  others.sort((a, b) => distance(a) - distance(b))
  return [incoming, ...others.filter((p, i) => i < 2 || distance(p) <= buffer)]
}

function useViewport(total: number, pages: Batch[], wrap: boolean) {
  const viewport = useRef<HTMLPreElement>(null)
  const [layout, setLayout] = useState(() => new PreviewLayout())
  const [anchor, setAnchor] = useState(blank)
  const [height, setHeight] = useState(0)
  const sizing = useRef({ width: 0, wrap })
  const [width, setWidth] = useState(0)
  const [minWidth, setMinWidth] = useState(0)

  const limit = Math.max(0, layout.top(total + 1) - height)
  const start = layout.top(anchor.row)
  const within = Math.min(anchor.within, layout.top(anchor.row + 1) - start - 1)
  const y = anchor.bottom ? limit : Math.min(limit, start + within)
  const top = positionFor(y, limit)
  const first = layout.at(y, total)
  const last = layout.at(y + Math.max(0, height - 1), total)
  const from = layout.at(y - buffer * lineHeight, total)
  const to = layout.at(y + height + buffer * lineHeight - 1, total)

  const ready = total > 0
  useLayoutEffect(() => {
    const node = viewport.current
    if (!ready || !node) return
    const size = () => {
      setHeight(Math.max(1, node.clientHeight - padding * 2))
      setWidth(node.clientWidth)
    }
    size()
    const observer = new ResizeObserver(size)
    observer.observe(node)
    return () => observer.disconnect()
  }, [ready])

  useLayoutEffect(() => {
    const node = viewport.current
    if (!node || !height) return
    const reset = sizing.current.width !== width || sizing.current.wrap !== wrap
    sizing.current = { width, wrap }
    const rows = [...node.querySelectorAll<HTMLElement>('[data-row]')].map((el) => ({
      row: Number(el.dataset.row),
      extra: el.offsetHeight - lineHeight,
    }))
    setLayout((prev) => prev.measure(rows, reset))
    if (!wrap) {
      const measured = node.querySelector<HTMLElement>('.preview-rows')!.scrollWidth
      setMinWidth((old) => Math.max(reset ? 0 : old, measured))
    } else setMinWidth(0)
  }, [pages, wrap, width, height, from, to])

  // Keep the same source row and intra-row position after measurements above it change.
  useLayoutEffect(() => {
    const node = viewport.current
    if (node && height && Math.abs(node.scrollTop - top) >= 1) node.scrollTop = top
  }, [top, height, layout, anchor])

  function onScroll() {
    const node = viewport.current!
    if (Math.abs(node.scrollTop - top) < 1) return false
    const next = scrollToY(node.scrollTop, y, limit)
    const row = layout.at(next, total)
    setAnchor({ row, within: next - layout.top(row), bottom: next === limit && limit > 0 })
    return true
  }

  function jump(row: number, bottom = false) {
    setAnchor({ row, within: 0, bottom })
    viewport.current?.focus({ preventScroll: true })
  }

  return {
    viewport,
    onScroll,
    first,
    last,
    from,
    to,
    jump,
    rail: { height: Math.min(limit, maxScroll) + height, minWidth: wrap ? 0 : minWidth },
    offset: top + layout.top(from) - y,
  }
}

export function useReportPreview(path: string, wrap: boolean) {
  const [pages, setPages] = useState<Batch[]>([])
  const [seek, setSeek] = useState<number>()
  const [selected, setSelected] = useState<number>()
  const [failure, setFailure] = useState<{ key: string; message: string }>()
  const [retry, setRetry] = useState(0)
  const total = pages[0]?.total ?? 0
  const lines = pages[0]?.lines ?? 0
  const view = useViewport(total, pages, wrap)
  const row = needed(pages, view.first, view.last)
  const key = seek != null ? 'line=' + seek : row ? 'row=' + row : ''
  const delay = total && seek == null && !covering(pages, view.first) ? 35 : 0
  const current = useRef(view)
  useLayoutEffect(() => {
    current.current = view
  })

  useEffect(() => {
    if (!key) return
    const request = new AbortController()
    const read = async () => {
      try {
        const page = unpack(
          await api<WindowData>('v1/' + path + '/preview?' + key, {
            signal: request.signal,
            maxResponseBytes,
          }),
        )
        if (request.signal.aborted) return
        const { first, last, jump } = current.current
        if (seek != null) {
          const at = page.rows.findIndex((r) => r.line === seek)
          if (at < 0) throw new Error('找不到指定行號')
          jump(page.first + at)
          setSelected(seek)
          setSeek(undefined)
        }
        setPages((prev) => retain(prev, page, first, last))
        setFailure(undefined)
      } catch (error) {
        if (!request.signal.aborted) setFailure({ key, message: (error as Error).message })
      }
    }
    // Coalesce transient destinations during a fast scrollbar drag.
    const timer = setTimeout(read, delay)
    return () => {
      clearTimeout(timer)
      request.abort()
    }
  }, [key, path, retry, seek, delay])

  function getRow(index: number) {
    const page = covering(pages, index)
    return page?.rows[index - page.first]
  }
  return {
    ...view,
    onScroll: () => {
      if (view.onScroll() && seek != null) setSeek(undefined)
    },
    lines,
    toEdge: (end: boolean) => {
      setSeek(undefined)
      view.jump(end ? total : 1, end)
    },
    selected,
    getRow,
    seek: (line: number) => {
      setSeek(line)
      setRetry((n) => n + 1)
      setFailure(undefined)
    },
    retry: () => {
      setFailure(undefined)
      setRetry((n) => n + 1)
    },
    error: failure?.key === key ? failure.message : undefined,
    loading: seek != null || !getRow(view.first) || !getRow(view.last),
  }
}
