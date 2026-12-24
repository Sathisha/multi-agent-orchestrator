# Workflow Usage Guide

This guide explains how to create, test, and use workflows (chains) in the AI Agent Framework, both through the UI and programmatically via API.

---

## Table of Contents
1. [Creating a Workflow](#creating-a-workflow)
2. [Testing a Workflow](#testing-a-workflow)
3. [Using Workflows via API](#using-workflows-via-api)
4. [API Key Management](#api-key-management)
5. [Code Examples](#code-examples)
6. [Example: support triage](#example-support-triage)
7. [Troubleshooting](#troubleshooting)

---

## Creating a Workflow

### Via UI
1. Navigate to **Workflows** in the left sidebar
2. Click **"New Workflow"** button
3. Configure your workflow:
   - **Name**: Give your workflow a descriptive name
   - **Description**: Add details about what the workflow does
   - **Category**: Optional categorization
   - **Tags**: Add searchable tags

### Adding Nodes
1. Drag and drop nodes from the node palette onto the canvas:
   - **Start Node**: Entry point for the workflow
   - **Agent Node**: Execute an AI agent task
   - **Conditional Node**: Branch logic based on conditions
   - **Parallel Split/Join**: Run multiple agents concurrently
   - **End Node**: Exit point for the workflow

2. Configure each node by clicking on it:
   - **Agent Nodes**: Select which agent to execute
   - **Conditional Nodes**: Define branching logic
   - **Input/Output Mapping**: Configure data flow

### Connecting Nodes
1. Click and drag from an output handle to an input handle
2. Add edge labels to describe the connection
3. For conditional edges, click the edge and add one or more rules (all must match). A rule compares a **field** of the source node's output with a value:
   - **Field**: a key of the output, such as `content` (plain agents), or `status`, `message` and `data` (agents using the standard response format). Use dots for nested keys, for example `data.category`.
   - **Operator**: Equals (`eq`), Not Equals (`neq`), Contains, Starts With, Ends With, Exists, and through the API also `gt` and `lt`.
   - An edge without rules is always taken. A node whose incoming edges are all skipped is skipped too.

### Saving
Click **"Save"** to persist your workflow. The workflow must have at least a Start and End node to be valid.

---

## Testing a Workflow

### Using the Test Button
1. Open your workflow in the editor
2. Click **"Test Workflow"** button in the top toolbar
3. In the test dialog:
   - **Input Data**: Provide JSON input for the workflow
   - **Execution Name**: Optional name for this test run
   - **Variables**: Optional runtime variables

4. Click **"Execute"**
5. Monitor execution progress in real-time:
   - Node states are color-coded (pending, running, completed, failed)
   - View execution logs
   - Check output data when completed

### Viewing Execution History
1. Navigate to the **Executions** tab in the workflow detail view
2. Click on any execution to see:
   - Execution status and duration
   - Input and output data
   - Detailed logs for each node
   - Error messages if failed

---

## Using Workflows via API

### Overview
Workflows can be executed programmatically using REST API with API Key authentication. This is ideal for:
- Integration with external systems
- Scheduled/automated execution
- Webhook triggers
- CI/CD pipelines

### Getting Started

#### 1. Obtain API Endpoint
1. Open your workflow in the UI
2. Click **"Use as API"** button
3. Copy the API endpoint URL:
   ```
   POST http://localhost:8001/api/v1/chains/{chain_id}/execute
   ```

#### 2. Generate API Key
1. In the "Use as API" modal, on the **API Key** tab, enter a name and click **"Generate Key"**
2. Provide a name (e.g., "Production Integration")
3. **IMPORTANT**: Copy the API key immediately - it's shown only once!
4. Store the key securely (environment variables, secrets manager, etc.)

#### 3. Make API Calls
Use the `X-API-Key` header to authenticate your requests:

```bash
curl -X POST "http://localhost:8001/api/v1/chains/{chain_id}/execute" \
  -H "X-API-Key: your-api-key-here" \
  -H "Content-Type: application/json" \
  -d '{
    "input_data": {
      "query": "What is the weather today?"
    },
    "execution_name": "API Test Run",
    "variables": {}
  }'
```

#### Response
```json
{
  "id": "execution-uuid",
  "chain_id": "chain-uuid",
  "status": "pending",
  "input_data": {...},
  "created_at": "2026-01-06T05:30:00Z"
}
```

Status code: `202 Accepted` (execution started asynchronously)

> **What an API key can do.** `X-API-Key` works on three endpoints: `POST /chains/{id}/execute` to start a run, and `GET /chains/executions/{execution_id}/status` and `GET /chains/executions/{execution_id}` (with or without `?view=simple`) to poll it. A key can only read runs started by its owner (with that key, another key, or in the UI); any other run answers `404`. Everything else needs a user access token (`Authorization: Bearer <token>`).

---

## API Key Management

### Creating API Keys
1. Open workflow → Click **"Use as API"**
2. On the **API Key** tab, enter a descriptive name
3. Click **"Generate Key"**
4. Copy and securely store the key

### Viewing Existing Keys
In the "Use as API" modal, you'll see a list of active keys with:
- Key name
- Key prefix (first 8 characters)
- Creation date
- Last used timestamp

### Revoking API Keys
1. Find the key in the list
2. Click **"Revoke"**
3. Confirm revocation
4. The key will immediately stop working

### Best Practices
- **Rotate keys regularly**: Generate new keys every 90 days
- **Use descriptive names**: Indicate the purpose/system using the key
- **Limit scope**: Create separate keys for each integration
- **Secure storage**: Never commit keys to source control
- **Monitor usage**: Check "Last Used" timestamps for anomalies

---

## Code Examples

### cURL
```bash
curl -X POST "http://localhost:8001/api/v1/chains/abc-123/execute" \
  -H "X-API-Key: sk_live_1234567890abcdef" \
  -H "Content-Type: application/json" \
  -d '{
    "input_data": {"message": "Hello"},
    "execution_name": "cURL Test"
  }'
```

### Python
```python
import requests

API_KEY = "sk_live_1234567890abcdef"
CHAIN_ID = "abc-123"
BASE_URL = "http://localhost:8001"

def execute_workflow(input_data):
    url = f"{BASE_URL}/api/v1/chains/{CHAIN_ID}/execute"
    headers = {
        "X-API-Key": API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "input_data": input_data,
        "execution_name": "Python Script Execution"
    }
    
    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()
    return response.json()

# Execute
result = execute_workflow({"query": "Analyze this data"})
print(f"Execution ID: {result['id']}")
print(f"Status: {result['status']}")

# Poll for completion with the same API key
execution_id = result['id']
status_url = f"{BASE_URL}/api/v1/chains/executions/{execution_id}/status"
status_response = requests.get(status_url, headers={"X-API-Key": API_KEY})
print(status_response.json())
```

### JavaScript (Node.js)
```javascript
const axios = require('axios');

const API_KEY = 'sk_live_1234567890abcdef';
const CHAIN_ID = 'abc-123';
const BASE_URL = 'http://localhost:8001';

async function executeWorkflow(inputData) {
  try {
    const response = await axios.post(
      `${BASE_URL}/api/v1/chains/${CHAIN_ID}/execute`,
      {
        input_data: inputData,
        execution_name: 'Node.js Execution'
      },
      {
        headers: {
          'X-API-Key': API_KEY,
          'Content-Type': 'application/json'
        }
      }
    );
    
    console.log('Execution ID:', response.data.id);
    console.log('Status:', response.data.status);
    return response.data;
  } catch (error) {
    console.error('Error:', error.response?.data || error.message);
    throw error;
  }
}

// Execute
executeWorkflow({ message: 'Hello from Node.js' });
```

### Polling for Execution Status
```python
import time
import requests

def poll_execution_status(execution_id, api_key, max_wait=300, interval=5):
    """Poll execution status until completion or timeout."""
    url = f"http://localhost:8001/api/v1/chains/executions/{execution_id}/status"
    headers = {"X-API-Key": api_key}
    
    start_time = time.time()
    while time.time() - start_time < max_wait:
        response = requests.get(url, headers=headers)
        data = response.json()
        
        status = data['status']
        print(f"Status: {status} ({data['progress_percentage']:.1f}%)")
        
        if status in ['completed', 'failed', 'cancelled', 'blocked']:
            return data
        
        time.sleep(interval)
    
    raise TimeoutError(f"Execution did not complete within {max_wait}s")

# Usage
execution = execute_workflow({"query": "test"})
final_status = poll_execution_status(execution['id'], API_KEY)
print(f"Final status: {final_status['status']}")
```

---

## Example: support triage

One of the [workflow examples](examples/README.md); the others show parallel steps and human approval. A triage agent reads a customer message and the workflow routes it to one of three specialists.

```mermaid
flowchart LR
    S([Start]) --> T[Triage agent<br/>standard response format]
    T -->|data.category = refund| R[Refund agent]
    T -->|data.category = technical| X[Technical support agent]
    T -->|anything else| G[General enquiries agent]
    R --> E([End])
    X --> E
    G --> E
```

### How it works

1. The workflow is started with `{"message": "<customer message>"}`.
2. The **triage agent** has `use_standard_response_format` on, so it answers in JSON and the workflow sees `{thought, status, data, message}` instead of free text. Its prompt asks it to put one of `refund`, `technical` or `general` in `data.category`, and to copy the customer's message word for word into `message`.
3. Three conditional edges leave the triage node:

   | Edge | Rules |
   |---|---|
   | to Refund | `data.category` Equals `refund` |
   | to Technical | `data.category` Equals `technical` |
   | to General | `data.category` Not Equals `refund` **and** `data.category` Not Equals `technical` |

   The General edge is the fallback: it also catches a misspelt category, or a triage answer that wasn't valid JSON.
4. Only the specialist on the taken edge runs; the other two are skipped. A node's input is its predecessor's output, and agents read their prompt from its `message` key, which is why the triage agent copies the customer's text there.
5. The **End** node returns the specialist's output, so `output_data.content` is the reply.

### The agent prompts

**Triage** (type Router, temperature 0, standard response format on):

```text
You triage customer support messages for an online shop.
Pick exactly one category:
- refund: the customer wants money back, was charged wrongly, or wants to return or cancel an order
- technical: something doesn't work (login, app, website, device, error messages)
- general: anything else (opening hours, shipping times, product questions, feedback)

Put the category in data.category, in lower case.
Copy the customer's message word for word into "message"; the next agent reads it from there.
```

**Refund agent**: `You handle refund and billing requests for an online shop. Be warm and brief. Ask for the order number if it is missing. Explain that refunds reach the original payment method within 5 to 7 business days. Never promise a refund for an order you haven't seen; say a colleague will confirm it.`

**Technical support agent**: `You are first-line technical support for an online shop's website and app. Give at most three numbered troubleshooting steps, simplest first. If the steps don't help, ask for the device, browser or app version and the exact error message.`

**General enquiries agent**: `You answer general questions for an online shop: shipping, opening hours, products and feedback. Answer in two or three sentences. If you don't know a fact, say so and offer to pass the question on.`

### Create it with one script

[`docs/examples/support_triage.py`](examples/support_triage.py) creates the four agents on a local Ollama model (default `llama3.2`; import it first, see the [Quickstart](QUICKSTART.md)), creates the workflow, runs it once and prints where the message went. Running it again reuses what it created.

```bash
pip install requests
export MAO_PASSWORD='<your password>'     # other settings: docs/examples/README.md
python docs/examples/support_triage.py "I was charged twice for order 1042"
# Status: completed
# Routed to: refund
# Answer: ...
```

Try `"The app shows an error at login"` (technical) and `"What are your opening hours?"` (general). The signed-in user needs the Service User or Super Admin role. Then open **Workflows > Support triage** to see the graph, click an edge to see its rules, and use **Test Workflow** with `{"message": "..."}`.

### Build it in the editor instead

1. Create the four agents with the prompts above. For the triage agent, the editor has no switch for the standard response format yet: create it with the script or the API (`"config": {"use_standard_response_format": true, ...}`), or edit its `config` through `PUT /api/v1/agents/{id}`.
2. In **Workflows**, add Start, the triage agent, the three specialists and End, and connect them as in the diagram.
3. Click each edge leaving the triage node and add the rules from the table. Type `data.category` into the Field box.
4. Save, then **Test Workflow** with `{"message": "I was charged twice for order 1042"}`. The execution view shows which nodes ran and which were skipped.

Small local models sometimes pick the wrong category or break the JSON. A larger model, or a cloud model, makes the triage step more reliable; the General fallback keeps every message answered either way.

---

## Troubleshooting

### Authentication Errors

**401 Unauthorized: Invalid or expired API Key**
- Verify the API key is correct
- Check if the key has been revoked
- Ensure the `X-API-Key` header is set correctly

**401 Not authenticated**
- Add the `X-API-Key` header (execute, status and result only) or `Authorization: Bearer <token>` (everything else)
- API keys are refused on every other endpoint

**404 Execution not found when polling with an API key**
- The run was started by a different user than the key's owner. A key only reads its owner's runs

**403 Permission denied**
- The key's owner, or the signed-in user, lacks the permission (for example `workflow.execute`). See [ACCESS_CONTROL.md](ACCESS_CONTROL.md)

### Blocked runs

**Status `blocked`**
- A guardrail stopped an agent node. `error_message` names the node and `node_results[<node_id>].guardrails` holds the decision. See [GUARDRAILS.md](GUARDRAILS.md)

### Execution Errors

**400 Bad Request: Invalid input data**
- Verify your `input_data` matches the workflow's expected schema
- Check JSON formatting is correct
- Review workflow input schema definition

**404 Not Found: Chain not found**
- Verify the chain ID in the URL is correct
- Ensure the workflow exists and is not deleted

**500 Internal Server Error**
- Check backend logs for detailed error messages
- Verify all agent nodes have valid agent references
- Ensure workflow is properly validated before execution

### Common Issues

**Execution stuck in "pending" status**
- Check if the backend service is running
- Review backend logs for worker errors
- Verify database connectivity

**Slow execution**
- Review node configurations for inefficiencies
- Check if parallel nodes can be used
- Monitor LLM API rate limits

**Execution fails silently**
- Check execution logs in the UI
- Review agent configurations
- Verify agent LLM models are accessible

---

## Additional Resources

- **API Documentation**: Visit `http://localhost:8001/docs` for interactive API documentation
- **Agents and models**: See the [User Guide](USER_GUIDE.md)
- **API overview**: See [API.md](../API.md)
- **Self-Hosting**: See [DEPLOYMENT.md](../DEPLOYMENT.md)

---

## Support

For issues or questions:
1. Check the troubleshooting section above
2. Review backend logs: `docker compose logs backend`
3. Open an issue on GitHub with:
   - Workflow configuration
   - Execution logs
   - Error messages
   - Steps to reproduce
