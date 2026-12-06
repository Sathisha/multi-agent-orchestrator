# Third-Party Dependencies

This hand-written list has been replaced by the generated SOUP register:

- **[docs/SOUP.md](docs/SOUP.md)**: every Python package, npm package and container image, with version, licence, purpose, risk class, known anomalies and last review date. Regenerate it with `make soup`.
- **CycloneDX SBOMs**: `make sbom` writes them locally; CI attaches them to every release.
- **Lock files**: `backend/uv.lock`, `frontend/package-lock.json`, `infrastructure/docker/mcp-bridge/package-lock.json`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add or upgrade a dependency.
