import { api } from './typed'

// Path and parameters are checked against the OpenAPI spec; the monitoring routes
// declare no response schemas yet, so the response types below are hand-written.

export interface HealthCheckResult {
  overall_status: string
  timestamp: string
  health_checks: {
    [key: string]: {
      status: string
      duration_ms: number
      error: string | null
      details: any
    }
  }
}

export interface PerformanceSummary {
  timestamp: string
  overall_health: string
  metrics: {
    system?: {
      cpu_percent: number
      memory_percent: number
      disk_percent: number
    }
    database?: {
      query_time_ms: number
      active_connections: number
      pool_size: number
    }
    cache?: {
      ping_time_ms: number
      used_memory_mb: number
      connected_clients: number
    }
  }
}

export interface Alert {
  type: string
  severity: string
  message: string
  threshold: number
  timestamp: string
  acknowledged: string
  [key: string]: any
}


export interface DashboardStats {
  agents: {
    total: number
    active: number
    inactive: number
  }
  tools: {
    total: number
    available: number
  }
  workflows: {
    total: number
    active: number
    completed: number
  }
}

export const getHealthStatus = (): Promise<HealthCheckResult> =>
  api.get('/api/v1/monitoring/health') as Promise<HealthCheckResult>

export const getPerformanceSummary = (): Promise<PerformanceSummary> =>
  api.get('/api/v1/monitoring/performance/summary') as Promise<PerformanceSummary>

export const getAlerts = (): Promise<{ alerts: Alert[], count: number }> =>
  api.get('/api/v1/monitoring/alerts') as Promise<{ alerts: Alert[], count: number }>

export const getDashboardStats = (): Promise<DashboardStats> =>
  api.get('/api/v1/monitoring/stats') as Promise<DashboardStats>

export const acknowledgeAlert = async (alertId: string): Promise<void> => {
  await api.post('/api/v1/monitoring/alerts/{alert_id}/acknowledge', { path: { alert_id: alertId } })
}

export const getMetricsHistory = async (metric: string, durationStr: string = '1h'): Promise<{ timestamp: number; value: number }[]> => {
  // Calculate start/end based on duration
  const end = Math.floor(Date.now() / 1000);
  let start = end - 3600; // Default 1h

  if (durationStr === '30m') start = end - 1800;
  if (durationStr === '6h') start = end - 21600;
  if (durationStr === '24h') start = end - 86400;

  return api.get('/api/v1/monitoring/metrics/history', {
    query: { metric, start, end, step: '30s' },
  }) as Promise<{ timestamp: number; value: number }[]>
}

