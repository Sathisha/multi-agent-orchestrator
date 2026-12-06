# Contributing

Thanks for your interest in Multi-Agent Orchestrator. Bug reports, ideas, docs fixes and code are all welcome.

## Before you start

- **Bugs and features:** open an [issue](https://github.com/Sathisha/multi-agent-orchestrator/issues) first, so we can agree on the approach before you spend time on a pull request. Small fixes (typos, docs, obvious bugs) can go straight to a PR.
- **Security issues:** do not open a public issue. See [SECURITY.md](SECURITY.md).
- **Good first tasks:** look for issues labelled `good first issue`.

## Development setup

The project is Docker-first: build, run and test inside containers rather than on your host.

```bash
git clone https://github.com/Sathisha/multi-agent-orchestrator.git
cd multi-agent-orchestrator
cp .env.example .env          # fill in any API keys you need
make help                     # list the available targets
docker compose up -d          # start the stack
```

See [DEPLOYMENT.md](DEPLOYMENT.md) and the [User Guide](docs/USER_GUIDE.md) for details.

- **Backend:** Python (FastAPI, SQLAlchemy, PostgreSQL, Redis) in `backend/`
- **Frontend:** React + TypeScript in `frontend/`
- **Docs and diagrams:** `docs/` (diagrams are PlantUML sources in `docs/diagrams/`)

## Making a change

1. Fork the repo and create a branch from `master`, e.g. `feat/mcp-timeout` or `fix/rbac-check`.
2. Keep each pull request focused on one change.
3. Add or update tests for behaviour you change (`backend/tests/`), and run them in the container.
4. To add or upgrade a dependency, change the manifest and its lock file together, never one alone:
   - Python: edit `backend/pyproject.toml`, then run `make lock` to update `backend/uv.lock`. Use `uv sync` for a local environment.
   - npm: run `npm install <pkg>` in `frontend/` or `infrastructure/docker/mcp-bridge/` and commit `package-lock.json`.
   - Add the package's purpose and risk class to `scripts/deps/soup-metadata.toml`, run `make soup` and `make audit`.
   New dependencies must have a licence compatible with Apache-2.0 (MIT, BSD, Apache-2.0 and similar).
5. Use clear commit messages; [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`) are preferred.
6. Open the pull request and describe what changed and how you tested it.

## Licensing of contributions

By submitting a contribution, you agree that it is licensed under the project's [Apache License 2.0](LICENSE), as described in section 5 of that licence, and that you have the right to submit it.

## Code of conduct

Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
