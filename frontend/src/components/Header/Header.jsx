import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { getMe, getToken } from '../../api/client/client.js'
import { LogoutButton } from '../LogoutButton/LogoutButton.jsx'
import { StorageSettingsModal } from './StorageSettingsModal.jsx'

const NAV_ITEMS = [
  { to: '/processing', label: 'Analyse', icon: 'fas fa-wave-square' },
  { to: '/experiment', label: 'Experiments', icon: 'fas fa-flask' },
]

export function Header({ children, backendStatus }) {
  const location = useLocation()
  const isLoggedIn = Boolean(getToken())
  const [username, setUsername] = useState(null)
  const [settingsOpen, setSettingsOpen] = useState(false)

  useEffect(() => {
    if (!isLoggedIn) {
      return
    }
    getMe()
      .then((data) => setUsername(data.username))
      .catch(() => setUsername(null))
  }, [isLoggedIn, location.pathname])

  const isBackendOk = backendStatus === 'ok'

  return (
    <header
      className={`w-full bg-surface border-b border-border shadow-xs sticky top-0 z-50 relative ${
        isLoggedIn ? 'mb-14 sm:mb-16' : 'mb-6 sm:mb-10'
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 py-3 sm:px-6 sm:py-4 lg:py-6 flex flex-wrap lg:flex-nowrap items-center justify-between gap-y-2.5 relative">
        {/* Titolo */}
        <div className="w-full text-center order-first pb-2 border-b border-border/50 lg:border-none lg:pb-0 lg:w-auto lg:order-none lg:absolute lg:left-1/2 lg:-translate-x-1/2">
          <h1 className="font-faster text-text leading-none">
            <span className="font-sponge text-black text-3xl sm:text-4xl lg:text-5xl">
              Mov
            </span>
            <span className="text-alga font-sponge text-2xl sm:text-3xl lg:text-4xl">
              chlamydomonas
            </span>
          </h1>
        </div>

        {/* Angolo Sinistro: Stato Backend */}
        <div className="flex items-center gap-2 text-[11px] sm:text-xs font-medium text-text-muted bg-bg border border-border px-2.5 py-1 sm:px-3 sm:py-1.5 rounded-full shadow-2xs max-w-[170px] sm:max-w-none">
          <span
            className={`w-2 h-2 sm:w-2.5 sm:h-2.5 shrink-0 rounded-full transition-colors duration-300 ${
              isBackendOk
                ? 'bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.6)]'
                : 'bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.6)]'
            }`}
          />
          <span className="truncate">{children}</span>
        </div>

        {/* Angolo Destro: Username, Settings e Logout */}
        <div className="flex items-center gap-2 sm:gap-3 ml-auto lg:ml-0">
          {isLoggedIn && (
            <>
              {username && (
                <span className="inline-flex items-center gap-1.5 sm:gap-2 text-[11px] sm:text-xs font-semibold text-text border border-border px-2.5 py-1 sm:px-3 sm:py-1.5 rounded-full shadow-2xs">
                  <i className="fa-regular fa-user text-alga" />
                  <span className="max-w-[90px] sm:max-w-none truncate">
                    {username}
                  </span>
                </span>
              )}
              <button
                type="button"
                onClick={() => setSettingsOpen(true)}
                className="inline-flex items-center gap-2 border border-border rounded-full px-3 py-1.5 text-xs sm:text-sm font-semibold bg-bg text-text hover:bg-surface transition-colors cursor-pointer"
              >
                <i className="fas fa-cog text-text-muted" aria-hidden="true" />
                <span>Settings</span>
              </button>
              <LogoutButton />
            </>
          )}
        </div>
      </div>

      {/* GOCCIA DI NAVIGAZIONE SOSPESA AL CENTRO SOTTO L'HEADER */}
      {isLoggedIn && (
        <nav
          aria-label="Main sections"
          className="absolute left-1/2 -translate-x-1/2 top-full -mt-px z-40"
        >
          <div className="relative bg-surface border-x border-b border-border rounded-b-[26px] px-2.5 pb-2 pt-1 shadow-md">
            {/* Raccordo liquido sinistro */}
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              className="w-4 h-4 -left-4 top-0 absolute text-surface fill-current pointer-events-none"
            >
              <path d="M0 0 H16 V16 C16 7.163 8.837 0 0 0 Z" />
            </svg>
            {/* Raccordo liquido destro */}
            <svg
              aria-hidden="true"
              viewBox="0 0 16 16"
              className="w-4 h-4 -right-4 top-0 absolute text-surface fill-current pointer-events-none"
            >
              <path d="M16 0 H0 V16 C0 7.163 7.163 0 16 0 Z" />
            </svg>

            {/* Selettore a pillola come in ProcessingPage */}
            <div className="inline-flex items-center p-1 bg-bg border border-border rounded-full gap-1">
              {NAV_ITEMS.map(({ to, label, icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full text-xs sm:text-sm transition-all duration-200 ${
                      isActive
                        ? 'bg-surface text-alga shadow-xs font-semibold border border-border/60'
                        : 'text-text-muted hover:text-text font-medium border border-transparent'
                    }`
                  }
                >
                  <i className={`${icon} text-xs`} aria-hidden="true" />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          </div>
        </nav>
      )}

      <StorageSettingsModal
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
      />
    </header>
  )
}