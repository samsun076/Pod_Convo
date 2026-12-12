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

test('the Chat lock says about when Chat opens while the Transcript is being made (spec §9)', async () => {
  const { chatOpens } = await import('./format')
  const hours = 3.5 * 3600 // the step estimates are for this long: 45 s audio, 2 min Transcript
  const at = (status: string, step: string | null, progress: number | null, steps_done: string[] = []) =>
    chatOpens({ status, step, progress, steps_done, duration: hours })
  expect(at('working', 'audio', 0)).toBe('Chat opens in about 3 min.')
  expect(at('working', 'transcript', 50, ['audio'])).toBe('Chat opens in about 1 min.')
  expect(at('working', 'transcript', 95, ['audio'])).toBe('Chat opens in about 10 s.')
  // In line or waiting, nobody knows when it starts
  expect(at('in_line', null, null)).toBe('Chat opens when the Transcript is done.')
  expect(at('waiting', 'transcript', null, ['audio'])).toBe('Chat opens when the Transcript is done.')
})
