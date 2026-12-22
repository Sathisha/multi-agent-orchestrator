import React from 'react'
import { render, RenderOptions } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router-dom'

/**
 * Renders a screen with the providers it needs: a fresh React Query client
 * (no retries, so a failed request shows its error at once) and a router.
 */
export function renderWithProviders(
    ui: React.ReactElement,
    { route = '/', ...options }: { route?: string } & Omit<RenderOptions, 'wrapper'> = {},
) {
    const queryClient = new QueryClient({
        defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    })
    const Wrapper = ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>
            <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>
        </QueryClientProvider>
    )
    return { queryClient, ...render(ui, { wrapper: Wrapper, ...options }) }
}
