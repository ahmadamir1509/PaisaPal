import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import BackendStatusCard from '../components/BackendStatusCard.jsx'
import * as healthService from '../services/healthService.js'

afterEach(() => vi.restoreAllMocks())

describe('BackendStatusCard', () => {
  it('shows Connected when the backend answers', async () => {
    vi.spyOn(healthService, 'fetchHealth').mockResolvedValue({
      status: 'ok',
      app: 'PaisaPal API',
      version: '0.1.0',
      environment: 'test',
      server_time: '2026-12-17T10:00:00Z',
      gemini_configured: false,
      database: { connected: true, schema_version: 1, tables: 8, expected_tables: 8, missing_tables: [] },
      latencyMs: 12,
    })
    render(<BackendStatusCard />)
    expect(await screen.findByText('Connected')).toBeInTheDocument()
    expect(screen.getByText('PaisaPal API v0.1.0')).toBeInTheDocument()
    expect(screen.getByText(/SQLite · 8 tables · schema v1/)).toBeInTheDocument()
  })

  it('shows a clear error when the backend is unreachable', async () => {
    vi.spyOn(healthService, 'fetchHealth').mockRejectedValue(new Error('Network Error'))
    render(<BackendStatusCard />)
    expect(await screen.findByText('Offline')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Cannot reach the PaisaPal backend')
  })
})
