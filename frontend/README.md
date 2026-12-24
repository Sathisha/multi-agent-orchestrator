# AI Agent Framework Frontend

A VS Code-style React application for managing AI agents, workflows, and tools.

## Features

- **VS Code-Style Interface**: Familiar layout with Activity Bar, Side Panel, Main Editor, and Terminal
- **Agent Management**: Create, configure, and monitor AI agents
- **Workflow Designer**: visual chain editor built on React Flow
- **Tool Development**: Custom tool creation and MCP server integration
- **System Monitoring**: Real-time performance and health monitoring
- **Role-aware UI**: pages and actions the user's role can't use are hidden (`src/auth/permissions.ts`, `PermissionGuard`, `RequirePermission`)
- **Guardrail results**: blocked runs are shown in chat, the chain canvas and execution history (`src/utils/guardrails.ts`)

## Technology Stack

- **React 18+** with TypeScript
- **Material-UI** for components
- **Monaco Editor** for code editing
- **TanStack Query v5** for server state
- **React Flow** for the chain editor
- **Vitest** for unit and component tests, **Playwright** for browser tests
- **Vite** for build tooling

## Development

### Prerequisites

- Node.js 20.19+ or 22.12+ (required by Vite 8)
- npm or yarn

### Local Development

```bash
# Install the exact versions in package-lock.json
npm ci

# Start development server (proxies /api to the backend)
npm run dev

# Type check and tests
npx tsc --noEmit
npm test

# Build for production
npm run build

# Preview production build
npm run preview
```

### Browser tests

`e2e/` drives the built frontend and the real backend in Chromium: signing in, creating an agent and chatting with it, building and running a workflow, and deciding on an approval step. A small stand-in for Ollama (`e2e/stub-ollama.mjs`) answers every chat, so no model or API key is needed. Playwright starts everything except Postgres. CI runs them on every pull request (`.github/workflows/browser-tests.yml`).

You need [uv](https://docs.astral.sh/uv/) and an empty database. **The run migrates and seeds that database**, so don't point it at one you use.

```bash
docker run -d --name e2e-db -p 127.0.0.1:5433:5432 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=e2e postgres:15-alpine
npx playwright install chromium   # once
export E2E_DATABASE_URL=postgresql://postgres@localhost:5433/e2e   # PowerShell: $env:E2E_DATABASE_URL = "..."
npm run test:e2e                  # add -- --headed to watch, or -- workflow for one file
docker rm -f e2e-db
```

Name new files `e2e/<topic>.e2e.ts`. Use the `api` fixture to create what a test needs but doesn't test, and `unique()` for names: tests share one database. If the default ports are taken, set `E2E_BACKEND_PORT`, `E2E_FRONTEND_PORT` or `E2E_OLLAMA_PORT`.

### Docker

```bash
# Build and run the nginx image with the rest of the stack (from the repository root)
docker compose up -d --build frontend
```

There is no hot-reload container; use `npm run dev` for that.

## Project Structure

```
src/
├── api/                # API client functions
├── auth/               # Auth context helpers and the permission table
├── components/         # Shared UI (layout, chain editor, guardrails, wizards, ...)
├── context(s)/         # React contexts
├── hooks/              # Custom hooks
├── routes/             # Route guards (RequirePermission)
├── types/              # TypeScript types
├── utils/              # Helpers, including guardrail result parsing
└── workspaces/         # One per page: Agents, Chains, Chat, Tools, Models, MCP, Knowledge, Monitoring, Users
```

## API Integration

The frontend calls relative `/api/v1/...` URLs. In development Vite proxies `/api` to `http://backend:8000` (see `vite.config.ts`; change the target to `http://localhost:8001` when the backend runs in Compose and Vite on your host). In the Docker image nginx proxies `/api/` to `backend:8000`. Kong is not involved.

Every call except login and token refresh sends the user's access token; `src/auth/` holds the auth context and the permission table, which must mirror `_mount` in `backend/shared/api/__init__.py`.

## Styling

The application uses a VS Code-inspired dark theme with:
- Background: `#1e1e1e`
- Panels: `#252526`
- Borders: `#2d2d30`
- Primary: `#007acc`
- Text: `#cccccc`

## Contributing

1. Follow the existing code style and patterns
2. Use TypeScript for all new components
3. Add proper error handling and loading states
4. Test components in both light and dark themes
5. Ensure responsive design for different screen sizes