"""MCP server that records approved reservations: python -m parking_bot.mcp_server

Exposes one tool, `record_reservation`, over streamable HTTP. Hardening:
- every request needs `Authorization: Bearer <MCP_AUTH_TOKEN>` (constant-time check, 401 otherwise);
- the server refuses to start without a token (fail closed) and binds to localhost by default;
- the tool cannot choose the output file and its inputs are validated (no forged lines).
"""
import hmac
import json
import logging
from pathlib import Path

import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette

from parking_bot import reservation_log
from parking_bot.config import get_settings

log = logging.getLogger(__name__)


class BearerAuthMiddleware:
    """Pure ASGI middleware (no response buffering, so MCP streaming keeps working)."""

    def __init__(self, app, token: str):
        if not token:
            raise ValueError("MCP_AUTH_TOKEN is empty: refusing to run an unauthenticated server")
        self.app, self._token = app, token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            header = dict(scope["headers"]).get(b"authorization", b"")
            scheme, _, supplied = header.partition(b" ")
            if scheme.lower() != b"bearer" or not hmac.compare_digest(supplied.strip(), self._token):
                log.warning("Rejected unauthorized request to %s", scope.get("path"))
                body = json.dumps({"error": "unauthorized"}).encode()
                await send({"type": "http.response.start", "status": 401, "headers": [
                    (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def build_server(path: Path, host: str = "127.0.0.1", port: int = 8765) -> FastMCP:
    mcp = FastMCP("safepark-reservations", host=host, port=port, stateless_http=True, json_response=True)

    @mcp.tool()
    def record_reservation(name: str, car_number: str, period: str, approval_time: str) -> str:
        """Append an administrator-approved reservation to the confirmed-reservations file as
        `Name | Car Number | Reservation Period | Approval Time`."""
        try:
            line = reservation_log.record(path, name, car_number, period, approval_time)
        except ValueError as exc:  # invalid input: report it to the caller, never write anything
            raise ValueError(f"Reservation rejected: {exc}") from exc
        log.info("Recorded reservation: %s", line)
        return f"Recorded: {line}"

    return mcp


def build_app(token: str, path: Path, host: str = "127.0.0.1", port: int = 8765) -> Starlette:
    if not token:  # Starlette builds middleware lazily, so check here to fail at startup, not on request 1
        raise ValueError("MCP_AUTH_TOKEN is empty: refusing to run an unauthenticated server")
    app = build_server(path, host, port).streamable_http_app()
    app.add_middleware(BearerAuthMiddleware, token=token)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    s = get_settings()
    app = build_app(s.mcp_auth_token, s.reservations_path, s.mcp_host, s.mcp_port)  # raises if no token
    log.info("MCP server on %s, writing to %s", s.mcp_url, s.reservations_path)
    uvicorn.run(app, host=s.mcp_host, port=s.mcp_port, log_level="warning")


if __name__ == "__main__":
    main()
