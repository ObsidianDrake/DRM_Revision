import { expect, test } from '@playwright/test'
import { compare, collapsible, shorten } from '../src/diff/comparison'

test('very long originals keep common edges foldable and Unicode characters intact', () => {
  const edge = '𠮷'.repeat(30_000)
  const before = { line: 2, value: edge + '𠀀' + edge }
  const after = { line: 3, value: edge + '𡀀' + edge }
  const result = compare(before, after)
  for (const [side, source] of [
    [result.old, before],
    [result.new, after],
  ] as const) {
    expect(side.fragments.map((f) => f.text).join('') === source.value).toBe(true)
    expect(side.fragments.map(collapsible)).toEqual([true, false, true])
    expect(Array.from(side.fragments[1].text)).toHaveLength(1)
    expect(shorten(side.fragments[0].text)).toEqual(['𠮷'.repeat(80), '𠮷'.repeat(80)])
  }
})

test('unchanged text, insertion and removal highlight only the affected side', () => {
  const base = { line: 3, value: 'A  B' }
  const inserted = { line: 4, value: 'A  B [X]' }
  const changes = (side: ReturnType<typeof compare>['old']) =>
    side.fragments
      .filter((p) => p.changed)
      .map((p) => p.text)
      .join('')
  const added = compare(base, inserted)
  const removed = compare(inserted, base)
  expect(changes(added.old)).toBe('')
  expect(changes(added.new)).toBe(' [X]')
  expect(changes(removed.old)).toBe(' [X]')
  expect(changes(removed.new)).toBe('')
  expect(changes(compare(base, base).new)).toBe('')
})
