// @vitest-environment jsdom
import React from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { renderWithProviders } from '../../test/render'

const login = vi.fn()
vi.mock('../../context/AuthContext', () => ({ useAuth: () => ({ login }) }))

import LoginPage from './LoginPage'

const renderLogin = () =>
    renderWithProviders(
        <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<div>Home screen</div>} />
        </Routes>,
        { route: '/login' },
    )

const submit = (email: string, password: string) => {
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: email } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: password } })
    fireEvent.click(screen.getByRole('button', { name: 'Login' }))
}

beforeEach(() => {
    login.mockReset()
})

describe('LoginPage', () => {
    it('signs in with the typed credentials and goes to the home screen', async () => {
        login.mockResolvedValue(undefined)
        renderLogin()

        submit('ada@example.com', 's3cret')

        expect(await screen.findByText('Home screen')).toBeInTheDocument()
        expect(login).toHaveBeenCalledWith({ email: 'ada@example.com', password: 's3cret' })
    })

    it('shows the server message when sign-in is refused and stays on the page', async () => {
        login.mockRejectedValue({ response: { data: { detail: 'Account locked' } } })
        renderLogin()

        submit('ada@example.com', 'wrong')

        expect(await screen.findByRole('alert')).toHaveTextContent('Account locked')
        expect(screen.queryByText('Home screen')).not.toBeInTheDocument()
    })

    it('falls back to a generic message when the error has no detail', async () => {
        login.mockRejectedValue(new Error('Network Error'))
        renderLogin()

        submit('ada@example.com', 'wrong')

        await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Invalid email or password'))
    })
})
