"""Create and run the "Review panel" example workflow through the REST API.

Three agents read the same proposal at the same time (benefits, risks, costs) and
a fourth one turns their notes into one recommendation.
See docs/examples/README.md#review-panel.

Usage:
    pip install requests
    export MAO_PASSWORD='...'       # see mao_client.py for the other settings
    python docs/examples/review_panel.py "Move our weekly newsletter to a daily one"
"""
import sys

from mao_client import Client, edge, node

REVIEWERS = {
    "benefits": "List the three strongest benefits of the proposal you are given, one short line each.",
    "risks": "List the three most serious risks of the proposal you are given, one short line each.",
    "costs": ("List what the proposal you are given would cost in money, time and people, in at most "
              "three short lines. Say which figures are missing. Never invent numbers."),
}

LEAD_PROMPT = """You chair a review panel. You get a record with the notes of three reviewers:
"benefits", "risks" and "costs". Ignore everything else in the record.
Weigh the notes against each other and answer with:
1. Recommendation: go ahead, go ahead with changes, or don't go ahead
2. The two reasons that mattered most
3. The first next step
Use only what the notes say."""


def chain_body(reviewer_ids, lead_id):
    rows = {"benefits": 50, "risks": 200, "costs": 350}
    return {
        "name": "Review panel",
        "description": "Three reviewers read a proposal in parallel; a lead sums up.",
        "category": "examples", "tags": ["example", "parallel"], "status": "active",
        "nodes": [
            node("start", "start", "Start", 0, 200),
            *[node(name, "agent", name.capitalize(), 300, y, reviewer_ids[name]) for name, y in rows.items()],
            # The lead waits for all three. input_map picks each reviewer's text by step.
            node("lead", "agent", "Recommendation", 600, 200, lead_id, {
                "input_map": {name: "{{%s.content}}" % name for name in rows},
            }),
            node("end", "end", "End", 900, 200),
        ],
        "edges": [
            *[edge("start", name) for name in rows],
            *[edge(name, "lead") for name in rows],
            edge("lead", "end"),
        ],
    }


def main():
    proposal = " ".join(sys.argv[1:]) or "Move our weekly newsletter to a daily one"
    client = Client()
    reviewer_ids = {name: client.agent(f"Panel: {name}", f"Reviews the {name} of a proposal", prompt)
                    for name, prompt in REVIEWERS.items()}
    lead_id = client.agent("Panel: lead", "Sums up the review panel", LEAD_PROMPT, temperature=0.2)
    chain_id = client.workflow(chain_body(reviewer_ids, lead_id))

    run = client.wait(client.run(chain_id, proposal))
    for name in REVIEWERS:
        output = (run["node_results"].get(name) or {}).get("output") or {}
        print(f"\n{name.capitalize()}:\n{output.get('content', output)}")
    print("\nRecommendation:\n" + str((run["output_data"] or {}).get("content", run["output_data"])))


if __name__ == "__main__":
    main()
