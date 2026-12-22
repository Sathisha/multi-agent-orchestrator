import { useQuery } from '@tanstack/react-query'
import { listToolApprovals } from '../api/toolApprovals'
import { ACCESS } from '../auth/permissions'
import { usePermissions } from './usePermissions'

/** Prefix of every approvals query: invalidate it after a decision. */
export const APPROVALS_QUERY_KEY = ['toolApprovals']
export const PENDING_APPROVALS_COUNT_KEY = [...APPROVALS_QUERY_KEY, 'pendingCount']

const POLL_MS = 30000

/**
 * How many approvals wait for a decision; 0 until known, and for users who
 * can't decide (they would get a 403, so nothing is requested).
 */
export const usePendingApprovalsCount = (): number => {
    const { hasPermission } = usePermissions()
    const enabled = hasPermission(ACCESS.approvals.view)
    const { data } = useQuery({
        queryKey: PENDING_APPROVALS_COUNT_KEY,
        queryFn: async () => (await listToolApprovals('pending', 1)).total,
        enabled,
        refetchInterval: POLL_MS,
        // Polling stops while the browser tab is hidden; catch up on return.
        refetchOnWindowFocus: 'always',
    })
    return enabled ? data ?? 0 : 0
}
