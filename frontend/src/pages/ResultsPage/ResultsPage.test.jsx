import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { expect, test } from 'vitest'
import { ResultsPage } from './ResultsPage.jsx'

function showResultsPage() {
  render(
    <MemoryRouter initialEntries={['/risultati/abc123def456']}>
      <Routes>
        <Route path="/risultati/:jobId" element={<ResultsPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

test('shows the experiment and its physical values in the header', async () => {
  showResultsPage()

  expect(
    await screen.findByRole('heading', { name: 'Experiment 49' }),
  ).toBeInTheDocument()
  expect(screen.getByText('180 µW')).toBeInTheDocument()
  expect(screen.getByText('illumination14.tiff')).toBeInTheDocument()
})

test('lists the CSV files with readable names', async () => {
  showResultsPage()

  expect(await screen.findByRole('button', { name: 'Flux' })).toHaveAttribute(
    'title',
    'Download flux.csv',
  )
})

test('the arrows move to the next and previous plot', async () => {
  const user = userEvent.setup()
  showResultsPage()

  const select = await screen.findByLabelText('Plot')
  const first = select.value
  expect(screen.getByText(/^1 \//)).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Next plot' }))
  expect(select.value).not.toBe(first)
  expect(screen.getByText(/^2 \//)).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: 'Previous plot' }))
  expect(select.value).toBe(first)
})
