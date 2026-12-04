import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { describe, it, expect, beforeEach } from 'vitest'
import { setToken } from '../../api/client/client.js'
import { server } from '../../mocks/server.js'
import { Header } from './Header.jsx'

function renderHeader(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Header>
        <span>Backend: ok</span>
      </Header>
      <Routes>
        <Route path="/login" element={<p>login page</p>} />
        <Route path="/processing" element={<p>processing page</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Header', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('when logged in it shows the user name and "Log out"', async () => {
    setToken('abc')
    renderHeader('/processing')

    // il nome arriva dal mock MSW di /api/auth/me
    expect(await screen.findByText('operator')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /log out/i })).toBeInTheDocument()
  })

  it('Without a token, it shows neither the name nor "Log out"', () => {
    renderHeader('/login')

    expect(
      screen.queryByRole('button', { name: /log out/i }),
    ).not.toBeInTheDocument()
    expect(screen.queryByText('operator')).not.toBeInTheDocument()
  })

  it('always show content passed as children', () => {
    renderHeader('/login')

    expect(screen.getByText('Backend: ok')).toBeInTheDocument()
  })

  it('if /api/auth/me fails it shows "Log out" without a name', async () => {
    server.use(
      http.get('/api/auth/me', () => HttpResponse.json({}, { status: 401 })),
    )
    setToken('abc')
    renderHeader('/processing')

    expect(
      await screen.findByRole('button', { name: /log out/i }),
    ).toBeInTheDocument()
    expect(screen.queryByText('operator')).not.toBeInTheDocument()
  })

  it('pressing «Log out» takes you to the login and hides your name and button', async () => {
    setToken('abc')
    const user = userEvent.setup()
    renderHeader('/processing')

    await screen.findByText('operator')
    await user.click(screen.getByRole('button', { name: /log out/i }))

    expect(screen.getByText('login page')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /log out/i }),
    ).not.toBeInTheDocument()
    expect(screen.queryByText('operator')).not.toBeInTheDocument()
  })
})
