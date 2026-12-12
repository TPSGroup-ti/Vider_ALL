"""Small HTTP client for Vela Core / Brilla integrations."""
from __future__ import annotations

import httpx
from typing import Any


class VelaComputerAIClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 20.0):
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"X-API-Key": api_key},
            timeout=timeout,
        )

    async def health(self) -> dict[str, Any]:
        response = await self._client.get("/")
        response.raise_for_status()
        return response.json()

    async def list_desktops(self) -> dict[str, Any]:
        response = await self._client.get("/vm")
        response.raise_for_status()
        return response.json()

    async def create_desktop(self, name: str = "Brilla Desktop") -> dict[str, Any]:
        response = await self._client.post("/vm", json={"name": name})
        response.raise_for_status()
        return response.json()

    async def execute_desktop_action(self, vm_id: str, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._client.post(
            f"/vm/{vm_id}/desktop/command",
            json={"action": action, "params": params or {}},
        )
        response.raise_for_status()
        return response.json()

    async def close(self) -> None:
        await self._client.aclose()
