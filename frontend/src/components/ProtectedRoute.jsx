import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { homeFor, useAuth } from '../context/AuthContext.jsx'
import Spinner from './Spinner.jsx'

/** Renders child routes only for logged-in users; otherwise redirects to /login. */
export default function ProtectedRoute() {
  const { status } = useAuth()
  const location = useLocation()

  if (status === 'checking') {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner label="Restoring your session…" />
      </div>
    )
  }
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  return <Outlet />
}

/** For /admin. This only hides the pages; the backend refuses every admin request from other accounts. */
export function AdminRoute() {
  const { user } = useAuth()
  return user?.role === 'admin' ? <Outlet /> : <Navigate to="/" replace />
}

/** For /login and /register: logged-in users go straight to the app. */
export function GuestRoute() {
  const { status, user } = useAuth()
  const location = useLocation()
  if (status === 'authenticated') return <Navigate to={homeFor(user, location.state?.from)} replace />
  return <Outlet />
}
