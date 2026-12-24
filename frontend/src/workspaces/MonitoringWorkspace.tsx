import React from 'react';
import {
  Box,
  Typography,
  Card,
  CardContent,
  Grid,
  LinearProgress,
  Chip,
  CircularProgress,
  useTheme,
  Alert,
  IconButton,
  Tooltip,
} from '@mui/material';
import {
  Speed as PerformanceIcon,
  Memory as MemoryIcon,
  Storage as StorageIcon,
  CheckCircle as HealthyIcon,
  Warning as WarningIcon,
  Refresh as RefreshIcon,
  Dns as DatabaseIcon,
  Cached as CacheIcon,
  Language as NetworkIcon,
  SmartToy as RobotIcon,
} from '@mui/icons-material';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  getHealthStatus,
  getAlerts,
  getDashboardStats,
  getMetricsHistory,
  Alert as AlertType,
} from '../api/monitoring';
import MetricChart from '../components/charts/MetricChart';
import { errorMessage } from '../utils/errors';
import { alertColor, dismiss, type DismissedAlerts, visibleAlerts } from '../utils/monitoringAlerts';

const POLLING_INTERVAL = 30000; // 30 seconds

// --- Helper Components ---

const StatusChip = ({ status }: { status: string }) => {
  const theme = useTheme();
  let color = theme.palette.text.secondary;
  let bgcolor = theme.palette.action.disabledBackground;

  const normalizedStatus = status.toLowerCase();

  if (normalizedStatus === 'healthy' || normalizedStatus === 'good' || normalizedStatus === 'up') {
    color = theme.palette.success.main;
    bgcolor = theme.palette.success.light + '20'; // Transparent background
  } else if (normalizedStatus === 'degraded' || normalizedStatus === 'warning') {
    color = theme.palette.warning.main;
    bgcolor = theme.palette.warning.light + '20';
  } else if (normalizedStatus === 'unhealthy' || normalizedStatus === 'error' || normalizedStatus === 'down' || normalizedStatus === 'critical') {
    color = theme.palette.error.main;
    bgcolor = theme.palette.error.light + '20';
  }

  return (
    <Chip
      label={status.toUpperCase()}
      size="small"
      sx={{
        color: color,
        bgcolor: bgcolor,
        fontWeight: 'bold',
        fontSize: '0.7rem',
        height: 20,
      }}
    />
  );
};

const ResourceCard = ({
  title,
  value,
  unit,
  icon: Icon,
  color,
}: {
  title: string;
  /** Undefined when it could not be read. */
  value?: number;
  /** '%' draws a bar; a plain count has none. */
  unit: string;
  icon: any;
  color: string;
}) => {
  const theme = useTheme();

  return (
    <Card sx={{ height: '100%', position: 'relative', overflow: 'visible' }}>
      <CardContent>
        <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', mb: 2 }}>
          <Box>
            <Typography variant="overline" color="text.secondary">
              {title}
            </Typography>
            <Typography variant="h4" sx={{ fontWeight: 'bold', my: 0.5 }}>
              {value === undefined ? '-' : unit === '%' ? value.toFixed(1) : value}
              <Typography component="span" variant="body2" color="text.secondary" sx={{ ml: 0.5 }}>
                {unit}
              </Typography>
            </Typography>
          </Box>
          <Box
            sx={{
              p: 1,
              borderRadius: 2,
              bgcolor: `${color}20`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Icon sx={{ color: color }} />
          </Box>
        </Box>
        {unit === '%' && <LinearProgress
          variant="determinate"
          value={Math.min(value ?? 0, 100)} // Ensure we don't exceed 100 for visual
          sx={{
            height: 6,
            borderRadius: 3,
            bgcolor: theme.palette.action.hover,
            '& .MuiLinearProgress-bar': {
              bgcolor: color,
            },
          }}
        />}
      </CardContent>
    </Card>
  );
};

const MonitoringWorkspace: React.FC = () => {
  const theme = useTheme();
  const queryClient = useQueryClient();

  // --- Data Fetching ---

  const { data: health, isLoading: healthLoading, error: healthError } = useQuery({
    queryKey: ['health-status'],
    queryFn: getHealthStatus,
    refetchInterval: POLLING_INTERVAL,
  });

  const { data: alertsData } = useQuery({
    queryKey: ['active-alerts'],
    queryFn: getAlerts,
    refetchInterval: POLLING_INTERVAL,
  });

  const { data: dashboardStats } = useQuery({
    queryKey: ['dashboard-stats'],
    queryFn: getDashboardStats,
    refetchInterval: POLLING_INTERVAL,
  });

  // History Metrics
  const { data: cpuHistory, isLoading: cpuHistoryLoading } = useQuery({
    queryKey: ['metrics-history', 'cpu_usage'],
    queryFn: () => getMetricsHistory('cpu_usage'),
    refetchInterval: 60000,
  });
  const { data: memHistory, isLoading: memHistoryLoading } = useQuery({
    queryKey: ['metrics-history', 'memory_usage'],
    queryFn: () => getMetricsHistory('memory_usage'),
    refetchInterval: 60000,
  });
  const { data: agentsHistory, isLoading: agentsHistoryLoading } = useQuery({
    queryKey: ['metrics-history', 'active_agents'],
    queryFn: () => getMetricsHistory('active_agents'),
    refetchInterval: 60000,
  });

  const redisMemory = health?.health_checks?.redis?.details?.used_memory_mb;
  const systemResources = health?.health_checks?.system_resources?.details || {};

  // --- Alert Management ---
  const [dismissedAlerts, setDismissedAlerts] = React.useState<DismissedAlerts>({});
  const { shown: shownAlerts, hidden: hiddenAlerts } = React.useMemo(
    () => visibleAlerts(alertsData?.alerts ?? [], dismissedAlerts),
    [alertsData, dismissedAlerts],
  );

  // Auto-dismiss alerts after 60 seconds
  React.useEffect(() => {
    if (shownAlerts.length === 0) return;
    const timer = setTimeout(() => setDismissedAlerts(prev => dismiss(prev, shownAlerts)), 60000);
    return () => clearTimeout(timer);
  }, [shownAlerts]);

  const refreshAll = () => {
    ['health-status', 'active-alerts', 'dashboard-stats', 'metrics-history'].forEach(
      key => queryClient.invalidateQueries({ queryKey: [key] }),
    );
  };

  // --- Derived State ---

  const metrics = [
    {
      title: 'CPU Usage',
      value: systemResources.cpu_percent,
      unit: '%',
      icon: PerformanceIcon,
      color: theme.palette.info.main,
    },
    {
      title: 'Memory Usage',
      value: systemResources.memory_percent,
      unit: '%',
      icon: MemoryIcon,
      color: theme.palette.secondary.main,
    },
    {
      title: 'Disk Usage',
      value: systemResources.disk_percent,
      unit: '%',
      icon: StorageIcon,
      color: theme.palette.warning.main,
    },
    {
      title: 'Active Agents',
      value: dashboardStats?.agents?.active,
      unit: '',
      icon: RobotIcon,
      color: theme.palette.success.main,
    }
  ];

  const overallStatus = healthError ? 'unknown' : health?.overall_status || 'unknown';

  // Everything outside the backend that the overall status depends on
  const serviceChecks = [health?.health_checks?.external_services, health?.health_checks?.llm_providers];
  const services: [string, string][] = serviceChecks.flatMap(check =>
    Object.entries(check?.details ?? {}).map(([name, service]: [string, any]): [string, string] => [name, service?.status]));
  const servicesStatus = ['unhealthy', 'degraded', 'healthy'].find(
    status => serviceChecks.some(check => check?.status === status)) || 'Unknown';

  if (healthLoading) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '100%' }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box sx={{ p: 3, height: '100%', overflow: 'auto' }}>

      {/* Header Section */}
      <Box sx={{ mb: 4, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Box>
          <Typography variant="h4" sx={{ fontWeight: 'bold', mb: 1 }}>
            System Monitor
          </Typography>
          <Typography variant="body1" color="text.secondary">
            Real-time insight into system performance and health.
          </Typography>
        </Box>
        <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
          <Tooltip title="Refresh Data">
            <IconButton aria-label="Refresh Data" onClick={refreshAll}>
              <RefreshIcon />
            </IconButton>
          </Tooltip>
          <Chip
            icon={overallStatus === 'healthy' ? <HealthyIcon /> : <WarningIcon />}
            label={`System Status: ${overallStatus.toUpperCase()}`}
            color={overallStatus === 'healthy' ? 'success' : overallStatus === 'unhealthy' ? 'error' : 'warning'}
            variant="outlined"
            sx={{ fontWeight: 'bold' }}
          />
        </Box>
      </Box>

      {/* Alerts Section - Only active if there are alerts */}
      {healthError && (
        <Alert severity="error" sx={{ mb: 4 }}>{errorMessage(healthError, 'Could not load the system status')}</Alert>
      )}
      {shownAlerts.length > 0 && (
        <Box sx={{ mb: 4 }}>
          {shownAlerts.map((alert: AlertType) => (
            <Alert
              key={`${alert.message}-${alert.timestamp}`}
              severity={alertColor(alert.severity)}
              sx={{ mb: 1 }}
              onClose={() => setDismissedAlerts(prev => dismiss(prev, [alert]))}
            >
              {alert.message}
              <Typography component="span" variant="caption" sx={{ ml: 2 }}>
                {new Date(alert.timestamp).toLocaleTimeString()}
              </Typography>
            </Alert>
          ))}
          {hiddenAlerts > 0 && (
            <Typography variant="caption" color="text.secondary" sx={{ display: 'block', ml: 2, mt: 1 }}>
              ({hiddenAlerts} more {hiddenAlerts === 1 ? 'alert' : 'alerts'} hidden)
            </Typography>
          )}
        </Box>
      )}

      {/* Key Resources Grid */}
      <Grid container spacing={3} sx={{ mb: 4 }}>
        {metrics.map((metric, index) => (
          <Grid item xs={12} sm={6} md={3} key={index}>
            <ResourceCard {...metric} />
          </Grid>
        ))}
      </Grid>

      {/* Main Content Grid */}
      <Grid container spacing={3}>

        {/* Left Column: Charts */}
        <Grid item xs={12} lg={8}>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 'bold' }}>
            Performance Trends
          </Typography>
          <Grid container spacing={3}>
            <Grid item xs={12}>
              <MetricChart
                title="CPU Load History"
                data={cpuHistory || []}
                color={theme.palette.info.main}
                unit="%"
                loading={cpuHistoryLoading}
                height={250}
              />
            </Grid>
            <Grid item xs={12} md={6}>
              <MetricChart
                title="Memory Usage History"
                data={memHistory || []}
                color={theme.palette.secondary.main}
                unit="%" // Assuming the backend now returns % or we treat it as unitless value if unknown
                loading={memHistoryLoading}
                height={250}
              />
            </Grid>
            <Grid item xs={12} md={6}>
              <MetricChart
                title="Active Agents History"
                data={agentsHistory || []}
                color={theme.palette.success.main}
                unit=""
                loading={agentsHistoryLoading}
                height={250}
              />
            </Grid>
          </Grid>
        </Grid>

        {/* Right Column: Detailed Health & Status */}
        <Grid item xs={12} lg={4}>
          <Typography variant="h6" sx={{ mb: 2, fontWeight: 'bold' }}>
            Component Status
          </Typography>

          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>

            {/* Database Health */}
            <Card variant="outlined">
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <DatabaseIcon sx={{ mr: 1, color: theme.palette.primary.main }} />
                  <Typography variant="subtitle1" fontWeight="bold">Database</Typography>
                  <Box sx={{ flexGrow: 1 }} />
                  <StatusChip status={health?.health_checks?.database?.status || 'Unknown'} />
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                  <Typography variant="body2" color="text.secondary">Pool Size</Typography>
                  <Typography variant="body2" fontWeight="medium">
                    {health?.health_checks?.database?.details?.pool_size ?? '-'}
                  </Typography>
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                  <Typography variant="body2" color="text.secondary">Active Connections</Typography>
                  <Typography variant="body2" fontWeight="medium">
                    {health?.health_checks?.database?.details?.checked_out_connections ?? '-'}
                  </Typography>
                </Box>
              </CardContent>
            </Card>

            {/* Redis Health */}
            <Card variant="outlined">
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <CacheIcon sx={{ mr: 1, color: theme.palette.error.main }} />
                  <Typography variant="subtitle1" fontWeight="bold">Cache (Redis)</Typography>
                  <Box sx={{ flexGrow: 1 }} />
                  <StatusChip status={health?.health_checks?.redis?.status || 'Unknown'} />
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 1 }}>
                  <Typography variant="body2" color="text.secondary">Memory Used</Typography>
                  <Typography variant="body2" fontWeight="medium">
                    {redisMemory === undefined ? '-' : `${redisMemory} MB`}
                  </Typography>
                </Box>
                <Box sx={{ display: 'flex', justifyContent: 'space-between' }}>
                  <Typography variant="body2" color="text.secondary">Connected Clients</Typography>
                  <Typography variant="body2" fontWeight="medium">
                    {health?.health_checks?.redis?.details?.connected_clients ?? '-'}
                  </Typography>
                </Box>
              </CardContent>
            </Card>

            {/* External Services */}
            <Card variant="outlined">
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <NetworkIcon sx={{ mr: 1, color: theme.palette.warning.main }} />
                  <Typography variant="subtitle1" fontWeight="bold">Services</Typography>
                  <Box sx={{ flexGrow: 1 }} />
                  <StatusChip status={servicesStatus} />
                </Box>
                {services.map(([service, status]) => (
                  <Box key={service} sx={{ display: 'flex', justifyContent: 'space-between', mb: 0.5 }}>
                    <Typography variant="body2" color="text.secondary" sx={{ textTransform: 'capitalize' }}>
                      {service}
                    </Typography>
                    <StatusChip status={status === 'healthy' ? 'UP' : 'DOWN'} />
                  </Box>
                ))}
              </CardContent>
            </Card>
          </Box>
        </Grid>
      </Grid>
    </Box>
  );
};

export default MonitoringWorkspace;