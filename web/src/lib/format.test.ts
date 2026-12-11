import { expect, test } from 'vitest'
import { clock } from './format'

test('times read m:ss under an hour and h:mm:ss from an hour on', () => {
  expect(clock(0)).toBe('0:00')
  expect(clock(41.9)).toBe('0:41')
  expect(clock(18 * 60 + 40)).toBe('18:40')
  expect(clock(3600)).toBe('1:00:00')
  expect(clock(3 * 3600 + 31 * 60 + 5)).toBe('3:31:05')
})
