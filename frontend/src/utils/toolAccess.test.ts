import { describe, expect, it } from 'vitest'
import { accessProblems, hostProblem, parseHosts, secretNameProblem } from './toolAccess'

describe('tool access helpers', () => {
    it('parses hosts from lines and commas, deduplicated and lower case', () => {
        expect(parseHosts('API.example.com\n*.wikipedia.org, api.example.com.\n\n')).toEqual([
            'api.example.com',
            '*.wikipedia.org',
        ])
    })

    it('accepts host names, wildcards, ports and *', () => {
        for (const h of ['*', 'api.example.com', '*.example.com', 'a.io:8443', '8.8.8.8', '[2606:4700::1111]']) {
            expect(hostProblem(h)).toBeNull()
        }
    })

    it('flags URLs, local names and bad names', () => {
        for (const h of ['https://a.com', 'a.com/x', 'localhost', '127.0.0.1', '10.0.0.1', 'postgres', '*a.com']) {
            expect(hostProblem(h)).not.toBeNull()
        }
    })

    it('needs a host when network access is on', () => {
        expect(accessProblems(true, [])).toHaveLength(1)
        expect(accessProblems(false, [])).toEqual([])
        expect(accessProblems(true, ['*'])).toEqual([])
    })

    it('checks secret names', () => {
        expect(secretNameProblem('API_KEY')).toBeNull()
        expect(secretNameProblem('api-key')).not.toBeNull()
        expect(secretNameProblem('1KEY')).not.toBeNull()
    })
})
