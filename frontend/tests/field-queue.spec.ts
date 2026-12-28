import { expect, test } from '@playwright/test'
import { FieldQueue } from '../src/revisions/work/fieldQueue'

test('a queued edit uses the exact returned version and a late ACK cannot end composition', async () => {
  const calls: [string, number][] = []
  const first = Promise.withResolvers<{ value: string; version: number }>()
  const queue = new FieldQueue<string>(
    '',
    7,
    async (value, version) => {
      calls.push([value, version])
      if (calls.length === 1) return first.promise
      return { value, version: 23 }
    },
    () => {},
  )
  queue.enqueue('a')
  queue.enqueue('ab')
  queue.beginComposition()
  expect(calls).toEqual([['a', 7]])
  first.resolve({ value: 'a', version: 12 })
  expect(await queue.flush()).toBe(false)
  expect(calls).toEqual([
    ['a', 7],
    ['ab', 12],
  ])
  expect(queue.phase).toBe('composing')
  queue.enqueue('ab中')
  queue.enqueue('ab中')
  expect(await queue.flush()).toBe(true)
  expect(calls).toEqual([
    ['a', 7],
    ['ab', 12],
    ['ab中', 23],
  ])
  expect(queue.latest).toBe('ab中')
})
