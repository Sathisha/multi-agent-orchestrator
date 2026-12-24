
import React, { useState } from 'react'
import {
    Box, Typography, Button, Card, CardContent, Grid, Dialog, DialogTitle, DialogContent,
    DialogActions, TextField, CircularProgress, IconButton, Chip, Paper,
    Tab, Tabs, List, ListItem, Switch, FormControlLabel,
    TableContainer, Table, TableHead, TableRow, TableCell, TableBody,
    Select, MenuItem, FormControl, InputLabel, Alert
} from '@mui/material'
import {
    Add as AddIcon,
    Delete as DeleteIcon,
    Description as PdfIcon,
    Language as WebIcon,
    Search as SearchIcon,
    CloudUpload as UploadIcon,
    Lock as LockIcon
} from '@mui/icons-material'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
    getRAGSources, addWebsiteSource, uploadPDFSource, deleteRAGSource, queryRAG,
    RAGSource, updateSourceVisibility, getSourceRoles, assignRoleToSource, removeRoleFromSource, SourceRoleResponse
} from '../api/rag'
import { getRoles, Role } from '../api/roles'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import { useAuth } from '../context/AuthContext'
import { errorMessage } from '../utils/errors'

interface TabPanelProps {
    children?: React.ReactNode;
    index: number;
    value: number;
}

function CustomTabPanel(props: TabPanelProps) {
    const { children, value, index, ...other } = props;

    return (
        <div
            role="tabpanel"
            hidden={value !== index}
            id={`simple-tabpanel-${index}`}
            aria-labelledby={`simple-tab-${index}`}
            {...other}
        >
            {value === index && (
                <Box sx={{ p: 3 }}>
                    {children}
                </Box>
            )}
        </div>
    );
}

const RAGWorkspace: React.FC = () => {
    const queryClient = useQueryClient()
    const { user, hasPermission } = useAuth()
    const canQuery = hasPermission(ACCESS.agents.execute)
    const [addDialogOpen, setAddDialogOpen] = useState(false)
    const [tabValue, setTabValue] = useState(0)
    const [websiteUrl, setWebsiteUrl] = useState('')
    const [websiteName, setWebsiteName] = useState('')
    const [pdfFile, setPdfFile] = useState<File | null>(null)
    const [isPublic, setIsPublic] = useState(false)

    // RBAC State
    const [manageAccessOpen, setManageAccessOpen] = useState(false)
    const [selectedSourceForAccess, setSelectedSourceForAccess] = useState<RAGSource | null>(null)
    const [selectedRole, setSelectedRole] = useState('')
    const [selectedAccessType, setSelectedAccessType] = useState<SourceRoleResponse['access_type']>('view')

    const [testQuery, setTestQuery] = useState('')

    const { data: sources, isLoading, error: loadError } = useQuery({ queryKey: ['rag-sources'], queryFn: getRAGSources })
    const { data: availableRoles } = useQuery<Role[]>({
        queryKey: ['roles'],
        queryFn: getRoles,
        enabled: manageAccessOpen,
    })

    // Fetch roles for selected source
    const { data: sourceRoles, isLoading: sourceRolesLoading, error: sourceRolesError } = useQuery({
        queryKey: ['source-roles', selectedSourceForAccess?.id],
        queryFn: () => getSourceRoles(selectedSourceForAccess!.id),
        enabled: !!selectedSourceForAccess,
    })

    const addWebsiteMutation = useMutation({
        mutationFn: addWebsiteSource,
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['rag-sources'] })
            setAddDialogOpen(false)
            setWebsiteUrl('')
            setWebsiteName('')
            setIsPublic(false)
        },
    })

    const uploadPdfMutation = useMutation({
        mutationFn: ({ file, name, isPublic }: { file: File, name: string, isPublic: boolean }) => uploadPDFSource(file, name, isPublic),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['rag-sources'] })
            setAddDialogOpen(false)
            setPdfFile(null)
            setIsPublic(false)
        },
    })

    const deleteMutation = useMutation({
        mutationFn: deleteRAGSource,
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['rag-sources'] })
        },
    })

    const queryMutation = useMutation({
        mutationFn: (query: string) => queryRAG(query),
    })

    const visibilityMutation = useMutation({
        mutationFn: ({ id, isPublic }: { id: string, isPublic: boolean }) => updateSourceVisibility(id, isPublic),
        onSuccess: (source) => {
            queryClient.invalidateQueries({ queryKey: ['rag-sources'] })
            setSelectedSourceForAccess(prev => prev?.id === source.id ? { ...prev, is_public: source.is_public } : prev)
        },
    })

    const assignRoleMutation = useMutation({
        mutationFn: ({ roleId, accessType }: { roleId: string, accessType: SourceRoleResponse['access_type'] }) =>
            assignRoleToSource(selectedSourceForAccess!.id, roleId, accessType),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['source-roles', selectedSourceForAccess?.id] })
            setSelectedRole('')
        },
    })

    const removeRoleMutation = useMutation({
        mutationFn: (roleId: string) => removeRoleFromSource(selectedSourceForAccess!.id, roleId),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['source-roles', selectedSourceForAccess?.id] })
        },
    })

    const handleAddWebsite = () => {
        if (websiteUrl && websiteName) {
            addWebsiteMutation.mutate({ name: websiteName, url: websiteUrl, is_public: isPublic })
        }
    }

    const handleUploadPdf = () => {
        if (pdfFile) {
            uploadPdfMutation.mutate({ file: pdfFile, name: pdfFile.name, isPublic })
        }
    }

    const handleDelete = (id: string) => {
        if (window.confirm('Delete this source?')) {
            deleteMutation.mutate(id)
        }
    }

    const handleTestQuery = () => {
        if (testQuery.trim() && canQuery && !queryMutation.isPending) {
            queryMutation.mutate(testQuery.trim())
        }
    }

    const handleOpenAdd = () => {
        addWebsiteMutation.reset()
        uploadPdfMutation.reset()
        setAddDialogOpen(true)
    }

    const accessMutations = [visibilityMutation, assignRoleMutation, removeRoleMutation]
    const accessError = accessMutations.find(mutation => mutation.isError)?.error ?? sourceRolesError

    const handleManageAccess = (source: RAGSource) => {
        setSelectedSourceForAccess(source)
        setSelectedRole('')
        accessMutations.forEach(mutation => mutation.reset())
        setManageAccessOpen(true)
    }

    const handleVisibilityToggle = (id: string, checked: boolean) => {
        visibilityMutation.mutate({ id, isPublic: checked })
    }

    const handleAssignRole = () => {
        if (selectedSourceForAccess && selectedRole) {
            assignRoleMutation.mutate({ roleId: selectedRole, accessType: selectedAccessType })
        }
    }

    const handleRemoveRole = (roleId: string) => {
        if (window.confirm('Remove access for this role?')) {
            removeRoleMutation.mutate(roleId)
        }
    }

    return (
        <Box sx={{ p: 3, height: '100%', overflow: 'auto', bgcolor: '#1e1e1e' }}>
            <Box sx={{ display: 'flex', justifyContent: 'space-between', mb: 3 }}>
                <Typography variant="h4" sx={{ color: '#cccccc' }}>
                    Knowledge Base (RAG)
                </Typography>
                <PermissionGuard permission={ACCESS.knowledge.manage}>
                    <Button
                        variant="contained"
                        startIcon={<AddIcon />}
                        onClick={handleOpenAdd}
                        sx={{ bgcolor: '#007acc' }}
                    >
                        Add Source
                    </Button>
                </PermissionGuard>
            </Box>

            <Grid container spacing={3}>
                {/* Sources List */}
                <Grid item xs={12} md={8}>
                    <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                        Data Sources
                    </Typography>
                    {loadError && (
                        <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(loadError, 'Could not load the sources')}</Alert>
                    )}
                    {deleteMutation.isError && (
                        <Alert severity="error" sx={{ mb: 2 }} onClose={() => deleteMutation.reset()}>
                            {errorMessage(deleteMutation.error, 'Could not delete the source')}
                        </Alert>
                    )}
                    {isLoading ? (
                        <CircularProgress />
                    ) : (
                        <Grid container spacing={2}>
                            {sources?.map((source) => (
                                <Grid item xs={12} sm={6} key={source.id}>
                                    <Card sx={{ bgcolor: '#252526', border: '1px solid #2d2d30' }}>
                                        <CardContent>
                                            <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                                                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                                                    {source.source_type === 'website' ?
                                                        <WebIcon sx={{ color: '#4ec9b0' }} /> :
                                                        <PdfIcon sx={{ color: '#ce9178' }} />
                                                    }
                                                    <Typography variant="subtitle1" sx={{ color: '#cccccc' }}>
                                                        {source.name}
                                                    </Typography>
                                                </Box>
                                                {/* The server lets only the owner change or delete a source. */}
                                                {source.owner_id === user?.id && <PermissionGuard permission={ACCESS.knowledge.manage}>
                                                    <Box>
                                                        <IconButton size="small" aria-label="Manage access" title="Manage access" onClick={() => handleManageAccess(source)} sx={{ color: '#969696' }}>
                                                            <LockIcon />
                                                        </IconButton>
                                                        <IconButton size="small" aria-label="Delete source" onClick={() => handleDelete(source.id)} sx={{ color: '#f48771' }}>
                                                            <DeleteIcon />
                                                        </IconButton>
                                                    </Box>
                                                </PermissionGuard>}
                                            </Box>
                                            <Typography variant="body2" sx={{ color: '#969696', mt: 1, wordBreak: 'break-all' }}>
                                                {source.content_source}
                                            </Typography>
                                            <Box sx={{ mt: 2, display: 'flex', alignItems: 'center', gap: 1 }}>
                                                <Chip
                                                    label={source.status}
                                                    size="small"
                                                    color={source.status === 'completed' ? 'success' : source.status === 'failed' ? 'error' : 'default'}
                                                    variant="outlined"
                                                />
                                                <Typography variant="caption" sx={{ color: '#569cd6' }}>
                                                    {new Date(source.created_at).toLocaleDateString()}
                                                </Typography>
                                                {source.is_public && <Chip label="public" size="small" variant="outlined" />}
                                            </Box>
                                            {source.status === 'failed' && (
                                                <Typography variant="body2" sx={{ color: '#f48771', mt: 1, wordBreak: 'break-word' }}>
                                                    {source.processing_metadata?.error || 'The content could not be processed.'}
                                                </Typography>
                                            )}
                                        </CardContent>
                                    </Card>
                                </Grid>
                            ))}
                            {sources?.length === 0 && (
                                <Grid item xs={12}>
                                    <Paper sx={{ p: 4, textAlign: 'center', bgcolor: '#252526', color: '#969696' }}>
                                        No sources added yet.
                                    </Paper>
                                </Grid>
                            )}
                        </Grid>
                    )}
                </Grid>



                {/* Test Query Section */}
                <Grid item xs={12} md={4}>
                    <Paper sx={{ p: 2, bgcolor: '#252526', border: '1px solid #2d2d30', height: '100%' }}>
                        <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>
                            Test Retrieval
                        </Typography>
                        <Box sx={{ display: 'flex', gap: 1, mb: 2 }}>
                            <TextField
                                fullWidth
                                size="small"
                                placeholder="Ask a question..."
                                value={testQuery}
                                onChange={(e) => setTestQuery(e.target.value)}
                                onKeyPress={(e) => e.key === 'Enter' && handleTestQuery()}
                            />
                            <PermissionGuard permission={ACCESS.agents.execute}>
                                <IconButton aria-label="Search" onClick={handleTestQuery} disabled={queryMutation.isPending} sx={{ color: '#007acc' }}>
                                    <SearchIcon />
                                </IconButton>
                            </PermissionGuard>
                        </Box>

                        {queryMutation.isPending && <CircularProgress size={20} />}

                        {queryMutation.isError && (
                            <Alert severity="error">{errorMessage(queryMutation.error, 'The search failed')}</Alert>
                        )}
                        {queryMutation.data?.length === 0 && (
                            <Typography variant="body2" sx={{ color: '#969696' }}>Nothing found in your sources.</Typography>
                        )}

                        <List sx={{ overflow: 'auto', maxHeight: 500 }}>
                            {queryMutation.data?.map((result, idx) => (
                                <ListItem key={idx} sx={{ flexDirection: 'column', alignItems: 'flex-start', borderBottom: '1px solid #333' }}>
                                    <Typography variant="subtitle2" sx={{ color: '#4ec9b0' }}>
                                        Score: {result.score.toFixed(3)}
                                    </Typography>
                                    <Typography variant="body2" sx={{ color: '#cccccc', mt: 0.5 }}>
                                        {result.content}
                                    </Typography>
                                    {result.metadata && (
                                        <Typography variant="caption" sx={{ color: '#569cd6', mt: 0.5 }}>
                                            Source: {result.metadata.source_name}
                                        </Typography>
                                    )}
                                </ListItem>
                            ))}
                        </List>
                    </Paper>
                </Grid>
            </Grid>

            {/* Add Source Dialog */}
            <Dialog open={addDialogOpen} onClose={() => setAddDialogOpen(false)} maxWidth="sm" fullWidth>
                <DialogTitle sx={{ bgcolor: '#252526', color: '#cccccc' }}>Add New Source</DialogTitle>
                <DialogContent sx={{ bgcolor: '#1e1e1e', p: 0 }}>
                    <Tabs value={tabValue} onChange={(_, v) => setTabValue(v)} sx={{ borderBottom: 1, borderColor: '#333' }}>
                        <Tab label="Website" sx={{ color: '#969696' }} />
                        <Tab label="PDF Document" sx={{ color: '#969696' }} />
                    </Tabs>

                    <Box sx={{ p: 2, borderBottom: '1px solid #333' }}>
                        <FormControlLabel
                            control={
                                <Switch
                                    checked={isPublic}
                                    onChange={(e) => setIsPublic(e.target.checked)}
                                    color="secondary"
                                />
                            }
                            label={
                                <Box>
                                    <Typography variant="body2" sx={{ color: '#e1e1e1' }}>Make Public</Typography>
                                    <Typography variant="caption" sx={{ color: '#969696' }}>Visible to all users for viewing</Typography>
                                </Box>
                            }
                        />
                    </Box>

                    <CustomTabPanel value={tabValue} index={0}>
                        {addWebsiteMutation.isError && (
                            <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(addWebsiteMutation.error, 'Could not add the website')}</Alert>
                        )}
                        <TextField
                            fullWidth
                            label="Name"
                            value={websiteName}
                            onChange={(e) => setWebsiteName(e.target.value)}
                            sx={{ mb: 2 }}
                        />
                        <TextField
                            fullWidth
                            label="URL"
                            value={websiteUrl}
                            onChange={(e) => setWebsiteUrl(e.target.value)}
                            placeholder="https://example.com"
                        />
                        <Box sx={{ mt: 3, display: 'flex', justifyContent: 'flex-end' }}>
                            <Button
                                variant="contained"
                                onClick={handleAddWebsite}
                                disabled={addWebsiteMutation.isPending || !websiteUrl || !websiteName}
                            >
                                {addWebsiteMutation.isPending ? 'Processing...' : 'Add Website'}
                            </Button>
                        </Box>
                    </CustomTabPanel>

                    <CustomTabPanel value={tabValue} index={1}>
                        {uploadPdfMutation.isError && (
                            <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(uploadPdfMutation.error, 'Could not upload the file')}</Alert>
                        )}
                        <Button
                            variant="outlined"
                            component="label"
                            fullWidth
                            startIcon={<UploadIcon />}
                            sx={{ mb: 2, height: 100, borderStyle: 'dashed' }}
                        >
                            {pdfFile ? pdfFile.name : 'Click to Upload PDF'}
                            <input
                                type="file"
                                hidden
                                accept="application/pdf"
                                aria-label="PDF file"
                                onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
                            />
                        </Button>
                        <Box sx={{ mt: 3, display: 'flex', justifyContent: 'flex-end' }}>
                            <Button
                                variant="contained"
                                onClick={handleUploadPdf}
                                disabled={uploadPdfMutation.isPending || !pdfFile}
                            >
                                {uploadPdfMutation.isPending ? 'Uploading...' : 'Upload & Process'}
                            </Button>
                        </Box>
                    </CustomTabPanel>
                </DialogContent>
            </Dialog>

            {/* Manage Access Dialog */}
            <Dialog open={manageAccessOpen} onClose={() => setManageAccessOpen(false)} maxWidth="md" fullWidth>
                <DialogTitle sx={{ bgcolor: '#252526', color: '#cccccc' }}>Manage Access: {selectedSourceForAccess?.name}</DialogTitle>
                <DialogContent sx={{ bgcolor: '#1e1e1e', p: 3 }}>
                    {accessError && (
                        <Alert severity="error" sx={{ mb: 2 }}>{errorMessage(accessError, 'Could not change the access')}</Alert>
                    )}
                    {/* Visibility Toggle */}
                    <Paper sx={{ p: 2, mb: 3, bgcolor: '#252526', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <Box>
                            <Typography variant="subtitle1" sx={{ color: '#e1e1e1' }}>Public Access</Typography>
                            <Typography variant="body2" sx={{ color: '#969696' }}>
                                Show this source to every user
                            </Typography>
                        </Box>
                        <Switch
                            checked={selectedSourceForAccess?.is_public || false}
                            disabled={visibilityMutation.isPending}
                            inputProps={{ 'aria-label': 'Public Access' }}
                            onChange={(e) => handleVisibilityToggle(selectedSourceForAccess!.id, e.target.checked)}
                            color="success"
                        />
                    </Paper>

                    <Typography variant="h6" sx={{ color: '#cccccc', mb: 2 }}>Role-Based Access</Typography>

                    {/* Add Role Form */}
                    <Box sx={{ display: 'flex', gap: 2, mb: 3, alignItems: 'flex-end' }}>
                        <FormControl fullWidth size="small">
                            <InputLabel id="access-role-label">Select Role</InputLabel>
                            <Select
                                labelId="access-role-label"
                                value={selectedRole}
                                label="Select Role"
                                onChange={(e) => setSelectedRole(e.target.value)}
                            >
                                {availableRoles?.map((role) => (
                                    <MenuItem key={role.id} value={role.id}>{role.name}</MenuItem>
                                ))}
                            </Select>
                        </FormControl>
                        <FormControl sx={{ minWidth: 150 }} size="small">
                            <InputLabel id="access-type-label">Permission</InputLabel>
                            <Select
                                labelId="access-type-label"
                                value={selectedAccessType}
                                label="Permission"
                                onChange={(e) => setSelectedAccessType(e.target.value as SourceRoleResponse['access_type'])}
                            >
                                <MenuItem value="view">View</MenuItem>
                                <MenuItem value="query">Query</MenuItem>
                                <MenuItem value="modify">Modify</MenuItem>
                            </Select>
                        </FormControl>
                        <Button
                            variant="contained"
                            onClick={handleAssignRole}
                            disabled={!selectedRole || assignRoleMutation.isPending}
                        >
                            Add
                        </Button>
                    </Box>

                    {/* Roles List */}
                    <TableContainer component={Paper} sx={{ bgcolor: '#252526' }}>
                        <Table size="small">
                            <TableHead>
                                <TableRow>
                                    <TableCell sx={{ color: '#969696' }}>Role</TableCell>
                                    <TableCell sx={{ color: '#969696' }}>Access</TableCell>
                                    <TableCell sx={{ color: '#969696' }} align="right">Action</TableCell>
                                </TableRow>
                            </TableHead>
                            <TableBody>
                                {sourceRolesLoading ? (
                                    <TableRow><TableCell colSpan={3} align="center"><CircularProgress size={20} /></TableCell></TableRow>
                                ) : sourceRoles?.length === 0 ? (
                                    <TableRow><TableCell colSpan={3} align="center" sx={{ color: '#666' }}>No specific roles assigned</TableCell></TableRow>
                                ) : (
                                    sourceRoles?.map((role) => (
                                        <TableRow key={`${role.role_id}-${role.access_type}`}>
                                            <TableCell sx={{ color: '#e1e1e1' }}>{role.role_name}</TableCell>
                                            <TableCell>
                                                <Chip
                                                    label={role.access_type}
                                                    size="small"
                                                    color={role.access_type === 'modify' ? 'warning' : 'default'}
                                                    variant="outlined"
                                                />
                                            </TableCell>
                                            <TableCell align="right">
                                                <IconButton
                                                    size="small"
                                                    aria-label={`Remove ${role.role_name}`}
                                                    onClick={() => handleRemoveRole(role.role_id)}
                                                    sx={{ color: '#f48771' }}
                                                >
                                                    <DeleteIcon fontSize="small" />
                                                </IconButton>
                                            </TableCell>
                                        </TableRow>
                                    ))
                                )}
                            </TableBody>
                        </Table>
                    </TableContainer>

                </DialogContent>
                <DialogActions sx={{ bgcolor: '#252526' }}>
                    <Button onClick={() => setManageAccessOpen(false)}>Close</Button>
                </DialogActions>
            </Dialog>

        </Box >
    )
}

export default RAGWorkspace
