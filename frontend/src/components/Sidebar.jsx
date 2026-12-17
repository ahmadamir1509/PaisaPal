import { NavLink } from 'react-router-dom'
import Icon from './Icon.jsx'
import Logo from './Logo.jsx'
import { PaletteButton } from './PaletteDock.jsx'
import { ADMIN_ITEM, NAV_ITEMS } from '../utils/navigation.js'
import { useAuth } from '../context/AuthContext.jsx'

export default function Sidebar({ onNavigate }) {
  const { user, logout } = useAuth()
  return (
    <div className="flex h-full flex-col overflow-y-auto bg-canvas px-4 py-6">
      <div className="px-2">
        <Logo />
      </div>

      <nav className="mt-8 flex flex-1 flex-col gap-1" aria-label="Main">
        {(user?.role === 'admin' ? [ADMIN_ITEM, ...NAV_ITEMS] : NAV_ITEMS).map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === '/'}
            onClick={onNavigate}
            className={({ isActive }) =>
              `relative flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-semibold transition-[box-shadow,color] ${
                isActive ? 'neu-inset-sm text-ink' : 'text-body hover:neu-sm hover:text-ink'
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute inset-y-3.5 left-1.5 w-1 rounded-full bg-accent" aria-hidden="true" />
                )}
                <Icon name={item.icon} />
                {item.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <PaletteButton className="mt-4 w-full py-2.5" />

      <div className="flex items-center gap-3 mt-4 rounded-2xl p-3 neu-inset-sm">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brand font-semibold text-on-brand">
          {user?.full_name?.[0]?.toUpperCase() ?? '?'}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-ink">{user?.full_name}</p>
          <p className="truncate text-xs text-body">{user?.email}</p>
        </div>
        <button type="button" className="btn-ghost shrink-0 px-2" onClick={logout} aria-label="Log out" title="Log out">
          <Icon name="logout" className="h-5 w-5" />
        </button>
      </div>
    </div>
  )
}
