"""A workflow run's tokens and cost, summed from its agent nodes (schemas/chain.py)."""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from shared.schemas.chain import ChainExecutionListResponse, chain_run_usage


def test_sums_agent_nodes_and_ignores_bookkeeping_keys():
    node_results = {
        "a": {"output": {}, "usage": {"tokens_used": 100, "cost": 0.01}},
        "b": {"output": {}, "usage": {"tokens_used": 50, "cost": 0.005}},
        "c": {"output": {}},  # not an agent node
        "__states__": {"a": "COMPLETED"},
    }
    tokens, cost = chain_run_usage(node_results)
    assert tokens == 150
    assert abs(cost - 0.015) < 1e-9


def test_cost_unknown_if_any_node_has_no_price():
    assert chain_run_usage({
        "a": {"usage": {"tokens_used": 10, "cost": 0.01}},
        "b": {"usage": {"tokens_used": 5, "cost": None}},
    }) == (15, None)


def test_no_agent_nodes_means_no_usage():
    assert chain_run_usage({"__states__": {}}) == (None, None)
    assert chain_run_usage(None) == (None, None)


def test_list_response_reads_usage_from_the_orm_row():
    row = SimpleNamespace(
        id=uuid4(), chain_id=uuid4(), execution_name=None, status="completed",
        started_at=None, completed_at=None, duration_seconds=2, error_message=None,
        created_at=datetime.now(timezone.utc),
        node_results={"a": {"usage": {"tokens_used": 42, "cost": 0.0}}},
    )
    item = ChainExecutionListResponse.model_validate(row)
    assert item.tokens_used == 42 and item.cost == 0.0
    assert "node_results" not in item.model_dump()
