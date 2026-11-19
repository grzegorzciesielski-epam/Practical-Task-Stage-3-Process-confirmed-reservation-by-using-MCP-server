"""Client side of Stage 3: hands approved reservations to the MCP server (or writes the file directly).

Same shape as `Notifier` in admin.py: a small Protocol, a primary transport (MCP over HTTP) and a
fallback (direct file write, i.e. plain function calling) selected by `build_recorder`.
"""
import asyncio
from pathlib import Path
from typing import Protocol

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from parking_bot import reservation_log
from parking_bot.config import Settings


class Recorder(Protocol):
    def record(self, name: str, car_number: str, period: str, approved_at: str) -> None: ...


class FileRecorder:
    """Fallback: writes the line directly (no MCP server involved)."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def record(self, name: str, car_number: str, period: str, approved_at: str) -> None:
        reservation_log.record(self.path, name, car_number, period, approved_at)


class McpRecorder:
    """Calls the `record_reservation` tool of the MCP server, authenticating with a bearer token."""

    def __init__(self, url: str, token: str, timeout: float = 10.0, retries: int = 1):
        self.url, self.token, self.timeout, self.retries = url, token, timeout, retries

    async def _call(self, args: dict) -> None:
        headers = {"Authorization": f"Bearer {self.token}"}
        async with httpx.AsyncClient(headers=headers, timeout=self.timeout) as http_client:
            async with streamable_http_client(self.url, http_client=http_client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool("record_reservation", args)
        if result.isError:
            raise RuntimeError(f"MCP server refused the reservation: {result.content}")

    def record(self, name: str, car_number: str, period: str, approved_at: str) -> None:
        args = {"name": name, "car_number": car_number, "period": period, "approval_time": approved_at}
        for attempt in range(self.retries + 1):
            try:
                asyncio.run(asyncio.wait_for(self._call(args), self.timeout * 2))
                return
            except Exception:
                if attempt == self.retries:  # network/auth/validation errors all end up in the caller
                    raise


def build_recorder(settings: Settings) -> Recorder:
    if settings.mcp_auth_token:
        return McpRecorder(settings.mcp_url, settings.mcp_auth_token, settings.mcp_timeout)
    return FileRecorder(settings.reservations_path)
