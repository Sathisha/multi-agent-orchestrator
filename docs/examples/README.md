# Workflow examples

Each script creates its agents and workflow through the REST API, runs the workflow once and prints the result. Running it again reuses the agents and workflow of the same name, including any changes you made to them in the UI.

| Example | Shows | Script |
|---|---|---|
| [Support triage](../workflow_usage.md#example-support-triage) | Routing on an agent's answer, with a fallback | [`support_triage.py`](support_triage.py) |
| [Review panel](#review-panel) | Agents working in parallel, one step reading several others | [`review_panel.py`](review_panel.py) |
| [Approved reply](#approved-reply) | A person approves or rejects, a rejection takes another branch, cost budget | [`approved_reply.py`](approved_reply.py) |

## Run them

You need a running stack with `llama3.2` imported (the [Quickstart](../QUICKSTART.md), steps 1 to 4) and Python with `requests`:

```bash
pip install requests
export MAO_PASSWORD='<your password>'     # PowerShell: $env:MAO_PASSWORD = '<your password>'
python docs/examples/review_panel.py "Move our weekly newsletter to a daily one"
```

| Variable | Default | |
|---|---|---|
| `MAO_PASSWORD` | required | Password you sign in with |
| `MAO_EMAIL` | `admin@example.com` | The user needs the Service User or Super Admin role |
| `MAO_URL` | `http://localhost:8001` | Backend address |
| `MAO_MODEL` | `llama3.2` | Another imported Ollama model. Only used when the agents are first created. |

[`mao_client.py`](mao_client.py) holds what the scripts share: signing in, creating things and waiting for a run.

## Review panel

```mermaid
flowchart LR
    S([Start]) --> B[Benefits]
    S --> R[Risks]
    S --> C[Costs]
    B --> L[Recommendation]
    R --> L
    C --> L
    L --> E([End])
```

- **Parallel steps** need no special node: every step whose inputs are ready runs, so three edges out of Start run three agents at once. Recommendation waits until all three are done.
- **Reading several steps**: a step with more than one incoming edge gets their outputs as a list, `inputs`, in no fixed order. The `input_map` in the Recommendation step's `config` gives each one a name:

  ```json
  {"input_map": {"benefits": "{{benefits.content}}", "risks": "{{risks.content}}", "costs": "{{costs.content}}"}}
  ```

  `{{step.field}}` takes a top-level field of an earlier step's output, `{{input.field}}` one of the workflow's input. The editor has no field for `input_map` yet, so set it through the API as the script does.
- An agent reads the `message` of its input. Without one it gets the whole record as text, which is why the prompt of the lead names the fields to use.

## Approved reply

```mermaid
flowchart LR
    S([Start]) --> D[Draft reply]
    D --> A{{Check the reply}}
    A -->|approved| E([End])
    A -->|not approved| W[Rewrite]
    W --> E
```

```bash
python docs/examples/approved_reply.py "My parcel is a week late"
# Status: awaiting_approval
# Draft: ...
# Press Enter to approve, or type what to change:
```

- **Approval step**: the run pauses as `awaiting_approval` until someone with `tool.approve` decides. The script asks you in the terminal. To see the reviewer's side, leave it waiting and decide on the **Approvals** page instead, then stop the script with Ctrl+C.
- **Rejecting**: the step has `on_reject: continue`, so the run goes on and the edges route on `approval.decision`. The second edge says "not equal to approved" to also catch `expired`, when nobody decided within 24 hours. With the default, `stop`, a rejection ends the run.
- **The reviewer's reason** is in the step's output as `approval.reason`, next to the draft in `content`; the Rewrite agent gets both. Its new version is not checked again, because workflows can't loop. Add a second approval step after it if you need that.
- **Cost budget**: `max_cost_usd: 0.05` covers the whole run. Ollama models cost nothing, so it only starts to matter when you switch the agents to a paid model.

In production, set `TOOL_APPROVAL_ALLOW_SELF_APPROVAL=false` so that the person who started a run can't approve it. The script then can't decide for you. More: [approval steps](../CONFIGURATION.md#approval-steps-in-workflows) and [cost budgets](../USER_GUIDE.md#-cost-budget-for-a-whole-workflow).
