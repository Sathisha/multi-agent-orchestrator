# PlantUML Diagrams

This directory contains PlantUML diagrams that visualize the architecture, flows, and processes of the Multi-Agent Orchestrator platform.

## Viewing Diagrams

### Option 1: VS Code (Recommended)
Install the [PlantUML extension](https://marketplace.visualstudio.com/items?itemName=jebbs.plantuml) for VS Code:
1. Install the extension
2. Open any `.puml` file
3. Press `Alt+D` to preview the diagram

### Option 2: Online Viewer
Visit [PlantUML Online Server](http://www.plantuml.com/plantuml/uml/) and paste the diagram code.

### Option 3: Export to PNG/SVG

#### Recommended: Using Make (Docker-based)
```bash
# Generate all diagrams as PNG files
make diagrams
```

#### Alternative: Using PlantUML CLI (requires PlantUML installation)
```bash
# Export to PNG
plantuml -tpng diagram.puml

# Export to SVG (recommended for documentation)
plantuml -tsvg diagram.puml
```

## Diagrams

| Source | PNG | Shows |
|---|---|---|
| `architecture-overview.puml` | yes | Services, the tool sandbox and model providers |
| `architecture-security.puml` | yes | Auth, permissions, guardrails, encrypted keys and sandbox boundaries |
| `flow-agent-execution.puml` | yes | One agent run: guardrail stages, context, native and prompt-based tool calling |
| `flow-authentication.puml` | yes | Sign-in, token and API key checks, permission policy |
| `flow-workflow-orchestration.puml` | yes | Chain execution |
| `flow-interactive-workflow.puml` | `interactive-workflow.png` | The smartphone buying guide example |
| `data-flow-llm-interaction.puml` | yes | LLM request and response data |
| `data-flow-memory-embeddings.puml` | yes | Memory and embeddings |
| `user-flow-agent-creation.puml` | yes | Creating an agent in the UI |

The first four were redrawn in December 2026 for the current system (no Kong, Keycloak or Casbin in the request path) and updated for the MCP server, MCP client, tool warm pool, tool audit log, agent memory management and OpenTelemetry tracing. After editing a source, run `make diagrams`, or `plantuml -tpng docs/diagrams/*.puml`, and commit the PNGs. The README uses Mermaid versions, which GitHub renders directly.

## Editing Diagrams

PlantUML uses a simple text-based syntax. Here are some basics:

```plantuml
@startuml
' This is a comment

' Define components
actor User
participant "Frontend" as FE
participant "Backend API" as BE
database "PostgreSQL" as DB

' Define sequence
User -> FE: Login
FE -> BE: POST /auth/login
BE -> DB: Validate credentials
DB --> BE: User data
BE --> FE: JWT token
FE --> User: Redirect to dashboard

@enduml
```

### Common Elements
- `actor` - Human users
- `participant` - System components
- `database` - Databases
- `->` - Synchronous call
- `-->` - Return/response
- `->>` - Asynchronous call
- `note right/left of` - Add notes
- `alt/else/end` - Conditional logic
- `loop/end` - Loops

## Resources
- [PlantUML Documentation](https://plantuml.com/)
- [Sequence Diagram Syntax](https://plantuml.com/sequence-diagram)
- [Component Diagram Syntax](https://plantuml.com/component-diagram)
- [Deployment Diagram Syntax](https://plantuml.com/deployment-diagram)
