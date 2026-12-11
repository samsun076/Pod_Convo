import { expect, test } from 'vitest'
import { clock } from './format'

test('times read m:ss under an hour and h:mm:ss from an hour on', () => {
  expect(clock(0)).toBe('0:00')
  expect(clock(41.9)).toBe('0:41')
  expect(clock(18 * 60 + 40)).toBe('18:40')
  expect(clock(3600)).toBe('1:00:00')
  expect(clock(3 * 3600 + 31 * 60 + 5)).toBe('3:31:05')
})

test('a length under a minute reads "< 1 m", never "0 m"', async () => {
  const { length } = await import('./format')
  expect(length(42)).toBe('< 1 m')
  expect(length(0)).toBe('< 1 m')
  expect(length(90)).toBe('2 m')
  expect(length(3726)).toBe('1 h 02 m')
})
