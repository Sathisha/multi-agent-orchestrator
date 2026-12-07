import React, { useState, useMemo } from 'react'
import {
  Box, Typography, Button, Card, CardContent, Grid, Dialog, DialogTitle, DialogContent,
  DialogActions, TextField, CircularProgress, IconButton, Menu, MenuItem, Chip,
  InputAdornment, ToggleButtonGroup, ToggleButton, Tooltip, Paper, Divider,
  FormControl, InputLabel, Select, Checkbox, ListItemText, Badge, Avatar
} from '@mui/material'
import {
  Add as AddIcon,
  SmartToy as AgentIcon,
  MoreVert as MoreVertIcon,
  Delete as DeleteIcon,
  Search as SearchIcon,
  FilterList as FilterIcon,
  ViewModule as ViewModuleIcon,
  ViewList as ViewListIcon,
  ContentCopy as CopyIcon,
  GetApp as ExportIcon,
  PlayArrow as PlayIcon,
  Stop as StopIcon,
  Edit as EditIcon,
  Refresh as RefreshIcon,
  TrendingUp as TrendingUpIcon,
  CheckCircle as CheckCircleIcon,
  Error as ErrorIcon,
  Schedule as ScheduleIcon
} from '@mui/icons-material'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getAgents, createAgent, deleteAgent, updateAgent, CreateAgentRequest, UpdateAgentRequest, Agent, getAgentTemplates, AgentTemplate, AgentType } from '../api/agents'
import { getModels, discoverOllamaModels, LLMModel, OllamaModel } from '../api/llmModels'
import { useNavigate } from 'react-router-dom'
import { assignSourceToAgent } from '../api/rag'
import AgentCreationWizard from '../components/wizards/AgentCreationWizard'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'

// Icon and colour per agent type (the templates API returns neither).
const AGENT_TYPE_STYLE: Record<string, { icon: string; color: string }> = {
  conversational: { icon: '💬', color: '#569cd6' },
  chatbot: { icon: '🤖', color: '#4ec9b0' },
  task: { icon: '✅', color: '#dcdcaa' },
  router: { icon: '🔀', color: '#c586c0' },
  coordinator: { icon: '🧭', color: '#ce9178' },
  content_generation: { icon: '✍️', color: '#d7ba7d' },
  data_analysis: { icon: '📊', color: '#9cdcfe' },
  custom: { icon: '🛠️', color: '#b5cea8' },
}

const AgentWorkspace: React.FC = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // State management
  const [wizardOpen, setWizardOpen] = useState(false)
  const [templateDialogOpen, setTemplateDialogOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid')
  const [filterStatus, setFilterStatus] = useState<string[]>(['active', 'inactive'])
  const [filterType, setFilterType] = useState<string[]>([])
  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null)
  const [selectedAgent, setSelectedAgent] = useState<Agent | null>(null)

  // LLM Model State
  const [ollamaDiscoveryLoading, setOllamaDiscoveryLoading] = useState(false)
  const [discoveredOllamaModels, setDiscoveredOllamaModels] = useState<OllamaModel[]>([])

  const { data: agents, isLoading, refetch } = useQuery({ queryKey: ['agents'], queryFn: getAgents })
  const { data: agentTemplates, isLoading: templatesLoading } = useQuery({ queryKey: ['agentTemplates'], queryFn: getAgentTemplates })
  const { data: configuredLLMModels, isLoading: llmModelsLoading } = useQuery({ queryKey: ['llmModels'], queryFn: getModels })


  const createMutation = useMutation({
    mutationFn: createAgent,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['agents'] })
      setWizardOpen(false)
      setTemplateDialogOpen(false)
    },
  })

  const handleDiscoverOllamaModels = async () => {
    setOllamaDiscoveryLoading(true);
    try {
      const models = await discoverOllamaModels();
      setDiscoveredOllamaModels(models);
    } catch (error) {
      console.error("Error discovering Ollama models:", error);
      // Optionally, show an error message to the user
    } finally {
      setOllamaDiscoveryLoading(false);
    }
  };

  const allAvailableModels = useMemo(() => {
    const combinedModels: (LLMModel | (OllamaModel & { is_configured?: boolean }))[] = [];

    // Add configured LLM models
    configuredLLMModels?.forEach(model => {
      combinedModels.push(model);
    });

    // Add discovered Ollama models, marking them as unconfigured if not already present
    discoveredOllamaModels.forEach(ollamaModel => {
      const isAlreadyConfigured = configuredLLMModels?.some(
        configuredModel => configuredModel.provider === 'ollama' && configuredModel.name === ollamaModel.name
      );
      if (!isAlreadyConfigured) {
        combinedModels.push({
          ...ollamaModel,
          id: `ollama-${ollamaModel.name}`, // Temporary ID for selection
          is_configured: false, // Custom flag to indicate it's not in our DB
        });
      }
    });

    return combinedModels;
  }, [configuredLLMModels, discoveredOllamaModels]);



  const deleteMutation = useMutation({
    mutationFn: deleteAgent,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['agents'] })
    },
  })

  const updateMutation = useMutation({
    mutationFn: ({ id, data }: { id: string; data: Partial<UpdateAgentRequest> }) => updateAgent(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['agents'] })
    },
  })

  // Filter and search logic
  const filteredAgents = useMemo(() => {
    if (!agents) return []

    return agents.filter(agent => {
      const matchesSearch = agent.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        agent.description?.toLowerCase().includes(searchQuery.toLowerCase())
      const matchesStatus = filterStatus.length === 0 || filterStatus.includes(agent.status)
      const matchesType = filterType.length === 0 || filterType.includes(agent.type)

      return matchesSearch && matchesStatus && matchesType
    })
  }, [agents, searchQuery, filterStatus, filterType])

  // Statistics
  const stats = useMemo(() => {
    if (!agents) return { total: 0, active: 0, inactive: 0 }

    return {
      total: agents.length,
      active: agents.filter(a => a.status === 'active').length,
      inactive: agents.filter(a => a.status === 'inactive').length
    }
  }, [agents])

  const handleWizardCreate = async (agentData: any) => {
    // Extract rag_sources if present
    const { rag_sources, ...createRequest } = agentData

    try {
      const agent = await createMutation.mutateAsync(createRequest)

      // Assign RAG sources if selected
      if (rag_sources && rag_sources.length > 0 && agent && agent.id) {
        try {
          await Promise.all(rag_sources.map((sourceId: string) =>
            assignSourceToAgent(agent.id, sourceId)
          ))
          // Optionally show success toast for RAG attachment?
        } catch (error) {
          console.error("Error attaching RAG sources:", error)
          // RAG attachment failed but agent was created.
        }
      }
    } catch (error) {
      console.error("Agent creation failed:", error)
    }
  }

  const handleCreateFromTemplate = (template: AgentTemplate) => {
    // TODO: Integrate template selection with wizard
    createMutation.mutate({
      name: template.name,
      description: template.description,
      type: template.agent_type,
      system_prompt: template.default_config.system_prompt ?? undefined,
      config: template.default_config
    })
  }

  const handleDelete = (id: string, e?: React.MouseEvent) => {
    e?.stopPropagation()
    if (window.confirm('Are you sure you want to delete this agent?')) {
      deleteMutation.mutate(id)
    }
    handleCloseMenu()
  }

  const handleToggleStatus = (agent: Agent, e?: React.MouseEvent) => {
    e?.stopPropagation()
    const newStatus = agent.status === 'active' ? 'inactive' : 'active'
    updateMutation.mutate({
      id: agent.id,
      data: { status: newStatus }
    })
    handleCloseMenu()
  }

  const handleDuplicate = (agent: Agent, e?: React.MouseEvent) => {
    e?.stopPropagation()
    createMutation.mutate({
      name: `${agent.name} (Copy)`,
      description: agent.description,
      type: agent.type as AgentType,
      system_prompt: agent.system_prompt,
      config: agent.config
    })
    handleCloseMenu()
  }

  const handleOpenMenu = (event: React.MouseEvent<HTMLElement>, agent: Agent) => {
    event.stopPropagation()
    setAnchorEl(event.currentTarget)
    setSelectedAgent(agent)
  }

  const handleCloseMenu = () => {
    setAnchorEl(null)
    setSelectedAgent(null)
  }

  const getAgentIcon = (type: string) => AGENT_TYPE_STYLE[type]?.icon || '🤖'

  const getAgentColor = (type: string) => AGENT_TYPE_STYLE[type]?.color || '#569cd6'

  return (
    <Box sx={{ p: 3, height: '100%', overflow: 'auto', bgcolor: '#1e1e1e' }}>
      {/* Header */}
      <Box sx={{ mb: 4 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2 }}>
          <Box>
            <Typography variant="h4" sx={{ color: '#cccccc', mb: 1, fontWeight: 600 }}>
              AI Agents
            </Typography>
            <Typography variant="body2" sx={{ color: '#969696' }}>
              Create, configure, and manage your AI agents
            </Typography>
          </Box>
          <Box sx={{ display: 'flex', gap: 1 }}>
            <Tooltip title="Refresh">
              <IconButton onClick={() => refetch()} sx={{ color: '#cccccc' }}>
                <RefreshIcon />
              </IconButton>
            </Tooltip>
            <PermissionGuard permission={ACCESS.agents.create}>
              <Button
                variant="outlined"
                startIcon={<AgentIcon />}
                onClick={() => setTemplateDialogOpen(true)}
                sx={{
                  borderColor: '#569cd6',
                  color: '#569cd6',
                  '&:hover': {
                    borderColor: '#4a8cc7',
                    backgroundColor: 'rgba(86, 156, 214, 0.1)',
                  },
                }}
              >
                Templates
              </Button>
              <Button
                variant="contained"
                startIcon={<AddIcon />}
                onClick={() => setWizardOpen(true)}
                sx={{
                  backgroundColor: '#007acc',
                  '&:hover': {
                    backgroundColor: '#005a9e',
                  },
                }}
              >
                Create Agent
              </Button>
            </PermissionGuard>
          </Box>
        </Box>

        {/* Statistics Cards */}
        <Grid container spacing={2} sx={{ mb: 3 }}>
          <Grid item xs={12} md={4}>
            <Paper sx={{ p: 2, bgcolor: '#252526', border: '1px solid #2d2d30' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <Box>
                  <Typography variant="h3" sx={{ color: '#569cd6', fontWeight: 600 }}>
                    {stats.total}
                  </Typography>
                  <Typography variant="body2" sx={{ color: '#969696' }}>
                    Total Agents
                  </Typography>
                </Box>
                <Avatar sx={{ bgcolor: 'rgba(86, 156, 214, 0.2)', width: 56, height: 56 }}>
                  <AgentIcon sx={{ color: '#569cd6', fontSize: 32 }} />
                </Avatar>
              </Box>
            </Paper>
          </Grid>
          <Grid item xs={12} md={4}>
            <Paper sx={{ p: 2, bgcolor: '#252526', border: '1px solid #2d2d30' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <Box>
                  <Typography variant="h3" sx={{ color: '#4ec9b0', fontWeight: 600 }}>
                    {stats.active}
                  </Typography>
                  <Typography variant="body2" sx={{ color: '#969696' }}>
                    Active Agents
                  </Typography>
                </Box>
                <Avatar sx={{ bgcolor: 'rgba(78, 201, 176, 0.2)', width: 56, height: 56 }}>
                  <CheckCircleIcon sx={{ color: '#4ec9b0', fontSize: 32 }} />
                </Avatar>
              </Box>
            </Paper>
          </Grid>
          <Grid item xs={12} md={4}>
            <Paper sx={{ p: 2, bgcolor: '#252526', border: '1px solid #2d2d30' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <Box>
                  <Typography variant="h3" sx={{ color: '#969696', fontWeight: 600 }}>
                    {stats.inactive}
                  </Typography>
                  <Typography variant="body2" sx={{ color: '#969696' }}>
                    Inactive Agents
                  </Typography>
                </Box>
                <Avatar sx={{ bgcolor: 'rgba(150, 150, 150, 0.2)', width: 56, height: 56 }}>
                  <ScheduleIcon sx={{ color: '#969696', fontSize: 32 }} />
                </Avatar>
              </Box>
            </Paper>
          </Grid>
        </Grid>

        {/* Search and Filters */}
        <Box sx={{ display: 'flex', gap: 2, mb: 3, flexWrap: 'wrap' }}>
          <TextField
            placeholder="Search agents..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            sx={{ flex: 1, minWidth: 250 }}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon sx={{ color: '#969696' }} />
                </InputAdornment>
              ),
            }}
          />
          <FormControl sx={{ minWidth: 150 }}>
            <InputLabel>Status</InputLabel>
            <Select
              multiple
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value as string[])}
              renderValue={(selected) => `${selected.length} selected`}
            >
              <MenuItem value="active">
                <Checkbox checked={filterStatus.includes('active')} />
                <ListItemText primary="Active" />
              </MenuItem>
              <MenuItem value="inactive">
                <Checkbox checked={filterStatus.includes('inactive')} />
                <ListItemText primary="Inactive" />
              </MenuItem>
            </Select>
          </FormControl>
          <ToggleButtonGroup
            value={viewMode}
            exclusive
            onChange={(_, newMode) => newMode && setViewMode(newMode)}
            size="small"
          >
            <ToggleButton value="grid">
              <ViewModuleIcon />
            </ToggleButton>
            <ToggleButton value="list">
              <ViewListIcon />
            </ToggleButton>
          </ToggleButtonGroup>
        </Box>
      </Box>

      {/* Main Content */}
      <Box>
        <Typography variant="h6" sx={{ color: '#cccccc', mb: 2, fontWeight: 500 }}>
          Your Agents ({filteredAgents.length})
        </Typography>

        {isLoading ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', mt: 4 }}>
            <CircularProgress />
          </Box>
        ) : viewMode === 'grid' ? (
          <Grid container spacing={2}>
            {filteredAgents?.map((agent) => (
              <Grid item xs={12} md={6} lg={4} key={agent.id}>
                <Card
                  sx={{
                    backgroundColor: '#252526',
                    border: '1px solid #2d2d30',
                    cursor: 'pointer',
                    transition: 'all 0.2s ease',
                    '&:hover': {
                      backgroundColor: '#2a2d2e',
                      borderColor: '#007acc',
                      transform: 'translateY(-2px)',
                      boxShadow: '0 4px 12px rgba(0, 122, 204, 0.2)',
                    },
                    position: 'relative',
                    height: '100%'
                  }}
                  onClick={() => navigate(`/agents/${agent.id}`)}
                >
                  <CardContent>
                    <Box sx={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', mb: 2 }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
                        <Avatar
                          sx={{
                            bgcolor: `${getAgentColor(agent.type)}20`,
                            color: getAgentColor(agent.type),
                            width: 48,
                            height: 48,
                            fontSize: '24px'
                          }}
                        >
                          {getAgentIcon(agent.type)}
                        </Avatar>
                        <Box>
                          <Typography variant="subtitle1" sx={{ color: '#cccccc', fontWeight: 500 }}>
                            {agent.name}
                          </Typography>
                          <Chip
                            label={agent.status}
                            size="small"
                            sx={{
                              height: 20,
                              fontSize: '11px',
                              backgroundColor: agent.status === 'active' ? 'rgba(78, 201, 176, 0.2)' : 'rgba(150, 150, 150, 0.2)',
                              color: agent.status === 'active' ? '#4ec9b0' : '#969696',
                              border: `1px solid ${agent.status === 'active' ? '#4ec9b0' : '#969696'}`,
                            }}
                          />
                        </Box>
                      </Box>
                      <IconButton
                        size="small"
                        onClick={(e) => handleOpenMenu(e, agent)}
                        sx={{ color: '#969696' }}
                      >
                        <MoreVertIcon fontSize="small" />
                      </IconButton>
                    </Box>

                    <Typography
                      variant="body2"
                      sx={{
                        color: '#969696',
                        mb: 2,
                        display: '-webkit-box',
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: 'vertical',
                        overflow: 'hidden',
                        minHeight: 40
                      }}
                    >
                      {agent.description || 'No description'}
                    </Typography>

                    <Divider sx={{ my: 1.5, borderColor: '#2d2d30' }} />

                    <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <Chip
                        label={agent.type}
                        size="small"
                        sx={{
                          fontSize: '10px',
                          height: 22,
                          backgroundColor: 'rgba(86, 156, 214, 0.1)',
                          color: '#569cd6',
                        }}
                      />
                      <Box sx={{ display: 'flex', gap: 0.5 }}>
                        <PermissionGuard permission={ACCESS.agents.manage}>
                          <Tooltip title={agent.status === 'active' ? 'Stop' : 'Start'}>
                            <IconButton
                              size="small"
                              onClick={(e) => handleToggleStatus(agent, e)}
                              sx={{ color: agent.status === 'active' ? '#4ec9b0' : '#969696' }}
                            >
                              {agent.status === 'active' ? <StopIcon fontSize="small" /> : <PlayIcon fontSize="small" />}
                            </IconButton>
                          </Tooltip>
                        </PermissionGuard>
                        <Tooltip title="Edit">
                          <IconButton
                            size="small"
                            onClick={(e) => {
                              e.stopPropagation()
                              navigate(`/agents/${agent.id}`)
                            }}
                            sx={{ color: '#569cd6' }}
                          >
                            <EditIcon fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </Box>
                    </Box>
                  </CardContent>
                </Card>
              </Grid>
            ))}
            {filteredAgents?.length === 0 && (
              <Grid item xs={12}>
                <Paper sx={{ p: 4, textAlign: 'center', bgcolor: '#252526', border: '1px solid #2d2d30' }}>
                  <AgentIcon sx={{ fontSize: 64, color: '#969696', mb: 2 }} />
                  <Typography variant="h6" sx={{ color: '#cccccc', mb: 1 }}>
                    No agents found
                  </Typography>
                  <Typography variant="body2" sx={{ color: '#969696', mb: 2 }}>
                    {searchQuery ? 'Try adjusting your search or filters' : 'Create your first agent to get started'}
                  </Typography>
                  {!searchQuery && (
                    <PermissionGuard permission={ACCESS.agents.create}>
                      <Button
                        variant="contained"
                        startIcon={<AddIcon />}
                        onClick={() => setWizardOpen(true)}
                        sx={{ backgroundColor: '#007acc' }}
                      >
                        Create Agent
                      </Button>
                    </PermissionGuard>
                  )}
                </Paper>
              </Grid>
            )}
          </Grid>
        ) : (
          // List View
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            {filteredAgents?.map((agent) => (
              <Paper
                key={agent.id}
                sx={{
                  p: 2,
                  bgcolor: '#252526',
                  border: '1px solid #2d2d30',
                  cursor: 'pointer',
                  transition: 'all 0.2s ease',
                  '&:hover': {
                    bgcolor: '#2a2d2e',
                    borderColor: '#007acc',
                  }
                }}
                onClick={() => navigate(`/agents/${agent.id}`)}
              >
                <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, flex: 1 }}>
                    <Avatar
                      sx={{
                        bgcolor: `${getAgentColor(agent.type)}20`,
                        color: getAgentColor(agent.type),
                        fontSize: '20px'
                      }}
                    >
                      {getAgentIcon(agent.type)}
                    </Avatar>
                    <Box sx={{ flex: 1 }}>
                      <Typography variant="subtitle1" sx={{ color: '#cccccc', fontWeight: 500 }}>
                        {agent.name}
                      </Typography>
                      <Typography variant="body2" sx={{ color: '#969696', fontSize: '12px' }}>
                        {agent.description || 'No description'}
                      </Typography>
                    </Box>
                  </Box>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                    <Chip label={agent.type} size="small" sx={{ fontSize: '11px' }} />
                    <Chip
                      label={agent.status}
                      size="small"
                      sx={{
                        backgroundColor: agent.status === 'active' ? 'rgba(78, 201, 176, 0.2)' : 'rgba(150, 150, 150, 0.2)',
                        color: agent.status === 'active' ? '#4ec9b0' : '#969696',
                      }}
                    />
                    <IconButton size="small" onClick={(e) => handleOpenMenu(e, agent)}>
                      <MoreVertIcon />
                    </IconButton>
                  </Box>
                </Box>
              </Paper>
            ))}
          </Box>
        )}
      </Box>

      {/* Context Menu */}
      <Menu
        anchorEl={anchorEl}
        open={Boolean(anchorEl)}
        onClose={handleCloseMenu}
      >
        <MenuItem onClick={() => selectedAgent && navigate(`/agents/${selectedAgent.id}`)}>
          <EditIcon fontSize="small" sx={{ mr: 1 }} />
          Edit
        </MenuItem>
        <PermissionGuard permission={ACCESS.agents.create}>
          <MenuItem onClick={() => selectedAgent && handleDuplicate(selectedAgent)}>
            <CopyIcon fontSize="small" sx={{ mr: 1 }} />
            Duplicate
          </MenuItem>
        </PermissionGuard>
        <PermissionGuard permission={ACCESS.agents.manage}>
          <MenuItem onClick={() => selectedAgent && handleToggleStatus(selectedAgent)}>
            {selectedAgent?.status === 'active' ? <StopIcon fontSize="small" sx={{ mr: 1 }} /> : <PlayIcon fontSize="small" sx={{ mr: 1 }} />}
            {selectedAgent?.status === 'active' ? 'Deactivate' : 'Activate'}
          </MenuItem>
          <Divider />
          <MenuItem onClick={() => selectedAgent && handleDelete(selectedAgent.id)} sx={{ color: '#f48771' }}>
            <DeleteIcon fontSize="small" sx={{ mr: 1 }} />
            Delete
          </MenuItem>
        </PermissionGuard>
      </Menu>

      {/* Agent Creation Wizard */}
      <AgentCreationWizard
        open={wizardOpen}
        onClose={() => setWizardOpen(false)}
        onCreate={handleWizardCreate}
        isLoading={createMutation.isPending}
      />

      {/* Template Dialog */}
      <Dialog open={templateDialogOpen} onClose={() => setTemplateDialogOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle sx={{ bgcolor: '#252526', color: '#cccccc' }}>
          Choose Agent Template
        </DialogTitle>
        <DialogContent sx={{ bgcolor: '#1e1e1e', pt: 3 }}>
          <Grid container spacing={2}>
            {templatesLoading ? (
              <Box sx={{ display: 'flex', justifyContent: 'center', width: '100%', mt: 4 }}>
                <CircularProgress />
              </Box>
            ) : (
              agentTemplates?.map((template) => (
                <Grid item xs={12} sm={6} key={template.id}>
                  <Card
                    sx={{
                      bgcolor: '#252526',
                      border: '1px solid #2d2d30',
                      cursor: 'pointer',
                      transition: 'all 0.2s ease',
                      '&:hover': {
                        borderColor: getAgentColor(template.agent_type),
                        transform: 'translateY(-2px)',
                        boxShadow: `0 4px 12px ${getAgentColor(template.agent_type)}40`,
                      }
                    }}
                    onClick={() => handleCreateFromTemplate(template)}
                  >
                    <CardContent>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 1 }}>
                        <Avatar
                          sx={{
                            bgcolor: `${getAgentColor(template.agent_type)}20`,
                            color: getAgentColor(template.agent_type),
                            fontSize: '24px'
                          }}
                        >
                          {getAgentIcon(template.agent_type)}
                        </Avatar>
                        <Typography variant="h6" sx={{ color: '#cccccc' }}>
                          {template.name}
                        </Typography>
                      </Box>
                      <Typography variant="body2" sx={{ color: '#969696', mb: 1 }}>
                        {template.description}
                      </Typography>
                      <Chip
                        label={template.agent_type}
                        size="small"
                        sx={{
                          fontSize: '10px',
                          backgroundColor: `${getAgentColor(template.agent_type)}20`,
                          color: getAgentColor(template.agent_type),
                        }}
                      />
                    </CardContent>
                  </Card>
                </Grid>
              ))
            )}
          </Grid>
        </DialogContent>
        <DialogActions sx={{ bgcolor: '#252526' }}>
          <Button onClick={() => setTemplateDialogOpen(false)} sx={{ color: '#969696' }}>
            Close
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  )
}

export default AgentWorkspace