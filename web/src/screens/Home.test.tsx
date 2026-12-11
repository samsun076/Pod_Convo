import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { Home } from './Home'

test('Home shows the heading over the paste box', () => {
  render(<Home />)
  expect(
    screen.getByRole('heading', { name: 'What are we talking about tonight?' }),
  ).toBeInTheDocument()
  expect(screen.getByPlaceholderText('Paste a YouTube podcast link')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Add' })).toBeInTheDocument()
})
