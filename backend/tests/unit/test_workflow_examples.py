"""The quickstart and the scripts in docs/examples must keep up with the code."""

import re
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from shared.models.chain import ChainNode, ChainNodeType
from shared.schemas.chain import ChainCreateRequest
from shared.services.chain_orchestrator import ChainOrchestratorService

REPO = Path(__file__).resolve().parents[3]
EXAMPLES = REPO / "docs" / "examples"

if not EXAMPLES.exists():
    pytest.skip("docs/examples not in this checkout", allow_module_level=True)


@pytest.fixture
def examples(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    import approved_reply
    import review_panel
    import support_triage

    yield {
        "support_triage": support_triage.chain_body(
            str(uuid4()), {name: str(uuid4()) for name in support_triage.SPECIALISTS}),
        "review_panel": review_panel.chain_body(
            {name: str(uuid4()) for name in review_panel.REVIEWERS}, str(uuid4())),
        "approved_reply": approved_reply.chain_body(str(uuid4()), str(uuid4())),
    }
    for name in ("approved_reply", "review_panel", "support_triage", "mao_client"):
        sys.modules.pop(name, None)


@pytest.fixture
def service():
    return object.__new__(ChainOrchestratorService)  # the methods used here need no state


def _taken(service, body, source, output):
    return {e["target_node_id"] for e in body["edges"]
            if e["source_node_id"] == source and service._evaluate_condition(e["condition"], output)}


def test_every_example_is_a_valid_connected_workflow(examples, service):
    for name, body in examples.items():
        chain = ChainCreateRequest(**body)
        ids = {n.node_id for n in chain.nodes}
        assert len(ids) == len(chain.nodes), name
        assert len({e.edge_id for e in chain.edges}) == len(chain.edges), name
        assert ids == {e.source_node_id for e in chain.edges} | {e.target_node_id for e in chain.edges}, name
        for node in chain.nodes:
            assert (node.agent_id is not None) == (node.node_type == ChainNodeType.AGENT), name
            if node.node_type == ChainNodeType.APPROVAL:
                assert service._approval_config_errors(ChainNode(node_id=node.node_id, config=node.config)) == []


@pytest.mark.parametrize("category, target", [
    ("refund", "refund"), ("technical", "technical"), ("general", "general"), ("Refunds!", "general"),
])
def test_triage_takes_exactly_one_branch(examples, service, category, target):
    output = {"data": {"category": category}, "message": "hi"}
    assert _taken(service, examples["support_triage"], "triage", output) == {target}


@pytest.mark.parametrize("decision, target", [
    ("approved", "end"), ("rejected", "revise"), ("expired", "revise"),
])
def test_approved_reply_routes_on_the_decision(examples, service, decision, target):
    output = {"content": "draft", "approval": {"decision": decision}}
    assert _taken(service, examples["approved_reply"], "review", output) == {target}


def test_review_panel_lead_reads_every_reviewer(examples, service):
    body = examples["review_panel"]
    reviewers = [e["source_node_id"] for e in body["edges"] if e["target_node_id"] == "lead"]
    lead = next(n for n in body["nodes"] if n["node_id"] == "lead")
    context = {"input": {"message": "x"}, "variables": {},
               "node_outputs": {name: {"content": f"{name} notes"} for name in reviewers}}
    resolved = {k: service._resolve_value(v, context) for k, v in lead["config"]["input_map"].items()}
    assert resolved == {name: f"{name} notes" for name in reviewers}


def test_quickstart_names_every_setting_compose_requires():
    required = set(re.findall(r"\$\{([A-Z_]+):\?", (REPO / "docker-compose.yml").read_text(encoding="utf-8")))
    quickstart = (REPO / "docs" / "QUICKSTART.md").read_text(encoding="utf-8")
    assert "POSTGRES_PASSWORD" in required
    assert {name for name in required if not re.search(rf"^{name}=", quickstart, re.MULTILINE)} == set()
