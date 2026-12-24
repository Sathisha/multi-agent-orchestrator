
import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
    Alert,
    Box,
    Button,
    Typography,
    Table,
    TableBody,
    TableCell,
    TableContainer,
    TableHead,
    TableRow,
    Paper,
    Chip,
    IconButton,
    TextField,
    InputAdornment,
    Dialog,
    DialogTitle,
    DialogContent,
    DialogActions,
    Switch,
    FormControlLabel,
} from '@mui/material'
import {
    Add as AddIcon,
    Search as SearchIcon,
    Edit as EditIcon,
    Delete as DeleteIcon,
    RestoreFromTrash as DeletedIcon,
} from '@mui/icons-material'
import { listChains, createChain, deleteChain, updateChain } from '../api/chains'
import { ChainListItem, ChainStatus } from '../types/chain'
import ModelRetirementAlert from '../components/ModelRetirementAlert'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import { errorMessage } from '../hooks/useMCPServers'

const ChainWorkspace: React.FC = () => {
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const [searchQuery, setSearchQuery] = useState('')
    const [createDialogOpen, setCreateDialogOpen] = useState(false)
    const [newChainName, setNewChainName] = useState('')
    const [newChainDescription, setNewChainDescription] = useState('')
    const [deleteError, setDeleteError] = useState<string | null>(null)

    // Fetch chains
    const { data: chains = [], isLoading, refetch } = useQuery<ChainListItem[]>({
        queryKey: ['chains'],
        queryFn: () => listChains(),
    })

    // Create chain mutation
    const createMutation = useMutation({
        mutationFn: () => createChain({
            name: newChainName,
            description: newChainDescription,
            nodes: [],
            edges: [],
            status: ChainStatus.DRAFT,
        }),
        onSuccess: (newChain) => {
            queryClient.invalidateQueries({ queryKey: ['chains'] })
            setCreateDialogOpen(false)
            setNewChainName('')
            setNewChainDescription('')
            // Navigate to the new chain
            navigate(`/chains/${newChain.id}`)
        },
    })

    const filteredChains = chains.filter((chain) =>
        chain.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        (chain.description?.toLowerCase().includes(searchQuery.toLowerCase()))
    )

    const getStatusColor = (status: string) => {
        switch (status) {
            case ChainStatus.ACTIVE:
                return 'success'
            case ChainStatus.DRAFT:
                return 'default'
            case ChainStatus.ARCHIVED:
                return 'error'
            default:
                return 'default'
        }
    }

    const handleCreateChain = () => {
        if (newChainName.trim()) {
            createMutation.mutate()
        }
    }

    const handleDeleteChain = async (id: string, name: string) => {
        if (window.confirm(`Delete workflow "${name}"? You can restore it later from Deleted.`)) {
            setDeleteError(null)
            try {
                await deleteChain(id)
                refetch()
            } catch (error) {
                setDeleteError(errorMessage(error, 'Could not delete the workflow'))
            }
        }
    }

    const handleToggleStatus = async (chain: ChainListItem, event: React.ChangeEvent<HTMLInputElement>) => {
        event.stopPropagation(); // Prevent row click
        const newStatus = event.target.checked ? ChainStatus.ACTIVE : ChainStatus.DRAFT;
        try {
            await updateChain(chain.id, { status: newStatus });
            refetch();
        } catch (error) {
            console.error('Failed to update chain status:', error);
        }
    };

    return (
        <Box sx={{ p: 3, height: '100%', display: 'flex', flexDirection: 'column' }}>
            {/* Header */}
            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
                <Box>
                    <Typography variant="h4" gutterBottom>
                        Agent Workflows
                    </Typography>
                    <Typography variant="body2" color="text.secondary">
                        Create and manage agent orchestration workflows
                    </Typography>
                </Box>
                <Box sx={{ display: 'flex', gap: 1 }}>
                    <Button
                        variant="outlined"
                        startIcon={<DeletedIcon />}
                        onClick={() => navigate('/chains/deleted')}
                    >
                        Deleted
                    </Button>
                    <PermissionGuard permission={ACCESS.workflows.create}>
                        <Button
                            variant="contained"
                            startIcon={<AddIcon />}
                            onClick={() => setCreateDialogOpen(true)}
                        >
                            Create Workflow
                        </Button>
                    </PermissionGuard>
                </Box>
            </Box>

            {deleteError && (
                <Alert severity="error" onClose={() => setDeleteError(null)} sx={{ mb: 2 }}>
                    {deleteError}
                </Alert>
            )}

            <ModelRetirementAlert usedBy="workflow" />

            {/* Search */}
            <TextField
                placeholder="Search workflows..."
                variant="outlined"
                size="small"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                sx={{ mb: 2, maxWidth: 400 }}
                InputProps={{
                    startAdornment: (
                        <InputAdornment position="start">
                            <SearchIcon />
                        </InputAdornment>
                    ),
                }}
            />

            {/* Chains Table */}
            <TableContainer component={Paper} sx={{ flex: 1, overflow: 'auto' }}>
                <Table stickyHeader>
                    <TableHead>
                        <TableRow>
                            <TableCell>Name</TableCell>
                            <TableCell>Description</TableCell>
                            <TableCell>Status</TableCell>
                            <TableCell align="center">Nodes</TableCell>
                            <TableCell align="center">Executions</TableCell>
                            <TableCell>Last Executed</TableCell>
                            <TableCell align="right">Actions</TableCell>
                        </TableRow>
                    </TableHead>
                    <TableBody>
                        {isLoading ? (
                            <TableRow>
                                <TableCell colSpan={7} align="center">
                                    Loading workflows...
                                </TableCell>
                            </TableRow>
                        ) : filteredChains.length === 0 ? (
                            <TableRow>
                                <TableCell colSpan={7} align="center">
                                    <Box sx={{ py: 4 }}>
                                        <Typography variant="body1" color="text.secondary" gutterBottom>
                                            No workflows found
                                        </Typography>
                                        <Typography variant="body2" color="text.secondary">
                                            {searchQuery
                                                ? 'Try adjusting your search'
                                                : 'Create your first workflow to get started'}
                                        </Typography>
                                    </Box>
                                </TableCell>
                            </TableRow>
                        ) : (
                            filteredChains.map((chain) => (
                                <TableRow
                                    key={chain.id}
                                    hover
                                    sx={{ cursor: 'pointer' }}
                                    onClick={() => navigate(`/chains/${chain.id}`)}
                                >
                                    <TableCell>
                                        <Typography variant="body1" fontWeight="medium">
                                            {chain.name}
                                        </Typography>
                                    </TableCell>
                                    <TableCell>
                                        <Typography variant="body2" color="text.secondary" noWrap>
                                            {chain.description || '-'}
                                        </Typography>
                                    </TableCell>
                                    <TableCell>
                                        <Chip
                                            label={chain.status}
                                            size="small"
                                            color={getStatusColor(chain.status) as any}
                                        />
                                    </TableCell>
                                    <TableCell align="center">{chain.node_count}</TableCell>
                                    <TableCell align="center">{chain.execution_count}</TableCell>
                                    <TableCell>
                                        {chain.last_executed_at
                                            ? new Date(chain.last_executed_at).toLocaleString()
                                            : 'Never'}
                                    </TableCell>
                                    <TableCell align="right" onClick={(e) => e.stopPropagation()}>
                                        <FormControlLabel
                                            control={
                                                <Switch
                                                    checked={chain.status === ChainStatus.ACTIVE}
                                                    onChange={(e) => handleToggleStatus(chain, e)}
                                                    size="small"
                                                    color="success"
                                                />
                                            }
                                            label={chain.status === ChainStatus.ACTIVE ? 'Active' : 'Draft'}
                                            labelPlacement="start"
                                            sx={{ mr: 2 }}
                                        />
                                        <IconButton
                                            size="small"
                                            onClick={() => navigate(`/chains/${chain.id}`)}
                                            title="View/Edit"
                                        >
                                            <EditIcon fontSize="small" />
                                        </IconButton>
                                        <PermissionGuard permission={ACCESS.workflows.manage}>
                                            <IconButton
                                                size="small"
                                                onClick={() => handleDeleteChain(chain.id, chain.name)}
                                                title="Delete"
                                                color="error"
                                            >
                                                <DeleteIcon fontSize="small" />
                                            </IconButton>
                                        </PermissionGuard>
                                    </TableCell>
                                </TableRow>
                            ))
                        )}
                    </TableBody>
                </Table>
            </TableContainer>

            {/* Create Chain Dialog */}
            <Dialog open={createDialogOpen} onClose={() => setCreateDialogOpen(false)} maxWidth="sm" fullWidth>
                <DialogTitle>Create New Workflow</DialogTitle>
                <DialogContent>
                    <TextField
                        autoFocus
                        margin="dense"
                        label="Workflow Name"
                        fullWidth
                        variant="outlined"
                        value={newChainName}
                        onChange={(e) => setNewChainName(e.target.value)}
                        sx={{ mb: 2 }}
                    />
                    <TextField
                        margin="dense"
                        label="Description (optional)"
                        fullWidth
                        variant="outlined"
                        multiline
                        rows={3}
                        value={newChainDescription}
                        onChange={(e) => setNewChainDescription(e.target.value)}
                    />
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setCreateDialogOpen(false)}>Cancel</Button>
                    <Button
                        onClick={handleCreateChain}
                        variant="contained"
                        disabled={!newChainName.trim() || createMutation.isPending}
                    >
                        {createMutation.isPending ? 'Creating...' : 'Create'}
                    </Button>
                </DialogActions>
            </Dialog>
        </Box>
    )
}

export default ChainWorkspace
