"""
The OpenAPI spec is the contract the frontend's typed client is generated from
(docs/api/openapi.json -> frontend/src/api/generated/schema.ts). These tests keep
the spec usable for that: unique operations, and request shapes the frontend sends.
"""

import json
import warnings
from pathlib import Path

import pytest
from fastapi import FastAPI

from shared.api import api_router
from shared.models.tool import ToolUpdateRequest

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def spec():
    app = FastAPI()
    app.include_router(api_router, prefix="/api/v1")
    with warnings.catch_warnings():
        # FastAPI warns on duplicate operation ids, e.g. two routers serving one path.
        warnings.simplefilter("error", UserWarning)
        return app.openapi()


def _body_ref(spec, path, method):
    content = spec["paths"][path][method]["requestBody"]["content"]["application/json"]
    return content["schema"]["$ref"].rsplit("/", 1)[-1]


def test_operation_ids_are_unique(spec):
    ids = [op["operationId"] for ops in spec["paths"].values() for op in ops.values()]
    assert len(ids) == len(set(ids))


def test_refresh_token_is_sent_in_the_body_not_the_url(spec):
    op = spec["paths"]["/api/v1/auth/refresh"]["post"]
    assert not [p for p in op.get("parameters", []) if p["in"] == "query"]
    assert _body_ref(spec, "/api/v1/auth/refresh", "post") == "RefreshTokenRequest"


def test_tool_update_is_partial(spec):
    assert _body_ref(spec, "/api/v1/tools/{tool_id}", "put") == "ToolUpdateRequest"
    assert "required" not in spec["components"]["schemas"]["ToolUpdateRequest"]
    # Only fields sent are applied (the service uses exclude_unset).
    assert ToolUpdateRequest(status="active").model_dump(exclude_unset=True) == {"status": "active"}


def test_tool_response_carries_editor_fields(spec):
    props = spec["components"]["schemas"]["ToolResponse"]["properties"]
    for field in ("code", "entry_point", "timeout_seconds", "mcp_server_id", "mcp_tool_name"):
        assert field in props


def test_tool_execute_takes_tool_id_from_the_path(spec):
    schema = spec["components"]["schemas"][_body_ref(spec, "/api/v1/tools/{tool_id}/execute", "post")]
    assert "tool_id" not in schema.get("required", [])


def test_committed_spec_has_the_same_routes(spec):
    """CI compares the whole file; this catches a missing `make api-client` locally."""
    committed_path = REPO_ROOT / "docs" / "api" / "openapi.json"
    if not committed_path.exists():
        pytest.skip("docs/ not available")
    committed = json.loads(committed_path.read_text())
    api_paths = lambda paths: {p for p in paths if p.startswith("/api/v1/")}
    assert api_paths(committed["paths"]) == api_paths(spec["paths"]), "run `make api-client`"
