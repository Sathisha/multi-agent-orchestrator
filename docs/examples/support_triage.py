"""Create and run the "Support triage" example workflow through the REST API.

Creates four agents (triage, refund, technical, general) on a local Ollama model
and a workflow that routes each message to one specialist, then runs it once.
See docs/workflow_usage.md#example-support-triage.

Usage:
    pip install requests
    export MAO_URL=http://localhost:8001 MAO_EMAIL=admin@example.com MAO_PASSWORD='...'
    python docs/examples/support_triage.py "I was charged twice for order 1042"

The signed-in user needs the Service User or Super Admin role. Set MAO_MODEL to
use another imported Ollama model (default llama3.2).
"""
import os
import sys
import time

import requests

BASE = os.environ.get("MAO_URL", "http://localhost:8001").rstrip("/") + "/api/v1"
MODEL = os.environ.get("MAO_MODEL", "llama3.2")

TRIAGE_PROMPT = """You triage customer support messages for an online shop.
Pick exactly one category:
- refund: the customer wants money back, was charged wrongly, or wants to return or cancel an order
- technical: something doesn't work (login, app, website, device, error messages)
- general: anything else (opening hours, shipping times, product questions, feedback)

Put the category in data.category, in lower case.
Copy the customer's message word for word into "message"; the next agent reads it from there."""

SPECIALISTS = {
    "refund": (
        "Refund agent",
        ("You handle refund and billing requests for an online shop. Be warm and brief. "
         "Ask for the order number if it is missing. Explain that refunds reach the original "
         "payment method within 5 to 7 business days. Never promise a refund for an order you "
         "haven't seen; say a colleague will confirm it."),
    ),
    "technical": (
        "Technical support agent",
        ("You are first-line technical support for an online shop's website and app. Give at "
         "most three numbered troubleshooting steps, simplest first. If the steps don't help, "
         "ask for the device, browser or app version and the exact error message."),
    ),
    "general": (
        "General enquiries agent",
        ("You answer general questions for an online shop: shipping, opening hours, products "
         "and feedback. Answer in two or three sentences. If you don't know a fact, say so and "
         "offer to pass the question on."),
    ),
}


def agent_body(name, description, prompt, structured=False):
    config = {"llm_provider": "ollama", "model_name": MODEL, "model": MODEL,
              "temperature": 0.0 if structured else 0.4, "max_tokens": 600}
    if structured:
        # Ask for {thought, status, data, message} JSON so edges can route on data.category.
        config["use_standard_response_format"] = True
    return {"name": name, "description": description, "type": "router" if structured else "conversational",
            "status": "active", "version": "1.0", "system_prompt": prompt, "config": config}


def chain_body(triage_id, specialist_ids):
    def node(node_id, node_type, label, x, y, agent_id=None):
        return {"node_id": node_id, "node_type": node_type, "label": label, "agent_id": agent_id,
                "position_x": x, "position_y": y}

    def routed_to(category):
        return {"rules": [{"field": "data.category", "operator": "eq", "value": category}]}

    nodes = [
        node("start", "start", "Start", 0, 200),
        node("triage", "agent", "Triage", 250, 200, triage_id),
        node("refund", "agent", "Refund", 550, 50, specialist_ids["refund"]),
        node("technical", "agent", "Technical", 550, 200, specialist_ids["technical"]),
        node("general", "agent", "General", 550, 350, specialist_ids["general"]),
        node("end", "end", "End", 850, 200),
    ]
    edges = [
        {"edge_id": "e-start-triage", "source_node_id": "start", "target_node_id": "triage"},
        {"edge_id": "e-refund", "source_node_id": "triage", "target_node_id": "refund",
         "label": "refund", "condition": routed_to("refund")},
        {"edge_id": "e-technical", "source_node_id": "triage", "target_node_id": "technical",
         "label": "technical", "condition": routed_to("technical")},
        # Fallback: anything that isn't refund or technical, including a malformed category.
        {"edge_id": "e-general", "source_node_id": "triage", "target_node_id": "general",
         "label": "everything else", "condition": {"logic": "AND", "rules": [
             {"field": "data.category", "operator": "neq", "value": "refund"},
             {"field": "data.category", "operator": "neq", "value": "technical"},
         ]}},
    ] + [
        {"edge_id": f"e-{name}-end", "source_node_id": name, "target_node_id": "end"}
        for name in ("refund", "technical", "general")
    ]
    return {"name": "Support triage", "description": "Routes a customer message to a refund, "
            "technical or general agent.", "category": "examples", "tags": ["example", "routing"],
            "status": "active", "nodes": nodes, "edges": edges}


def main():
    message = " ".join(sys.argv[1:]) or "I was charged twice for order 1042"
    session = requests.Session()
    login = session.post(f"{BASE}/auth/login", json={
        "email": os.environ.get("MAO_EMAIL", "admin@example.com"),
        "password": os.environ["MAO_PASSWORD"],
    })
    login.raise_for_status()
    session.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

    # Names are unique, so a second run reuses what the first one created.
    existing_agents = {a["name"]: a["id"] for a in session.get(f"{BASE}/agents").json()}

    def create_agent(body):
        if body["name"] in existing_agents:
            return existing_agents[body["name"]]
        response = session.post(f"{BASE}/agents", json=body)
        response.raise_for_status()
        return response.json()["id"]

    triage_id = create_agent(agent_body("Support triage", "Classifies support messages", TRIAGE_PROMPT, True))
    specialist_ids = {key: create_agent(agent_body(name, f"Support: {key}", prompt))
                      for key, (name, prompt) in SPECIALISTS.items()}

    body = chain_body(triage_id, specialist_ids)
    chain_id = next((c["id"] for c in session.get(f"{BASE}/chains").json() if c["name"] == body["name"]), None)
    if chain_id is None:
        chain = session.post(f"{BASE}/chains", json=body)
        chain.raise_for_status()
        chain_id = chain.json()["id"]
    print(f"Workflow {chain_id}: open it under Workflows to see the graph.")

    run = session.post(f"{BASE}/chains/{chain_id}/execute", json={"input_data": {"message": message}})
    run.raise_for_status()
    execution_id = run.json()["id"]

    for _ in range(120):
        status = session.get(f"{BASE}/chains/executions/{execution_id}/status").json()
        if status["status"] in ("completed", "failed", "cancelled", "blocked", "awaiting_approval"):
            break
        time.sleep(2)
    result = session.get(f"{BASE}/chains/executions/{execution_id}").json()
    print("Status:", result["status"])
    triage_output = (result["node_results"].get("triage") or {}).get("output") or {}
    category = (triage_output.get("data") or {}).get("category")
    print("Routed to:", category)
    print("Answer:", (result.get("output_data") or {}).get("content", result.get("output_data")))


if __name__ == "__main__":
    main()
