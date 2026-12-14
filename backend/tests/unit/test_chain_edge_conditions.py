"""Edge-condition operators, including the spellings the workflow editor saves."""
import pytest

from shared.services.chain_orchestrator import ChainOrchestratorService


@pytest.fixture
def evaluate():
    service = object.__new__(ChainOrchestratorService)  # _evaluate_condition needs no state
    return lambda rules, output, logic="AND": service._evaluate_condition(
        {"rules": rules, "logic": logic}, output
    )


TRIAGE_OUTPUT = {
    "thought": "Customer wants money back.",
    "status": "success",
    "data": {"category": "refund", "priority": 2},
    "message": "Refund request for order 1234",
}


@pytest.mark.parametrize("operator", ["eq", "equals", "EQUALS", "=="])
def test_equals_spellings_match(evaluate, operator):
    assert evaluate([{"field": "data.category", "operator": operator, "value": "refund"}], TRIAGE_OUTPUT)
    assert not evaluate([{"field": "data.category", "operator": operator, "value": "technical"}], TRIAGE_OUTPUT)


@pytest.mark.parametrize("operator", ["neq", "not_equals", "!="])
def test_not_equals_spellings(evaluate, operator):
    assert evaluate([{"field": "data.category", "operator": operator, "value": "technical"}], TRIAGE_OUTPUT)
    assert not evaluate([{"field": "data.category", "operator": operator, "value": "refund"}], TRIAGE_OUTPUT)


def test_startswith_and_endswith(evaluate):
    assert evaluate([{"field": "message", "operator": "startswith", "value": "Refund"}], TRIAGE_OUTPUT)
    assert evaluate([{"field": "message", "operator": "starts_with", "value": "Refund"}], TRIAGE_OUTPUT)
    assert evaluate([{"field": "message", "operator": "endswith", "value": "1234"}], TRIAGE_OUTPUT)
    assert not evaluate([{"field": "message", "operator": "endswith", "value": "Refund"}], TRIAGE_OUTPUT)


def test_contains_on_nested_dict(evaluate):
    assert evaluate([{"field": "data", "operator": "contains", "value": "refund"}], TRIAGE_OUTPUT)


def test_numeric_and_exists(evaluate):
    assert evaluate([{"field": "data.priority", "operator": "lt", "value": "3"}], TRIAGE_OUTPUT)
    assert evaluate([{"field": "data.priority", "operator": "gt", "value": "1"}], TRIAGE_OUTPUT)
    assert evaluate([{"field": "data.category", "operator": "exists", "value": ""}], TRIAGE_OUTPUT)
    assert not evaluate([{"field": "data.missing", "operator": "exists", "value": ""}], TRIAGE_OUTPUT)


def test_unknown_operator_never_matches(evaluate):
    assert not evaluate([{"field": "status", "operator": "matches", "value": "success"}], TRIAGE_OUTPUT)


def test_and_or_logic(evaluate):
    rules = [
        {"field": "status", "operator": "equals", "value": "success"},
        {"field": "data.category", "operator": "equals", "value": "technical"},
    ]
    assert not evaluate(rules, TRIAGE_OUTPUT)
    assert evaluate(rules, TRIAGE_OUTPUT, logic="OR")
