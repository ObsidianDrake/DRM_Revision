import { diffArrays } from 'diff'

type Fragment = { text: string; changed: boolean }
export type Source = { value: string; line: number }
export type Version = { line: number; fragments: Fragment[] }
type Comparison = { old: Version; new: Version }

const context = 80
const omissionThreshold = context * 2 + 80

// Keep DRC identifiers, decimal values, operators and whitespace intact.
function tokens(text: string) {
  return text.match(/[0-9]+(?:\.[0-9]+)*|[A-Za-z_][A-Za-z_0-9]*|>=|<=|==|!=|\s+|./gu) ?? []
}

// Keep matching edges foldable when a fine-grained diff exceeds its budget.
function compareMiddle(before: Source, after: Source): Comparison {
  const a = before.value
  const b = after.value
  const limit = Math.min(a.length, b.length)
  let start = 0
  let tail = 0
  while (start < limit && a.codePointAt(start) === b.codePointAt(start)) start++
  while (tail < limit - start && a[a.length - tail - 1] === b[b.length - tail - 1]) tail++
  // A common suffix may start at a shared low surrogate.
  if (tail && /[\uDC00-\uDFFF]/.test(a[a.length - tail])) tail--
  function version({ line, value }: Source): Version {
    const end = value.length - tail
    const fragments = [
      { text: value.slice(0, start), changed: false },
      { text: value.slice(start, end), changed: true },
      { text: value.slice(end), changed: false },
    ]
    return { line, fragments: fragments.filter((part) => part.text.length > 0) }
  }
  return { old: version(before), new: version(after) }
}

export function compare(before: Source, after: Source): Comparison {
  const old: Version = { line: before.line, fragments: [] }
  const next: Version = { line: after.line, fragments: [] }
  // Bound the work on unrelated or extremely long descriptions.
  const changes =
    before.value.length + after.value.length <= 200_000
      ? diffArrays(tokens(before.value), tokens(after.value), { maxEditLength: 800, timeout: 80 })
      : undefined
  if (!changes) return compareMiddle(before, after)
  for (const part of changes) {
    const text = part.value.join('')
    if (!part.added) old.fragments.push({ text, changed: part.removed })
    if (!part.removed) next.fragments.push({ text, changed: part.added })
  }
  return { old, new: next }
}

export function collapsible(fragment: Fragment) {
  return (
    !fragment.changed &&
    fragment.text.length > omissionThreshold &&
    (fragment.text.length > omissionThreshold * 2 ||
      Array.from(fragment.text).length > omissionThreshold)
  )
}

export function shorten(text: string) {
  // Split by code point so a collapsed edge never contains half a surrogate pair.
  const start = Array.from(text.slice(0, context * 2))
  const end = Array.from(text.slice(-context * 2))
  return [start.slice(0, context).join(''), end.slice(-context).join('')]
}
