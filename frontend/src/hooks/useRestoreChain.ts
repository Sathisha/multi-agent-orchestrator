import { useMutation, useQueryClient } from '@tanstack/react-query'
import { restoreChain, type DeletedChain } from '../api/chains'
import { renamedNote } from '../utils/restore'

export const DELETED_CHAINS_KEY = ['deletedChains']
export const DELETED_AGENTS_KEY = ['deletedAgents']

const agentNames = (chain: DeletedChain) => chain.deleted_agents.map(agent => `"${agent.name}"`).join(', ')

/** Restores a deleted workflow, after asking about the deleted agents it can't run without. */
export function useRestoreChain(onRestored: (message: string) => void) {
    const queryClient = useQueryClient()
    const mutation = useMutation({
        mutationFn: (chain: DeletedChain) => restoreChain(chain.id, chain.deleted_agents.length > 0),
        onSuccess: (restored) => {
            const agents = restored.restored_agents
            onRestored([
                `Workflow "${restored.name}" is restored`,
                agents.length > 0 && ` with ${agents.length === 1 ? '1 agent' : `${agents.length} agents`}`,
                '.',
                ...agents.map(renamedNote),
            ].filter(Boolean).join(''))
        },
        // Also after a refusal: what the list showed was out of date.
        onSettled: (restored) => {
            // The page of a restored workflow keeps what it shows: it can't be loaded as deleted any more.
            queryClient.invalidateQueries({ queryKey: DELETED_CHAINS_KEY, exact: !!restored })
            for (const queryKey of [DELETED_AGENTS_KEY, ['chains'], ['agents']]) {
                queryClient.invalidateQueries({ queryKey })
            }
        },
    })

    const restore = (chain: DeletedChain) => {
        const agents = chain.deleted_agents
        if (agents.length > 0 && !window.confirm(
            `Workflow "${chain.name}" uses ${agents.length === 1 ? 'an agent that is' : 'agents that are'} ` +
            `deleted too: ${agentNames(chain)}. Restore ${agents.length === 1 ? 'it' : 'them'} as well?`
        )) return
        mutation.mutate(chain)
    }

    return { restore, isPending: mutation.isPending, error: mutation.error, reset: mutation.reset }
}
