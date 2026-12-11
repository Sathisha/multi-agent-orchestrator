import React, { useState, useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
    Box,
    Typography,
    Paper,
    TextField,
    IconButton,
    List,
    ListItemText,
    ListItemButton,
    Divider,
    Avatar,
    CircularProgress,
    Button,
    Select,
    MenuItem,
    FormControl,
    InputLabel,
    Dialog,
    DialogTitle,
    DialogContent,
    DialogActions,
    useTheme
} from '@mui/material'
import {
    Send as SendIcon,
    Add as AddIcon,
    Chat as ChatIcon,
    Person as PersonIcon,
    SmartToy as BotIcon,
    Menu as MenuIcon,
    ArrowBack as ArrowBackIcon
} from '@mui/icons-material'
import ReactMarkdown from 'react-markdown'
import { listSessions, createSession, getSession, sendMessage } from '../api/chat'
import { listChains } from '../api/chains'
import { getModels } from '../api/llmModels'
import BlockedRunNotice from '../components/guardrails/BlockedRunNotice'
import AwaitingApprovalNotice from '../components/approvals/AwaitingApprovalNotice'
import { isAwaitingApprovalRecord } from '../utils/approvals'
import { isBlockedRecord } from '../utils/guardrails'
import PermissionGuard from '../components/PermissionGuard'
import { ACCESS } from '../auth/permissions'
import { usePermissions } from '../hooks/usePermissions'

const ChatWorkspace: React.FC = () => {
    const theme = useTheme()
    const queryClient = useQueryClient()
    const { hasPermission } = usePermissions()
    const canExecute = hasPermission(ACCESS.chat.execute)
    const [searchParams, setSearchParams] = useSearchParams()

    // State
    const [selectedSessionId, setSelectedSessionId] = useState<string | null>(null)
    const [inputMessage, setInputMessage] = useState('')
    const [isSidebarOpen, setIsSidebarOpen] = useState(true)
    const [createDialogOpen, setCreateDialogOpen] = useState(false)
    const [selectedChainId, setSelectedChainId] = useState<string>('')
    const [selectedModelId, setSelectedModelId] = useState<string>('')
    const [optimisticMessage, setOptimisticMessage] = useState<string | null>(null)
    const messagesEndRef = useRef<HTMLDivElement | null>(null)
    const inputRef = useRef<HTMLInputElement>(null)

    // Queries
    const { data: sessions = [], isLoading: isLoadingSessions } = useQuery({
        queryKey: ['chatSessions'],
        queryFn: () => listSessions(),
    })

    const { data: chains = [] } = useQuery({
        queryKey: ['chains'],
        queryFn: () => listChains(),
    })

    const { data: llmModels = [] } = useQuery({
        queryKey: ['llmModels'],
        queryFn: getModels,
    })

    const { data: currentSession } = useQuery({
        queryKey: ['chatSession', selectedSessionId],
        queryFn: () => selectedSessionId ? getSession(selectedSessionId) : Promise.resolve(null),
        enabled: !!selectedSessionId,
        // Poll only while the last reply says a tool call waits for approval;
        // the answer is posted to the session once someone decides.
        refetchInterval: (query) => {
            const messages = (query.state.data as any)?.messages || []
            const last = messages[messages.length - 1]
            return isAwaitingApprovalRecord(last?.message_metadata) ? 5000 : false
        },
    })

    // Mutations
    const createSessionMutation = useMutation({
        mutationFn: (payload: any) => createSession(payload),
        onSuccess: (newSession) => {
            queryClient.invalidateQueries({ queryKey: ['chatSessions'] })
            setSelectedSessionId(newSession.id)
            setCreateDialogOpen(false)
        },
    })

    const sendMessageMutation = useMutation({
        mutationFn: (content: string) => sendMessage(selectedSessionId!, { content, role: 'user' }), // Valid role
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ['chatSession', selectedSessionId] })
            setOptimisticMessage(null) // Clear optimistic message
        },
        onError: () => {
            setOptimisticMessage(null) // Clear on error too
        },
    })

    // Effect to scroll to bottom
    useEffect(() => {
        messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    }, [currentSession?.messages, sendMessageMutation.isPending])

    // Effect to refocus input after sending
    useEffect(() => {
        if (!sendMessageMutation.isPending && inputRef.current) {
            // Small timeout to ensure the disabled state is removed before focusing
            setTimeout(() => {
                inputRef.current?.focus()
            }, 50)
        }
    }, [sendMessageMutation.isPending])

    // Effect to check URL param
    useEffect(() => {
        const sid = searchParams.get('session_id')
        if (sid) {
            setSelectedSessionId(sid)
        }
    }, [searchParams])

    useEffect(() => {
        if (selectedSessionId) {
            setSearchParams({ session_id: selectedSessionId })
        }
    }, [selectedSessionId, setSearchParams])

    const handleSendMessage = () => {
        if (!inputMessage.trim() || !selectedSessionId) return

        // Store message for optimistic display
        const messageToSend = inputMessage
        setOptimisticMessage(messageToSend)

        // Clear input immediately for better UX
        setInputMessage('')

        // Send the message
        sendMessageMutation.mutate(messageToSend)
    }

    const handleKeyPress = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            handleSendMessage()
        }
    }

    const handleCreateSession = () => {
        if (selectedChainId) {
            // Find the selected model object to get config details
            const selectedModel = llmModels.find((m: any) => m.id === selectedModelId)

            const payload: any = { chain_id: selectedChainId }

            if (selectedModel) {
                payload.metadata = {
                    model_override: {
                        model_name: selectedModel.name,
                        llm_provider: selectedModel.provider,
                        api_base: selectedModel.api_base
                    }
                }
            }

            createSessionMutation.mutate(payload)
        }
    }

    return (
        <Box sx={{ display: 'flex', height: '100vh', overflow: 'hidden', bgcolor: 'background.default' }}>
            {/* Sidebar */}
            <Box
                sx={{
                    width: isSidebarOpen ? 300 : 0,
                    flexShrink: 0,
                    transition: 'width 0.3s',
                    overflow: 'hidden',
                    borderRight: 1,
                    borderColor: 'divider',
                    display: 'flex',
                    flexDirection: 'column',
                    bgcolor: 'background.paper'
                }}
            >
                <Box sx={{ p: 2, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <Typography variant="h6" fontWeight="bold">Chats</Typography>
                    <PermissionGuard permission={ACCESS.chat.execute}>
                        <IconButton size="small" onClick={() => setCreateDialogOpen(true)} color="primary">
                            <AddIcon />
                        </IconButton>
                    </PermissionGuard>
                </Box>
                <Divider />

                <List sx={{ flex: 1, overflow: 'auto' }}>
                    {isLoadingSessions ? (
                        <Box sx={{ display: 'flex', justifyContent: 'center', p: 2 }}>
                            <CircularProgress size={24} />
                        </Box>
                    ) : sessions.length === 0 ? (
                        <Typography variant="body2" color="text.secondary" sx={{ p: 2, textAlign: 'center' }}>
                            No chats yet
                        </Typography>
                    ) : (
                        sessions.map((session) => (
                            <ListItemButton
                                key={session.id}
                                selected={selectedSessionId === session.id}
                                onClick={() => setSelectedSessionId(session.id)}
                            >
                                <ListItemText
                                    primary={session.title}
                                    secondary={new Date(session.updated_at || session.created_at).toLocaleDateString()}
                                    primaryTypographyProps={{ noWrap: true }}
                                />
                            </ListItemButton>
                        ))
                    )}
                </List>
            </Box>

            {/* Main Chat Area */}
            <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', height: '100%', position: 'relative' }}>
                {/* Header */}
                <Box sx={{
                    p: 2,
                    borderBottom: 1,
                    borderColor: 'divider',
                    display: 'flex',
                    alignItems: 'center',
                    bgcolor: 'background.paper'
                }}>
                    <IconButton onClick={() => setIsSidebarOpen(!isSidebarOpen)} sx={{ mr: 2 }}>
                        {isSidebarOpen ? <ArrowBackIcon /> : <MenuIcon />}
                    </IconButton>
                    <Typography variant="h6">
                        {currentSession?.title || 'Select a chat'}
                    </Typography>
                </Box>

                {/* Messages */}
                {selectedSessionId ? (
                    <Box sx={{ flex: 1, overflow: 'auto', p: 3, display: 'flex', flexDirection: 'column', gap: 2 }}>
                        {/* Render existing messages */}
                        {currentSession?.messages.map((msg) => (
                            <Box
                                key={msg.id}
                                sx={{
                                    display: 'flex',
                                    justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start',
                                    alignItems: 'flex-start',
                                    gap: 1
                                }}
                            >
                                {msg.role !== 'user' && (
                                    <Avatar sx={{ bgcolor: theme.palette.primary.main, width: 32, height: 32 }}>
                                        <BotIcon fontSize="small" />
                                    </Avatar>
                                )}
                                <Paper
                                    elevation={1}
                                    sx={{
                                        p: 2,
                                        maxWidth: '70%',
                                        bgcolor: msg.role === 'user' ? theme.palette.primary.dark : theme.palette.background.paper,
                                        color: msg.role === 'user' ? '#fff' : 'text.primary',
                                        borderRadius: 2
                                    }}
                                >
                                    {isBlockedRecord(msg.message_metadata) ? (
                                        <BlockedRunNotice source={msg.message_metadata} errorMessage={msg.content} dense />
                                    ) : isAwaitingApprovalRecord(msg.message_metadata)
                                        && msg.id === currentSession?.messages?.[currentSession.messages.length - 1]?.id ? (
                                        <AwaitingApprovalNotice source={msg.message_metadata} dense />
                                    ) : (
                                        <ReactMarkdown>{msg.content}</ReactMarkdown>
                                    )}
                                </Paper>
                                {msg.role === 'user' && (
                                    <Avatar sx={{ bgcolor: theme.palette.secondary.main, width: 32, height: 32 }}>
                                        <PersonIcon fontSize="small" />
                                    </Avatar>
                                )}
                            </Box>
                        ))}

                        {/* Optimistic User Message */}
                        {optimisticMessage && (
                            <Box sx={{ display: 'flex', justifyContent: 'flex-end', gap: 1, alignItems: 'flex-start' }}>
                                <Paper
                                    elevation={1}
                                    sx={{
                                        p: 2,
                                        maxWidth: '70%',
                                        bgcolor: theme.palette.primary.dark,
                                        color: '#fff',
                                        borderRadius: 2,
                                        opacity: 0.8
                                    }}
                                >
                                    <ReactMarkdown>{optimisticMessage}</ReactMarkdown>
                                </Paper>
                                <Avatar sx={{ bgcolor: theme.palette.secondary.main, width: 32, height: 32 }}>
                                    <PersonIcon fontSize="small" />
                                </Avatar>
                            </Box>
                        )}

                        {/* Loading State */}
                        {sendMessageMutation.isPending && (
                            <Box sx={{ display: 'flex', justifyContent: 'flex-start', gap: 1 }}>
                                <Avatar sx={{ bgcolor: theme.palette.primary.main, width: 32, height: 32 }}>
                                    <BotIcon fontSize="small" />
                                </Avatar>
                                <Paper sx={{ p: 2, bgcolor: theme.palette.background.paper, borderRadius: 2 }}>
                                    <Box sx={{ display: 'flex', gap: 1 }}>
                                        <CircularProgress size={16} />
                                        <Typography variant="body2">Thinking...</Typography>
                                    </Box>
                                </Paper>
                            </Box>
                        )}
                        <div ref={messagesEndRef} />
                    </Box>
                ) : (
                    <Box sx={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', opacity: 0.5 }}>
                        <ChatIcon sx={{ fontSize: 64, mb: 2 }} />
                        <Typography variant="h5">Select a conversation or start a new one</Typography>
                    </Box>
                )}

                {/* Input Area */}
                {selectedSessionId && (
                    <Box sx={{ p: 2, bgcolor: 'background.paper', borderTop: 1, borderColor: 'divider' }}>
                        <Box sx={{ display: 'flex', gap: 1 }}>
                            <TextField
                                fullWidth
                                inputRef={inputRef}
                                variant="outlined"
                                placeholder="Type your message..."
                                value={inputMessage}
                                onChange={(e) => setInputMessage(e.target.value)}
                                onKeyDown={handleKeyPress}
                                disabled={sendMessageMutation.isPending}
                                multiline
                                maxRows={4}
                            />
                            <Button
                                variant="contained"
                                color="primary"
                                onClick={handleSendMessage}
                                disabled={!canExecute || !inputMessage.trim() || sendMessageMutation.isPending}
                                title={canExecute ? undefined : 'Your roles do not allow running agents'}
                                sx={{ minWidth: 'auto', px: 3 }}
                            >
                                <SendIcon />
                            </Button>
                        </Box>
                    </Box>
                )}
            </Box>

            {/* Create Dialog */}
            <Dialog open={createDialogOpen} onClose={() => setCreateDialogOpen(false)} maxWidth="sm" fullWidth>
                <DialogTitle>Start New Chat</DialogTitle>
                <DialogContent>
                    <Typography variant="body2" sx={{ mb: 2 }}>
                        Select a workflow to start chatting with. The workflow must be capable of handling chat input.
                    </Typography>
                    <FormControl fullWidth>
                        <InputLabel>Workflow</InputLabel>
                        <Select
                            value={selectedChainId}
                            label="Workflow"
                            onChange={(e) => setSelectedChainId(e.target.value)}
                        >
                            {chains.map((chain) => (
                                <MenuItem key={chain.id} value={chain.id}>
                                    {chain.name} ({chain.status})
                                </MenuItem>
                            ))}
                        </Select>
                    </FormControl>

                    <FormControl fullWidth sx={{ mt: 2 }}>
                        <InputLabel>LLM Model (Optional)</InputLabel>
                        <Select
                            value={selectedModelId}
                            label="LLM Model (Optional)"
                            onChange={(e) => setSelectedModelId(e.target.value)}
                        >
                            <MenuItem value="">
                                <em>Use workflow default</em>
                            </MenuItem>
                            {llmModels.map((model: any) => (
                                <MenuItem key={model.id} value={model.id}>
                                    {model.name} ({model.provider})
                                </MenuItem>
                            ))}
                        </Select>
                    </FormControl>
                </DialogContent>
                <DialogActions>
                    <Button onClick={() => setCreateDialogOpen(false)}>Cancel</Button>
                    <Button
                        onClick={handleCreateSession}
                        variant="contained"
                        disabled={!selectedChainId || createSessionMutation.isPending}
                    >
                        Start Chat
                    </Button>
                </DialogActions>
            </Dialog>
        </Box>
    )
}

export default ChatWorkspace
