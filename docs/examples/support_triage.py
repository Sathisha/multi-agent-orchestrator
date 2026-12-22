"""Create and run the "Support triage" example workflow through the REST API.

Creates four agents (triage, refund, technical, general) on a local Ollama model
and a workflow that routes each message to one specialist, then runs it once.
See docs/workflow_usage.md#example-support-triage.

Usage:
    pip install requests
    export MAO_PASSWORD='...'       # see mao_client.py for the other settings
    python docs/examples/support_triage.py "I was charged twice for order 1042"

The signed-in user needs the Service User or Super Admin role.
"""
import sys

from mao_client import Client, edge, node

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


def chain_body(triage_id, specialist_ids):
    def category(operator, value):
        return {"field": "data.category", "operator": operator, "value": value}

    rows = {"refund": 50, "technical": 200, "general": 350}
    return {
        "name": "Support triage",
        "description": "Routes a customer message to a refund, technical or general agent.",
        "category": "examples", "tags": ["example", "routing"], "status": "active",
        "nodes": [
            node("start", "start", "Start", 0, 200),
            node("triage", "agent", "Triage", 250, 200, triage_id),
            *[node(name, "agent", name.capitalize(), 550, y, specialist_ids[name]) for name, y in rows.items()],
            node("end", "end", "End", 850, 200),
        ],
        "edges": [
            edge("start", "triage"),
            edge("triage", "refund", "refund", [category("eq", "refund")]),
            edge("triage", "technical", "technical", [category("eq", "technical")]),
            # Fallback: anything that isn't refund or technical, including a malformed category.
            edge("triage", "general", "everything else",
                 [category("neq", "refund"), category("neq", "technical")]),
            *[edge(name, "end") for name in rows],
        ],
    }


def main():
    message = " ".join(sys.argv[1:]) or "I was charged twice for order 1042"
    client = Client()
    # The standard response format asks for {thought, status, data, message} JSON, so
    # edges can route on data.category.
    triage_id = client.agent("Support triage", "Classifies support messages", TRIAGE_PROMPT, "router",
                             temperature=0.0, use_standard_response_format=True)
    specialist_ids = {key: client.agent(name, f"Support: {key}", prompt)
                      for key, (name, prompt) in SPECIALISTS.items()}
    chain_id = client.workflow(chain_body(triage_id, specialist_ids))

    run = client.wait(client.run(chain_id, message))
    triage_output = (run["node_results"].get("triage") or {}).get("output") or {}
    print("Routed to:", (triage_output.get("data") or {}).get("category"))
    print("Answer:", (run["output_data"] or {}).get("content", run["output_data"]))


if __name__ == "__main__":
    main()
