// Shared setup for every Vitest file (see vite.config.ts `test.setupFiles`).
// Adds the jest-dom matchers (toBeInTheDocument, toBeDisabled, ...) and unmounts
// whatever a test rendered, so files no longer need their own afterEach(cleanup).
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(() => {
    cleanup()
})
