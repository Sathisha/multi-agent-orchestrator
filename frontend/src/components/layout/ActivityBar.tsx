import React from 'react'
import { Badge, Box, IconButton, Tooltip } from '@mui/material'
import { useNavigate, useLocation } from 'react-router-dom'
import {
  SmartToy as AgentIcon,
  AccountTree as WorkflowIcon,
  Build as ToolsIcon,
  Monitor as MonitoringIcon,
  Settings as SettingsIcon,
  Menu as MenuIcon,
  Dns as LLMIcon,
  Visibility as VisionIcon,
  People as PeopleIcon,
  Extension as MCPIcon,
  Chat as ChatIcon,
  LibraryBooks as KnowledgeIcon,
  FactCheck as ApprovalsIcon,
} from '@mui/icons-material'
import { PermissionGuard } from '../PermissionGuard'
import { ACCESS } from '../../auth/permissions'
import { usePendingApprovalsCount } from '../../hooks/usePendingApprovals'

interface ActivityBarProps {
  onViewChange: (view: string) => void
  onToggleSidePanel: () => void
}

interface MenuItem {
  id: string
  icon: React.ElementType
  label: string
  path: string
  /** Shown as a badge when above 0. */
  waiting?: number
  role?: string
  permission?: string
  requireSuperAdmin?: boolean
}

const ActivityBar: React.FC<ActivityBarProps> = ({
  onViewChange,
  onToggleSidePanel
}) => {
  const navigate = useNavigate()
  const location = useLocation()
  const pendingApprovals = usePendingApprovalsCount()

  const menuItems: MenuItem[] = [
    { id: 'agents', icon: AgentIcon, label: 'Agents', path: '/agents', permission: ACCESS.agents.view },
    { id: 'workflows', icon: WorkflowIcon, label: 'Workflows', path: '/chains', permission: ACCESS.workflows.view },
    { id: 'tools', icon: ToolsIcon, label: 'Tools', path: '/tools', permission: ACCESS.tools.view },
    { id: 'models', icon: LLMIcon, label: 'LLM Models', path: '/models', permission: ACCESS.models.view },
    { id: 'mcp', icon: MCPIcon, label: 'MCP Servers', path: '/mcp', permission: ACCESS.mcp.view },
    { id: 'rag', icon: KnowledgeIcon, label: 'Knowledge Base', path: '/knowledge', permission: ACCESS.knowledge.view },
    { id: 'chat', icon: ChatIcon, label: 'Chat', path: '/chat', permission: ACCESS.chat.view },
    { id: 'approvals', icon: ApprovalsIcon, label: 'Approvals', path: '/approvals', waiting: pendingApprovals, permission: ACCESS.approvals.view },
    { id: 'vision-test', icon: VisionIcon, label: 'Vision Test', path: '/vision-test', permission: ACCESS.visionTest.view },
    { id: 'monitoring', icon: MonitoringIcon, label: 'Monitoring', path: '/monitoring', permission: ACCESS.monitoring.view },
    { id: 'users', icon: PeopleIcon, label: 'Users', path: '/users', requireSuperAdmin: true },
  ]

  const handleItemClick = (item: MenuItem) => {
    onViewChange(item.id)
    navigate(item.path)
  }

  const isActive = (path: string) => {
    return location.pathname.startsWith(path)
  }

  return (
    <Box
      sx={{
        width: 48,
        backgroundColor: '#333333',
        borderRight: '1px solid #2d2d30',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        py: 1,
      }}
    >
      {/* Menu toggle button */}
      <Tooltip title="Toggle Side Panel" placement="right">
        <IconButton
          onClick={onToggleSidePanel}
          sx={{
            color: '#cccccc',
            mb: 2,
            '&:hover': {
              backgroundColor: '#2a2d2e',
            },
          }}
        >
          <MenuIcon />
        </IconButton>
      </Tooltip>

      {/* Main navigation items */}
      {menuItems.map((item) => {
        const Icon = item.icon
        const active = isActive(item.path)

        const button = (
          <Tooltip key={item.id} title={item.waiting ? `${item.label} (${item.waiting} waiting)` : item.label} placement="right">
            <IconButton
              onClick={() => handleItemClick(item)}
              sx={{
                color: active ? '#ffffff' : '#cccccc',
                backgroundColor: active ? '#007acc' : 'transparent',
                mb: 1,
                '&:hover': {
                  backgroundColor: active ? '#007acc' : '#2a2d2e',
                },
                position: 'relative',
                '&::before': {
                  content: '""',
                  position: 'absolute',
                  left: 0,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  height: active ? '70%' : 0,
                  width: '2px',
                  backgroundColor: '#ffffff',
                  transition: 'height 0.2s ease',
                },
              }}
            >
              <Badge badgeContent={item.waiting ?? 0} max={99} color="error">
                <Icon />
              </Badge>
            </IconButton>
          </Tooltip>
        )

        // Wrap in PermissionGuard if permissions are specified
        if (item.requireSuperAdmin || item.role || item.permission) {
          return (
            <PermissionGuard
              key={item.id}
              requireSuperAdmin={item.requireSuperAdmin}
              role={item.role}
              permission={item.permission}
            >
              {button}
            </PermissionGuard>
          )
        }

        return button
      })}

      {/* Settings at bottom */}
      <Box sx={{ mt: 'auto' }}>
        <Tooltip title="Settings" placement="right">
          <IconButton
            sx={{
              color: '#cccccc',
              '&:hover': {
                backgroundColor: '#2a2d2e',
              },
            }}
          >
            <SettingsIcon />
          </IconButton>
        </Tooltip>
      </Box>
    </Box>
  )
}

export default ActivityBar
