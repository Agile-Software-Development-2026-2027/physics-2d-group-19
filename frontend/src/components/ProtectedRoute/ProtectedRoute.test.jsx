import { render, screen } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { describe, it, expect, beforeEach } from 'vitest'
import { ProtectedRoute } from './ProtectedRoute.jsx'

describe('ProtectedRoute', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('redirect to /login if token is not present', () => {
    render(
      <MemoryRouter initialEntries={['/processing']}>
        <Routes>
          <Route path="/login" element={<div>Pagina di Login</div>} />
          <Route
            path="/processing"
            element={
              <ProtectedRoute>
                <div>Contenuto Protetto</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByText('Login Page')).toBeInTheDocument()
    expect(screen.queryByText('Protected Content')).not.toBeInTheDocument()
  })

  it('show protected content if token is present', () => {
    sessionStorage.setItem('token', 'fake-jwt-token')

    render(
      <MemoryRouter initialEntries={['/processing']}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route
            path="/processing"
            element={
              <ProtectedRoute>
                <div>Protected Content</div>
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByText('Protected Content')).toBeInTheDocument()
  })
})
