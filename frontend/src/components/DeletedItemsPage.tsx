import React from 'react'
import { useNavigate } from 'react-router-dom'
import {
    Alert, Box, Button, CircularProgress, IconButton, Paper, Table, TableBody, TableCell, TableContainer,
    TableHead, TableRow, Typography,
} from '@mui/material'
import { ArrowBack as BackIcon } from '@mui/icons-material'
import { errorMessage } from '../hooks/useMCPServers'

export interface DeletedItem {
    id: string
    name: string
    description?: string | null
    deleted_at: string
}

interface DeletedItemsPageProps<T extends DeletedItem> {
    /** What the page lists, such as "workflows". */
    kind: string
    backTo: string
    explanation: string
    items?: T[]
    loadError: unknown
    restoreError: unknown
    onCloseError: () => void
    message: string | null
    onCloseMessage: () => void
    detailsHeading: string
    details: (item: T) => React.ReactNode
    actions: (item: T) => React.ReactNode
}

/** A list of deleted workflows or agents that can be restored. */
function DeletedItemsPage<T extends DeletedItem>({
    kind, backTo, explanation, items, loadError, restoreError, onCloseError, message, onCloseMessage,
    detailsHeading, details, actions,
}: DeletedItemsPageProps<T>) {
    const navigate = useNavigate()

    return (
        <Box sx={{ p: 3, height: '100%', overflow: 'auto' }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 3 }}>
                <IconButton onClick={() => navigate(backTo)} aria-label={`Back to ${kind}`}>
                    <BackIcon />
                </IconButton>
                <Box>
                    <Typography variant="h4">Deleted {kind}</Typography>
                    <Typography variant="body2" color="text.secondary">{explanation}</Typography>
                </Box>
            </Box>

            {message && (
                <Alert
                    severity="success"
                    onClose={onCloseMessage}
                    sx={{ mb: 2 }}
                >
                    {message}
                </Alert>
            )}
            {!!restoreError && (
                <Alert severity="error" onClose={onCloseError} sx={{ mb: 2 }}>
                    {errorMessage(restoreError, 'Could not restore it')}
                </Alert>
            )}

            {loadError ? (
                <Alert severity="error">{errorMessage(loadError, `Could not load the deleted ${kind}`)}</Alert>
            ) : !items ? (
                <CircularProgress />
            ) : items.length === 0 ? (
                <Paper sx={{ p: 4, textAlign: 'center' }}>
                    <Typography color="text.secondary" gutterBottom>No deleted {kind}</Typography>
                    <Button onClick={() => navigate(backTo)}>Back to {kind}</Button>
                </Paper>
            ) : (
                <TableContainer component={Paper}>
                    <Table>
                        <TableHead>
                            <TableRow>
                                <TableCell>Name</TableCell>
                                <TableCell>{detailsHeading}</TableCell>
                                <TableCell>Deleted</TableCell>
                                <TableCell align="right">Actions</TableCell>
                            </TableRow>
                        </TableHead>
                        <TableBody>
                            {items.map(item => (
                                <TableRow key={item.id}>
                                    <TableCell>
                                        <Typography fontWeight="medium">{item.name}</Typography>
                                        {item.description && (
                                            <Typography variant="body2" color="text.secondary">{item.description}</Typography>
                                        )}
                                    </TableCell>
                                    <TableCell>{details(item)}</TableCell>
                                    <TableCell>{new Date(item.deleted_at).toLocaleString()}</TableCell>
                                    <TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>{actions(item)}</TableCell>
                                </TableRow>
                            ))}
                        </TableBody>
                    </Table>
                </TableContainer>
            )}
        </Box>
    )
}

export default DeletedItemsPage
