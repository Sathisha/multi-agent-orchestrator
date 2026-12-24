"""Create and run the "Approved reply" example workflow through the REST API.

An agent drafts a reply to a customer, a person approves or rejects it, and a
rejected draft goes to a second agent with the reviewer's reason. The whole run
has a cost budget. See docs/examples/README.md#approved-reply.

Usage:
    pip install requests
    export MAO_PASSWORD='...'       # see mao_client.py for the other settings
    python docs/examples/approved_reply.py "My parcel is a week late"

The script asks for your decision in the terminal. Leave it waiting to decide on
the Approvals page instead. The signed-in user needs the Service User or Super
Admin role.
"""
import sys

from mao_client import Client, edge, node

DRAFT_PROMPT = """You write replies to customers of an online shop.
Answer in at most five sentences: thank the customer, address the problem, say what happens next.
Never promise a refund, a discount or a date. Answer with the reply only."""

REVISE_PROMPT = """You correct replies to customers of an online shop.
You get a record: "content" is the draft, and "reason" inside "approval" is why a reviewer
rejected it. Ignore everything else in the record.
Rewrite the draft so that the reviewer's objection is met. Answer with the new reply only."""


def chain_body(draft_id, revise_id):
    def decided(operator):
        return [{"field": "approval.decision", "operator": operator, "value": "approved"}]

    return {
        "name": "Approved reply",
        "description": "Drafts a customer reply, waits for a reviewer, and rewrites a rejected draft.",
        "category": "examples", "tags": ["example", "approval", "budget"], "status": "active",
        "max_cost_usd": 0.05,
        "nodes": [
            node("start", "start", "Start", 0, 200),
            node("draft", "agent", "Draft reply", 250, 200, draft_id),
            node("review", "approval", "Check the reply", 500, 200, config={
                "instructions": "Is the reply correct, polite and free of promises we can't keep? "
                                "If you reject it, say what to change.",
                "on_reject": "continue",
                "timeout_hours": 24,
            }),
            node("revise", "agent", "Rewrite", 750, 350, revise_id),
            node("end", "end", "End", 1000, 200),
        ],
        "edges": [
            edge("start", "draft"),
            edge("draft", "review"),
            edge("review", "end", "approved", decided("eq")),
            # "Not approved" also covers a request nobody answered in time (expired).
            edge("review", "revise", "rejected", decided("neq")),
            edge("revise", "end"),
        ],
    }


def decide(client, execution_id):
    """Show what waits for approval and send the decision typed in the terminal."""
    approval = client.call("GET", f"/chains/executions/{execution_id}/status")["pending_approvals"][0]
    print("\nDraft:\n" + str(approval["arguments"].get("content")))
    print("\n" + approval["instructions"])
    reason = input("Press Enter to approve, or type what to change: ").strip()
    if reason:
        client.call("POST", f"/tool-approvals/{approval['id']}/reject", {"reason": reason})
    else:
        client.call("POST", f"/tool-approvals/{approval['id']}/approve")


def main():
    message = " ".join(sys.argv[1:]) or "My parcel is a week late and nobody answers my emails"
    client = Client()
    draft_id = client.agent("Reply writer", "Drafts replies to customers", DRAFT_PROMPT)
    revise_id = client.agent("Reply editor", "Rewrites rejected replies", REVISE_PROMPT)
    chain_id = client.workflow(chain_body(draft_id, revise_id))

    execution_id = client.run(chain_id, message)
    run = client.wait(execution_id)
    if run["status"] == "awaiting_approval":
        decide(client, execution_id)
        run = client.wait(execution_id, until=("completed", "failed", "cancelled", "blocked"))
    print("\nReply to send:\n" + str((run["output_data"] or {}).get("content", run["output_data"])))
    print(f"\nTokens: {run['tokens_used']}, cost: {run['cost']} USD")


if __name__ == "__main__":
    main()
