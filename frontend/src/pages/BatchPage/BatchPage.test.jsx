import { render, screen } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { http, HttpResponse } from 'msw'
import { expect, test } from 'vitest'
import { server } from '../../mocks/server.js'
import { BatchPage } from './BatchPage.jsx'

// The batch is read every 50 ms instead of 2 s, so the tests are fast
function showBatchPage(batchId = '000000000001') {
  render(
    <MemoryRouter initialEntries={[`/batch/${batchId}`]}>
      <Routes>
        <Route path="/batch/:batchId" element={<BatchPage pollMs={50} />} />
      </Routes>
    </MemoryRouter>,
  )
}

// The mock moves the batch forward at every poll, until one job fails
test('follows the batch until it is finished', async () => {
  showBatchPage()

  expect(
    await screen.findByText('Finished with errors', {}, { timeout: 3000 }),
  ).toBeInTheDocument()
  expect(screen.getByText(/2 of 3 done, 1 failed/)).toBeInTheDocument()
  expect(screen.getByText('Tracking failed')).toBeInTheDocument()
  expect(
    screen.getAllByRole('link', { name: 'Open results' })[0],
  ).toHaveAttribute('href', '/risultati/000000000001')
  expect(sessionStorage.getItem('lastBatchId')).toBe('000000000001')
})

test('says when the batch does not exist', async () => {
  server.use(
    http.get('/api/jobs/batch/:batchId', () =>
      HttpResponse.json({ detail: 'Batch not found' }, { status: 404 }),
    ),
  )
  showBatchPage('ffffffffffff')

  expect(await screen.findByRole('alert')).toHaveTextContent('Batch not found.')
})
