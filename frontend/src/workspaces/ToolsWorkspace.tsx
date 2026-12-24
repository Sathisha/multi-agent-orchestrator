import React, { useState } from 'react'
import { Box, Typography, Button, Card, CardContent, Grid, Chip, Dialog, DialogTitle, DialogContent, DialogActions, CircularProgress, IconButton, Alert } from '@mui/material'
import {
  Add as AddIcon,
  Code as CodeIcon,
  Extension as ExtensionIcon,
  Delete as DeleteIcon,
  Edit as EditIcon,
  PlayArrow as PlayArrowIcon
} from '@mui/icons-material'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getTools, createTool, deleteTool, updateTool, Tool, CreateToolRequest } from '../api/tools'
import { useNavigate } from 'react-router-dom'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import ToolFormDialog from '../components/tools/ToolFormDialog'
import ToolTestPanel from '../components/tools/ToolTestPanel'
import { errorMessage } from '../utils/errors'
import { changedToolFields, formFromTool, NEW_TOOL, toolFields } from '../utils/toolForm'

const ToolsWorkspace: React.FC = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [createDialogOpen, setCreateDialogOpen] = useState(false)
  const [editDialogOpen, setEditDialogOpen] = useState(false)
  const [testDialogOpen, setTestDialogOpen] = useState(false)
  const [selectedTool, setSelectedTool] = useState<Tool | null>(null)

  const { data: tools, isLoading, error: loadError } = useQuery({ queryKey: ['tools'], queryFn: getTools })

  const createMutation = useMutation({
    mutationFn: createTool,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tools'] })
      setCreateDialogOpen(false)
    },
  })

  const deleteMutation = useMutation({
    mutationFn: deleteTool,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tools'] })
    },
  })

  const updateMutation = useMutation({
    mutationFn: (data: { id: string; tool_request: Partial<CreateToolRequest> }) => updateTool(data.id, data.tool_request),
    onSuccess: (tool) => {
      queryClient.invalidateQueries({ queryKey: ['tools'] })
      queryClient.setQueryData(['tool', tool.id], tool)
      setEditDialogOpen(false)
    },
  })

  // Each dialog starts without the error of the last attempt.
  const openCreateDialog = () => {
    createMutation.reset()
    setCreateDialogOpen(true)
  }

  const handleDelete = (id: string, e: React.MouseEvent) => {
    e.stopPropagation()
    if (window.confirm('Are you sure you want to delete this tool?')) {
      deleteMutation.mutate(id)
    }
  }

  // The buttons sit on a card that opens the tool's page when clicked.
  const openEditDialog = (tool: Tool, e: React.MouseEvent) => {
    e.stopPropagation()
    updateMutation.reset()
    setSelectedTool(tool);
    setEditDialogOpen(true);
  };

  const openTestDialog = (tool: Tool, e: React.MouseEvent) => {
    e.stopPropagation()
    setSelectedTool(tool);
    setTestDialogOpen(true);
  };

  return (
    <Box sx={{ p: 3, height: '100%', overflow: 'auto' }}>
      {/* Header */}
      <Box sx={{ mb: 3, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <Box>
          <Typography variant="h4" sx={{ color: '#cccccc', mb: 1 }}>
            Tools & Extensions
          </Typography>
          <Typography variant="body2" sx={{ color: '#969696' }}>
            Create custom tools and integrate MCP servers to extend agent capabilities
          </Typography>
        </Box>
        <PermissionGuard permission={ACCESS.tools.manage}>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={openCreateDialog}
            sx={{
              backgroundColor: '#007acc',
              '&:hover': {
                backgroundColor: '#005a9e',
              },
            }}
          >
            Create Tool
          </Button>
        </PermissionGuard>
      </Box>

      {/* Tool Development Section */}
      <Box sx={{ mb: 4 }}>
        <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
          Tool Development
        </Typography>
        <Grid container spacing={2}>
          <Grid item xs={12} md={6}>
            <Card
              sx={{
                backgroundColor: '#252526',
                border: '1px solid #2d2d30',
              }}
            >
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <CodeIcon sx={{ color: '#4ec9b0', mr: 1 }} />
                  <Typography variant="h6" sx={{ color: '#cccccc' }}>
                    Custom Tool Editor
                  </Typography>
                </Box>
                <Typography variant="body2" sx={{ color: '#969696', mb: 2 }}>
                  Write custom Python functions with built-in templates and testing
                </Typography>
                <PermissionGuard permission={ACCESS.tools.manage}>
                  <Button
                    variant="outlined"
                    size="small"
                    onClick={openCreateDialog}
                    sx={{
                      borderColor: '#007acc',
                      color: '#007acc',
                      '&:hover': {
                        borderColor: '#005a9e',
                        backgroundColor: 'rgba(0, 122, 204, 0.1)',
                      },
                    }}
                  >
                    Open Editor
                  </Button>
                </PermissionGuard>
              </CardContent>
            </Card>
          </Grid>

          <Grid item xs={12} md={6}>
            <Card
              sx={{
                backgroundColor: '#252526',
                border: '1px solid #2d2d30',
              }}
            >
              <CardContent>
                <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                  <ExtensionIcon sx={{ color: '#569cd6', mr: 1 }} />
                  <Typography variant="h6" sx={{ color: '#cccccc' }}>
                    MCP Server Manager
                  </Typography>
                </Box>
                <Typography variant="body2" sx={{ color: '#969696', mb: 2 }}>
                  Connect and configure Model Context Protocol servers
                </Typography>
                <Button
                  variant="outlined"
                  size="small"
                  onClick={() => navigate('/mcp')}
                  sx={{
                    borderColor: '#007acc',
                    color: '#007acc',
                  }}
                >
                  Manage Servers
                </Button>
              </CardContent>
            </Card>
          </Grid>
        </Grid>
      </Box>

      {/* Custom Tools */}
      <Box sx={{ mb: 4 }}>
        <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
          Your Tools
        </Typography>
        {loadError && (
          <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(loadError, 'Could not load the tools')}</Alert>
        )}
        {deleteMutation.isError && (
          <Alert severity="error" sx={{ mb: 2 }} onClose={() => deleteMutation.reset()}>
            {errorMessage(deleteMutation.error, 'Could not delete the tool')}
          </Alert>
        )}
        {isLoading ? (
          <Box sx={{ display: 'flex', justifyContent: 'center', mt: 4 }}>
            <CircularProgress />
          </Box>
        ) : (
          <Grid container spacing={2}>
            {tools?.map((tool) => (
              <Grid item xs={12} md={6} lg={4} key={tool.id}>
                <Card
                  sx={{
                    backgroundColor: '#252526',
                    border: '1px solid #2d2d30',
                    cursor: 'pointer',
                    '&:hover': {
                      backgroundColor: '#2a2d2e',
                      borderColor: '#007acc',
                    },
                  }}
                  onClick={() => navigate(`/tools/${tool.id}`)}
                >
                  <CardContent>
                    <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 1 }}>
                      <Typography variant="subtitle1" sx={{ color: '#cccccc' }}>
                        {tool.name}
                      </Typography>
                      <Box sx={{ display: 'flex', alignItems: 'center' }}>
                        <Box
                          sx={{
                            width: 8,
                            height: 8,
                            borderRadius: '50%',
                            backgroundColor: tool.status === 'active' ? '#4ec9b0' : '#969696',
                            mr: 1
                          }}
                        />
                        <PermissionGuard permission={ACCESS.tools.manage}>
                          <IconButton size="small" aria-label={`Edit ${tool.name}`} onClick={(e) => openEditDialog(tool, e)}>
                              <EditIcon fontSize="small" />
                          </IconButton>
                        </PermissionGuard>
                        <PermissionGuard permission={ACCESS.tools.execute}>
                          <IconButton size="small" aria-label={`Test ${tool.name}`} onClick={(e) => openTestDialog(tool, e)}>
                              <PlayArrowIcon fontSize="small" />
                          </IconButton>
                        </PermissionGuard>
                        <PermissionGuard permission={ACCESS.tools.manage}>
                          <IconButton size="small" aria-label={`Delete ${tool.name}`} onClick={(e) => handleDelete(tool.id, e)}>
                            <DeleteIcon fontSize="small" />
                          </IconButton>
                        </PermissionGuard>
                      </Box>
                    </Box>

                    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                      <Chip
                        label={tool.tool_type}
                        size="small"
                        sx={{
                          height: 20,
                          fontSize: '10px',
                          backgroundColor: '#007acc',
                          color: '#ffffff',
                        }}
                      />
                      <Typography variant="caption" sx={{ color: '#969696' }}>
                        Used {tool.usage_count} times
                      </Typography>
                    </Box>

                    <Typography variant="body2" sx={{ color: '#969696', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                      {tool.description || 'No description'}
                    </Typography>
                  </CardContent>
                </Card>
              </Grid>
            ))}
            {!loadError && tools?.length === 0 && (
              <Typography sx={{ color: 'text.secondary', mt: 2, ml: 2 }}>No tools found. Create one to get started.</Typography>
            )}
          </Grid>
        )}
      </Box>

      {createDialogOpen && (
        <ToolFormDialog
          title="Create New Tool"
          submitLabel="Create"
          initial={NEW_TOOL}
          saving={createMutation.isPending}
          error={createMutation.isError ? errorMessage(createMutation.error, 'Could not create the tool') : null}
          onSubmit={(form) => createMutation.mutate({ ...toolFields(form), tool_type: 'custom' } as CreateToolRequest)}
          onClose={() => setCreateDialogOpen(false)}
        />
      )}

      {editDialogOpen && selectedTool && (
        <ToolFormDialog
          title={`Edit Tool: ${selectedTool.name}`}
          submitLabel="Save"
          initial={formFromTool(selectedTool)}
          saving={updateMutation.isPending}
          error={updateMutation.isError ? errorMessage(updateMutation.error, 'Could not save the tool') : null}
          onSubmit={(form) => updateMutation.mutate({ id: selectedTool.id, tool_request: changedToolFields(selectedTool, form) })}
          onClose={() => setEditDialogOpen(false)}
        />
      )}

      {testDialogOpen && selectedTool && (
        <Dialog open onClose={() => setTestDialogOpen(false)} maxWidth="md" fullWidth>
          <DialogTitle>Test Tool: {selectedTool.name}</DialogTitle>
          <DialogContent>
            <ToolTestPanel tool={selectedTool} />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setTestDialogOpen(false)}>Close</Button>
          </DialogActions>
        </Dialog>
      )}
    </Box>
  )
}

export default ToolsWorkspace
