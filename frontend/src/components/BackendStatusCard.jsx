import Icon from './Icon.jsx'
import useBackendHealth from '../hooks/useBackendHealth.js'

function StatusBadge({ status }) {
  const styles = {
    loading: 'bg-sage text-body',
    online: 'bg-positive-pale text-positive-deep',
    offline: 'bg-negative-pale text-negative-deep',
  }
  const dots = { loading: 'bg-mute animate-pulse', online: 'bg-positive', offline: 'bg-negative' }
  const labels = { loading: 'Checking…', online: 'Connected', offline: 'Offline' }
  return (
    <span className={`badge ${styles[status]}`} data-testid="backend-status">
      <span className={`h-2 w-2 rounded-full ${dots[status]}`} />
      {labels[status]}
    </span>
  )
}

function Row({ label, children }) {
  return (
    <div className="flex items-center justify-between gap-4 border-t border-sage py-3 text-sm">
      <dt className="text-body">{label}</dt>
      <dd className="text-right font-semibold text-ink">{children}</dd>
    </div>
  )
}

export default function BackendStatusCard() {
  const { status, data, error, refresh } = useBackendHealth()

  return (
    <section className="card" aria-labelledby="backend-status-title">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="eyebrow">System check</p>
          <h2 id="backend-status-title" className="mt-1 text-xl font-semibold text-ink">
            Backend connection
          </h2>
        </div>
        <StatusBadge status={status} />
      </div>

      {status === 'offline' && (
        <div className="mt-5 rounded-2xl bg-negative-pale p-4 text-sm text-negative-deep" role="alert">
          {error}
        </div>
      )}

      {data && (
        <dl className="mt-5">
          <Row label="Service">{data.app} v{data.version}</Row>
          <Row label="Environment">{data.environment}</Row>
          <Row label="Database">
            {data.database?.connected && data.database.missing_tables.length === 0 ? (
              <span className="text-positive-deep">
                SQLite · {data.database.tables} tables · schema v{data.database.schema_version}
              </span>
            ) : (
              <span className="text-negative-deep">Unavailable</span>
            )}
          </Row>
          <Row label="Round-trip time">{data.latencyMs} ms</Row>
          <Row label="Server time">{new Date(data.server_time).toLocaleString()}</Row>
          <Row label="Gemini API key">
            {data.gemini_configured ? (
              <span className="text-positive-deep">Configured on server</span>
            ) : (
              <span className="text-warning-deep">Not set (add it to backend/.env)</span>
            )}
          </Row>
        </dl>
      )}

      <button type="button" className="btn-outline mt-5 w-full" onClick={refresh} disabled={status === 'loading'}>
        <Icon name="refresh" className="h-4 w-4" />
        Test connection again
      </button>
    </section>
  )
}
