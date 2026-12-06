import { Routes, Route, Navigate } from 'react-router-dom'
import VSCodeLayout from './components/layout/VSCodeLayout'
import AgentWorkspace from './workspaces/AgentWorkspace'
// import WorkflowWorkspace from './workspaces/WorkflowWorkspace'
import ToolsWorkspace from './workspaces/ToolsWorkspace'
import ToolDetailWorkspace from './workspaces/ToolDetailWorkspace'
import MonitoringWorkspace from './workspaces/MonitoringWorkspace'
import AgentDetailWorkspace from './workspaces/AgentDetailWorkspace'
// import WorkflowDetailWorkspace from './workspaces/WorkflowDetailWorkspace'
import ChainWorkspace from './workspaces/ChainWorkspace'
import ChainDetailWorkspace from './workspaces/ChainDetailWorkspace'
import LLMModelsWorkspace from './workspaces/LLMModelsWorkspace'
import VisionTestWorkspace from './workspaces/VisionTestWorkspace'
import UserManagementWorkspace from './workspaces/UserManagementWorkspace'
import MCPServerListWorkspace from './workspaces/MCPServerListWorkspace'
import MCPServerDetailWorkspace from './workspaces/MCPServerDetailWorkspace'
import ChatWorkspace from './workspaces/ChatWorkspace'
import RAGWorkspace from './workspaces/RAGWorkspace'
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
            <Route path="/agents/:agentId" element={<AgentDetailWorkspace />} />
          </Route>
          {/* <Route path="/workflows" element={<WorkflowWorkspace />} />
          <Route path="/workflows/:workflowId" element={<WorkflowDetailWorkspace />} /> */}
          <Route element={<RequirePermission permission={ACCESS.workflows.view} />}>
            <Route path="/chains" element={<ChainWorkspace />} />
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
          <Route element={<RequirePermission permission={ACCESS.chat.view} />}>
            <Route path="/chat" element={<ChatWorkspace />} />
          </Route>
          <Route element={<RequirePermission permission={ACCESS.knowledge.view} />}>
            <Route path="/knowledge" element={<RAGWorkspace />} />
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