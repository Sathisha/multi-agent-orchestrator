// Helpers for a custom tool's sandbox settings: network access, the hosts it
// may reach (enforced by the egress proxy) and its write-only secrets.
// Mirrors backend/shared/models/tool_egress.py; the server has the final say.

export type SecretChanges = Record<string, string | null>

const LABEL = '(?!-)[a-z0-9-]{1,63}(?<!-)'
const HOST_RE = new RegExp(`^(\\*\\.)?${LABEL}(\\.${LABEL})*(:\\d{1,5})?$`)
const SECRET_NAME_RE = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/

/** Split a textarea of hosts (one per line, or comma separated). */
export const parseHosts = (text: string): string[] => {
    const out: string[] = []
    for (const part of text.split(/[\s,]+/)) {
        const host = part.trim().toLowerCase().replace(/\.$/, '')
        if (host && !out.includes(host)) out.push(host)
    }
    return out
}

/** A quick check for obvious mistakes; private addresses are refused server side. */
export const hostProblem = (host: string): string | null => {
    if (host === '*') return null
    if (host.includes('://') || host.includes('/')) return `${host}: enter a host name, not a URL`
    if (host === 'localhost' || /^(127|10|192\.168|169\.254)\./.test(host)) {
        return `${host}: private and local addresses are never reachable`
    }
    if (host.startsWith('[') || /^\d+\.\d+\.\d+\.\d+(:\d+)?$/.test(host)) return null
    if (!HOST_RE.test(host) || !host.replace(/^\*\./, '').includes('.')) {
        return `${host}: not a host name such as api.example.com`
    }
    return null
}

export const secretNameProblem = (name: string): string | null =>
    SECRET_NAME_RE.test(name) ? null : 'Use letters, digits and underscores, for example API_KEY'

/** Problems that would make the server reject the settings, if any. */
export const accessProblems = (networkAccess: boolean, hosts: string[]): string[] => {
    const problems = hosts.map(hostProblem).filter((p): p is string => p !== null)
    if (networkAccess && hosts.length === 0) {
        problems.unshift('List at least one host, or * for any public host')
    }
    return problems
}
