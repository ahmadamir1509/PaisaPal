import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import Sidebar from '../components/Sidebar.jsx'
import Logo from '../components/Logo.jsx'
import Icon from '../components/Icon.jsx'
import { PaletteButton } from '../components/PaletteDock.jsx'
import PendingApprovals from '../components/PendingApprovals.jsx'

export default function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false)
  const [pageKey, setPageKey] = useState(0) // bumping it reloads the page after a decision made in the banner

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className="hidden w-68 shrink-0 lg:block">
        <div className="sticky top-0 h-screen p-4">
          <div className="h-full overflow-hidden rounded-card neu">
            <Sidebar />
          </div>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-20 flex items-center justify-between bg-canvas px-4 py-3 shadow-[0_4px_12px_var(--neu-lo)] lg:hidden">
        <Logo />
        <PaletteButton label={false} className="ml-auto mr-2 p-2.5" />
        <button
          type="button"
          className="rounded-full p-2 hover:bg-sage"
          onClick={() => setMenuOpen(true)}
          aria-label="Open menu"
        >
          <Icon name="menu" className="h-6 w-6" />
        </button>
      </header>

      {/* Mobile drawer */}
      {menuOpen && (
        <div className="fixed inset-0 z-30 lg:hidden">
          <div className="absolute inset-0 bg-black/45" onClick={() => setMenuOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72">
            <button
              type="button"
              className="absolute right-3 top-6 z-10 rounded-full p-2 hover:bg-sage"
              onClick={() => setMenuOpen(false)}
              aria-label="Close menu"
            >
              <Icon name="close" />
            </button>
            <Sidebar onNavigate={() => setMenuOpen(false)} />
          </div>
        </div>
      )}

      <main className="min-w-0 flex-1 px-4 py-6 sm:px-8 lg:px-8 lg:py-10">
        <div className="mx-auto max-w-6xl">
          <PendingApprovals onDecided={() => setPageKey((k) => k + 1)} />
          <Outlet key={pageKey} />
        </div>
      </main>
    </div>
  )
}
