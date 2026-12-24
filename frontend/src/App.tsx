import { Routes, Route, Navigate } from 'react-router-dom'
import VSCodeLayout from './components/layout/VSCodeLayout'
import AgentWorkspace from './workspaces/AgentWorkspace'
import ToolsWorkspace from './workspaces/ToolsWorkspace'
import ToolDetailWorkspace from './workspaces/ToolDetailWorkspace'
import MonitoringWorkspace from './workspaces/MonitoringWorkspace'
import AgentDetailWorkspace from './workspaces/AgentDetailWorkspace'
import DeletedAgentsWorkspace from './workspaces/DeletedAgentsWorkspace'
import DeletedChainsWorkspace from './workspaces/DeletedChainsWorkspace'
import DeletedChainRunsWorkspace from './workspaces/DeletedChainRunsWorkspace'
import ChainWorkspace from './workspaces/ChainWorkspace'
import ChainDetailWorkspace from './workspaces/ChainDetailWorkspace'
import LLMModelsWorkspace from './workspaces/LLMModelsWorkspace'
import VisionTestWorkspace from './workspaces/VisionTestWorkspace'
import UserManagementWorkspace from './workspaces/UserManagementWorkspace'
import MCPServerListWorkspace from './workspaces/MCPServerListWorkspace'
import MCPServerDetailWorkspace from './workspaces/MCPServerDetailWorkspace'
import MCPOAuthCallbackWorkspace from './workspaces/MCPOAuthCallbackWorkspace'
import ChatWorkspace from './workspaces/ChatWorkspace'
import RAGWorkspace from './workspaces/RAGWorkspace'
import ApprovalsWorkspace from './workspaces/ApprovalsWorkspace'
import LoginPage from './components/auth/LoginPage'
import ProtectedRoute from './routes/ProtectedRoute'
import RequirePermission from './routes/RequirePermission'
import { ACCESS } from './auth/permissions'

function App() {
  return (
    <Routes>
      {/* Public route - Login page standalone */}
      <Route path="/login" element={<LoginPage />} />

      {/* Protected routes - All wrapped in VSCodeLayout */}
      <Route element={<ProtectedRoute />}>
        <Route element={<VSCodeLayout />}>
          <Route path="/" element={<Navigate to="/agents" replace />} />
          <Route element={<RequirePermission permission={ACCESS.agents.view} />}>
            <Route path="/agents" element={<AgentWorkspace />} />
            <Route path="/agents/deleted" element={<DeletedAgentsWorkspace />} />
            <Route path="/agents/:agentId" element={<AgentDetailWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.workflows.view} />}>
            <Route path="/chains" element={<ChainWorkspace />} />
            <Route path="/chains/deleted" element={<DeletedChainsWorkspace />} />
            <Route path="/chains/deleted/:chainId" element={<DeletedChainRunsWorkspace />} />
            <Route path="/chains/:chainId" element={<ChainDetailWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.tools.view} />}>
            <Route path="/tools" element={<ToolsWorkspace />} />
            <Route path="/tools/:toolId" element={<ToolDetailWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.monitoring.view} />}>
            <Route path="/monitoring" element={<MonitoringWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.models.view} />}>
            <Route path="/models" element={<LLMModelsWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.visionTest.view} />}>
            <Route path="/vision-test" element={<VisionTestWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.mcp.view} />}>
            <Route path="/mcp" element={<MCPServerListWorkspace />} />
            <Route path="/mcp/:serverId" element={<MCPServerDetailWorkspace />} />
          </Route>
          {/* MCP authorization servers send the browser back here (MCP_OAUTH_REDIRECT_URL). */}
          <Route element={<RequirePermission permission={ACCESS.mcp.manage} />}>
            <Route path="/mcp/oauth/callback" element={<MCPOAuthCallbackWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.chat.view} />}>
            <Route path="/chat" element={<ChatWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.knowledge.view} />}>
            <Route path="/knowledge" element={<RAGWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.approvals.view} />}>
            <Route path="/approvals" element={<ApprovalsWorkspace />} />
          </Route>
          {/* User and role management checks for a system admin on the server. */}
          <Route element={<RequirePermission requireSuperAdmin />}>
            <Route path="/users" element={<UserManagementWorkspace />} />
          </Route>
        </Route>
      </Route>

      {/* Catch-all redirect to agents */}
      <Route path="*" element={<Navigate to="/agents" replace />} />
    </Routes>
  )
}

export default App