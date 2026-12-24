import React from 'react';
import { Accordion, AccordionDetails, AccordionSummary, Box, Chip, Typography } from '@mui/material';
import { ExpandMore } from '@mui/icons-material';
import ReactMarkdown from 'react-markdown';

import type { Chain, ChainExecution } from '../../types/chain';
import BlockedRunNotice from '../guardrails/BlockedRunNotice';
import { isBlockedRecord } from '../../utils/guardrails';
import { formatRunUsage } from '../../utils/runUsage';

interface NodeOutputsProps {
    execution: ChainExecution;
    /** The workflow's steps, for their names. */
    nodes: Chain['nodes'];
}

const formatDisplayContent = (content: any) => {
    if (!content) return null;

    // Recursive helper to clean strings and objects
    const extractMainContent = (val: any): any => {
        if (typeof val === 'string') {
            const trimmed = val.trim();
            // Check if it's a stringified JSON
            if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
                try {
                    const parsed = JSON.parse(val);
                    return extractMainContent(parsed);
                } catch (e) {
                    return val; // Keep as string if parsing fails
                }
            }
            return val;
        }

        if (typeof val === 'object' && val !== null) {
            // If the object has a clear 'content' field, prioritize it
            if (val.content) return extractMainContent(val.content);
            if (val.text) return extractMainContent(val.text);
            if (val.message) return extractMainContent(val.message);
            if (val.summary && typeof val.summary === 'string') return val.summary;

            // Return a cleaned version of the object
            const cleaned: any = Array.isArray(val) ? [] : {};
            for (const key in val) {
                cleaned[key] = extractMainContent(val[key]);
            }
            return cleaned;
        }
        return val;
    };

    const cleaned = extractMainContent(content);

    if (typeof cleaned === 'string') {
        return (
            <Box sx={{ color: '#1a1a1a', lineHeight: 1.6 }}>
                <ReactMarkdown>{cleaned}</ReactMarkdown>
            </Box>
        );
    }

    return (
        <Box component="pre" sx={{ m: 0, whiteSpace: 'pre-wrap', color: '#1a1a1a', fontSize: '0.85rem' }}>
            {JSON.stringify(cleaned, null, 2)}
        </Box>
    );
};

/** What each step of a workflow run received and answered, in the order they finished. */
const NodeOutputs: React.FC<NodeOutputsProps> = ({ execution, nodes }) => {
    if (!execution.node_results || Object.keys(execution.node_results).length === 0) {
        return null;
    }

    const nodeEntries = Object.entries(execution.node_results)
        .filter(([nodeId]) => !nodeId.startsWith('__'))
        .sort((a, b) => {
            const timeA = new Date(a[1].timestamp || 0).getTime();
            const timeB = new Date(b[1].timestamp || 0).getTime();
            return timeA - timeB;
        });

    if (nodeEntries.length === 0) return null;

    return (
        <Box sx={{ mb: 2 }}>
            <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                Node Outputs
                {formatRunUsage(execution) && (
                    <Typography component="span" variant="caption" color="text.secondary" sx={{ ml: 1 }}>
                        Run total: {formatRunUsage(execution)}
                    </Typography>
                )}
            </Typography>
            {nodeEntries.map(([nodeId, result]: [string, any]) => {
                const nodeLabel = nodes.find(n => n.node_id === nodeId)?.label || nodeId;
                const blocked = isBlockedRecord(result);
                return (
                    <Accordion key={nodeId} defaultExpanded={blocked}>
                        <AccordionSummary expandIcon={<ExpandMore />}>
                            <Typography variant="body2" sx={{ fontWeight: 500 }}>
                                {nodeLabel}
                            </Typography>
                            {blocked && (
                                <Chip label="blocked" size="small" color="warning" sx={{ ml: 1, height: 20, fontSize: '0.65rem' }} />
                            )}
                            {formatRunUsage(result.usage) && (
                                <Typography variant="caption" color="text.secondary" sx={{ ml: 'auto', mr: 1, alignSelf: 'center' }}>
                                    {formatRunUsage(result.usage)}
                                </Typography>
                            )}
                        </AccordionSummary>
                        <AccordionDetails>
                            {blocked && (
                                <Box sx={{ mb: 2 }}>
                                    <BlockedRunNotice source={result} errorMessage={result.error} title="This node was blocked by guardrails" />
                                </Box>
                            )}
                            <Box sx={{ fontFamily: 'monospace', fontSize: '0.85rem' }}>
                                {result.input && (
                                    <Box sx={{ mb: 2 }}>
                                        <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                                            Input:
                                        </Typography>
                                        <Box sx={{
                                            bgcolor: '#f5f5f5',
                                            p: 2,
                                            borderRadius: 1,
                                            mt: 0.5,
                                            border: '1px solid #e0e0e0'
                                        }}>
                                            {formatDisplayContent(result.input)}
                                        </Box>
                                    </Box>
                                )}
                                {result.output && (
                                    <Box>
                                        <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 600 }}>
                                            Output:
                                        </Typography>
                                        <Box sx={{
                                            bgcolor: '#e8f5e9',
                                            p: 2,
                                            borderRadius: 1,
                                            mt: 0.5,
                                            border: '1px solid #c8e6c9',
                                            '& pre': { m: 0 },
                                            '& p': { m: 0, mb: 1 },
                                            '& p:last-child': { mb: 0 }
                                        }}>
                                            {formatDisplayContent(result.output)}
                                        </Box>
                                    </Box>
                                )}
                                {result.timestamp && (
                                    <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: 'block' }}>
                                        Completed: {new Date(result.timestamp).toLocaleString()}
                                    </Typography>
                                )}
                            </Box>
                        </AccordionDetails>
                    </Accordion>
                );
            })}
        </Box>
    );
};

export default NodeOutputs;
