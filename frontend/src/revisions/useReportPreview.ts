import { useMemo, useRef, useState } from 'react'
import { useLoad } from './data'

type Preview = { text: string; next_offset: number | null }
// JSON can escape each byte as six characters, plus the response envelope.
const maxResponseBytes = 6 * 64 * 1024 + 1024
const maxUnits = 16 * 1024
const maxLines = 512

// Split only the current server window. Preserve CRLF and UTF-16 surrogate pairs.
export function previewParts(text: string) {
  const parts: string[] = []
  let start = 0
  while (start < text.length) {
    let end = Math.min(start + maxUnits, text.length)
    if (end < text.length) {
      if (text[end - 1] === '\r' && text[end] === '\n') end--
      if (text.charCodeAt(end) >= 0xdc00 && text.charCodeAt(end) <= 0xdfff) end--
    }
    let lines = 0
    let lineEnd = start
    for (const match of text.slice(start, end).matchAll(/\r\n|[\r\n\u2028\u2029]/g)) {
      lineEnd = start + match.index! + match[0].length
      if (++lines === maxLines) break
    }
    if (lines === maxLines || (end < text.length && lineEnd - start >= maxUnits / 2)) {
      end = lineEnd
    }
    parts.push(text.slice(start, end))
    start = end
  }
  return parts
}

export function useReportPreview(path: string) {
  // Keep one byte offset per fetched window, never previous text or DOM nodes.
  const previous = useRef<number[]>([])
  const [{ offset, part, page }, go] = useState({ offset: 0, part: 0, page: 1 })
  const [retry, setRetry] = useState(0)
  const { data, error } = useLoad<Preview>(
    path + '/preview?offset=' + offset,
    retry,
    maxResponseBytes,
  )
  const parts = useMemo(() => previewParts(data?.text ?? ''), [data])
  const index = part < 0 ? parts.length - 1 : part
  const hasNext = index + 1 < parts.length || data?.next_offset != null

  function next() {
    if (index + 1 < parts.length) {
      go({ offset, part: index + 1, page: page + 1 })
    } else if (data?.next_offset != null) {
      previous.current.push(offset)
      go({ offset: data.next_offset, part: 0, page: page + 1 })
    }
  }

  function back() {
    if (index > 0) {
      go({ offset, part: index - 1, page: page - 1 })
    } else {
      const prior = previous.current.pop()
      if (prior != null) go({ offset: prior, part: -1, page: page - 1 })
    }
  }

  return {
    error,
    retry: () => setRetry(retry + 1),
    loading: !data && !error,
    text: parts[index] ?? '',
    page,
    next: hasNext ? next : undefined,
    back: page > 1 && (data || part === 0) ? back : undefined,
  }
}
