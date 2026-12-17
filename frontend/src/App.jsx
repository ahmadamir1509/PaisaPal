import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router-dom'
import AppLayout from './layouts/AppLayout.jsx'
import ProtectedRoute, { AdminRoute, GuestRoute } from './components/ProtectedRoute.jsx'
import Expenses from './pages/Expenses.jsx'
import Budgets from './pages/Budgets.jsx'
import Goals from './pages/Goals.jsx'
import Recurring from './pages/Recurring.jsx'
import Memory from './pages/Memory.jsx'
import Assistant from './pages/Assistant.jsx'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import ForgotPassword from './pages/ForgotPassword.jsx'
import NotFound from './pages/NotFound.jsx'
import PaletteDock from './components/PaletteDock.jsx'
import Spinner from './components/Spinner.jsx'
import { NAV_ITEMS } from './utils/navigation.js'

// The two chart pages load Recharts, so they are downloaded only when opened.
const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const Admin = lazy(() => import('./pages/Admin.jsx'))
const AdminUser = lazy(() => import('./pages/AdminUser.jsx'))
const Reports = lazy(() => import('./pages/Reports.jsx'))

// Every page in the sidebar, by path.
const PAGES = {
  '/': Dashboard,
  '/assistant': Assistant,
  '/expenses': Expenses,
  '/budgets': Budgets,
  '/goals': Goals,
  '/recurring': Recurring,
  '/reports': Reports,
  '/memory': Memory,
}

export default function App() {
  return (
    <>
      <Routes>
      <Route element={<GuestRoute />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          {NAV_ITEMS.map((item) => {
            const Page = PAGES[item.path]
            const element = (
              <Suspense fallback={<Spinner label="Loading…" />}>
                <Page />
              </Suspense>
            )
            return item.path === '/' ? (
              <Route key="/" index element={element} />
            ) : (
              <Route key={item.path} path={item.path} element={element} />
            )
          })}
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<Suspense fallback={<Spinner label="Loading…" />}><Admin /></Suspense>} />
            <Route path="/admin/users/:id" element={<Suspense fallback={<Spinner label="Loading…" />}><AdminUser /></Suspense>} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
      </Routes>
      <PaletteDock />
    </>
  )
}
