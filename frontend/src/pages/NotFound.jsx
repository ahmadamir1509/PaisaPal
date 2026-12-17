import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <section className="card px-6 py-16 text-center">
      <p className="eyebrow">Error 404</p>
      <h1 className="mt-2 font-display text-3xl font-extrabold text-ink">Page not found</h1>
      <p className="mt-2 text-sm text-body">The page you are looking for does not exist.</p>
      <Link to="/" className="btn-primary mt-6">
        Go to dashboard
      </Link>
    </section>
  )
}
