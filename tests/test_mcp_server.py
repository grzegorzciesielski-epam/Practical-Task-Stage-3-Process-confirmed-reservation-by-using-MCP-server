import asyncio

import pytest
from mcp.server.fastmcp.exceptions import ToolError
from starlette.testclient import TestClient

from parking_bot.mcp_server import build_app, build_server

TOKEN = "s3cret-token"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "test", "version": "0"}}}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture
def client(tmp_path):
    with TestClient(build_app(TOKEN, tmp_path / "r.txt"), base_url="http://127.0.0.1:8765") as c:
        yield c


@pytest.mark.parametrize("auth", [None, "Bearer wrong", "Basic " + TOKEN, "Bearer", TOKEN])
def test_requests_without_valid_bearer_token_are_rejected(client, auth):
    headers = {**HEADERS, **({"Authorization": auth} if auth else {})}
    response = client.post("/mcp", json=INIT, headers=headers)
    assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"


def test_request_with_valid_token_reaches_the_mcp_app(client):
    response = client.post("/mcp", json=INIT, headers={**HEADERS, "Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200 and "safepark-reservations" in response.text


def test_server_refuses_to_start_without_a_token(tmp_path):
    with pytest.raises(ValueError, match="MCP_AUTH_TOKEN"):
        build_app("", tmp_path / "r.txt")


def test_tool_writes_the_expected_line(tmp_path):
    path = tmp_path / "r.txt"
    args = {"name": "John Smith", "car_number": "WX 12345", "period": "a - b", "approval_time": "t"}
    asyncio.run(build_server(path).call_tool("record_reservation", args))
    assert path.read_text().strip() == "John Smith | WX 12345 | a - b | t"


def test_tool_rejects_forged_input_and_writes_nothing(tmp_path):
    path = tmp_path / "r.txt"
    args = {"name": "X\nEvil | AB 1 | p | t", "car_number": "WX 12345", "period": "a - b", "approval_time": "t"}
    with pytest.raises(ToolError, match="rejected"):
        asyncio.run(build_server(path).call_tool("record_reservation", args))
    assert not path.exists()
