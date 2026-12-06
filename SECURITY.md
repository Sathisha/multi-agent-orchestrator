# Security Policy

## Supported versions

This project is in active development. Security fixes are made on the latest release and the `master` branch.

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a vulnerability

Please **do not** report security problems through public issues, discussions or pull requests.

Report them privately through GitHub: go to the repository's **Security** tab and choose **Report a vulnerability** ([direct link](https://github.com/Sathisha/multi-agent-orchestrator/security/advisories/new)).

Please include:

- what the issue is and where it is (file, endpoint or component)
- steps to reproduce, or a proof of concept
- the impact you expect (for example data exposure, privilege escalation, prompt-injection bypass)

You can expect an acknowledgement within 7 days and an update on the fix plan after the issue is confirmed. Once a fix is released, you will be credited in the advisory unless you prefer not to be.

## Scope notes

- Guardrails reduce, but cannot fully prevent, prompt injection and unsafe model output. Reports of reproducible guardrail bypasses are welcome.
- Vulnerabilities in third-party components (Ollama, PostgreSQL, Redis and others) should be reported to those projects; tell us too if this project's configuration makes them exploitable.
- Custom tool code runs in a sandbox (see [docs/CUSTOM_TOOL_SANDBOX.md](docs/CUSTOM_TOOL_SANDBOX.md)). Sandbox escapes, egress allow-list bypasses and ways to reach internal services from a tool are in scope.
- Never commit real API keys. Use `.env` (ignored by git) based on `.env.example`.
