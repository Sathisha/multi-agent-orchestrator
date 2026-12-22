/**
 * Whether an agent's runs recall and store memories. Mirrors memory_enabled_for()
 * in backend/shared/services/agent_executor.py: `memory_enabled` (set by the create
 * wizard and the templates) wins over the agent page's capabilities switch.
 */
export function memoryEnabledFor(config: Record<string, any> | null | undefined): boolean {
    if (config && 'memory_enabled' in config) return Boolean(config.memory_enabled)
    return Boolean(config?.capabilities?.context_memory_enabled ?? true)
}
