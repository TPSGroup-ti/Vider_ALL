from __future__ import annotations

import json
import os
from urllib.parse import urlparse

import requests


class MCPHTTPClient:
    """Minimal MCP Streamable HTTP client for JSON responses (no redirects)."""

    def __init__(self, *, allowed_hosts: set[str] | None = None, timeout: int = 30):
        self.allowed_hosts = {host.lower() for host in (allowed_hosts or set())}
        self.timeout = max(5, min(timeout, 120))

    def _validate(self, endpoint: str) -> str:
        parsed = urlparse(endpoint)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("MCP endpoint must use HTTPS and contain no embedded credentials")
        if not self.allowed_hosts:
            raise ValueError("OMNIA_MCP_ALLOWED_HOSTS must contain an explicit hostname allowlist")
        if parsed.hostname.lower() not in self.allowed_hosts:
            raise ValueError("MCP host is not in the configured allowlist")
        return endpoint

    def _post(self, endpoint: str, payload: dict, headers: dict):
        response = requests.post(
            endpoint, json=payload,
            headers={**headers, "Content-Type": "application/json",
                     "Accept": "application/json, text/event-stream"},
            timeout=self.timeout, allow_redirects=False,
        )
        response.raise_for_status()
        if response.status_code == 202 or not response.content:
            return None, response.headers.get("Mcp-Session-Id")
        content_type = response.headers.get("Content-Type", "")
        if "text/event-stream" in content_type:
            data_lines = [line[5:].strip() for line in response.text.splitlines()
                          if line.startswith("data:")]
            if not data_lines:
                raise RuntimeError("MCP server returned an empty event stream")
            data = json.loads(data_lines[-1])
        else:
            data = response.json()
        if "error" in data:
            raise RuntimeError("MCP server returned a JSON-RPC error")
        return data.get("result"), response.headers.get("Mcp-Session-Id")

    def _initialize(self, endpoint: str, headers: dict):
        init_payload = {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26",
                       "capabilities": {}, "clientInfo": {"name": "brilla-omnia", "version": "0.2.0"}}
        }
        result, session = self._post(endpoint, init_payload, headers)
        if not result:
            raise RuntimeError("MCP initialize did not return a result")
        session_headers = dict(headers)
        if session:
            session_headers["Mcp-Session-Id"] = session
        self._post(endpoint, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session_headers)
        return session_headers

    def list_tools(self, endpoint: str, *, api_key_env: str | None = None) -> list[dict]:
        endpoint = self._validate(endpoint)
        headers = {}
        if api_key_env:
            token = os.getenv(api_key_env)
            if not token:
                raise ValueError(f"Missing credential environment variable: {api_key_env}")
            headers["Authorization"] = f"Bearer {token}"
        session_headers = self._initialize(endpoint, headers)
        result, _ = self._post(endpoint, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, session_headers)
        if not isinstance(result, dict) or not isinstance(result.get("tools"), list):
            raise RuntimeError("MCP tools/list response is invalid")
        return result["tools"]

    def call_tool(self, endpoint: str, tool_name: str, arguments: dict, *,
                  api_key_env: str | None = None) -> dict:
        endpoint = self._validate(endpoint)
        headers = {}
        if api_key_env:
            token = os.getenv(api_key_env)
            if not token:
                raise ValueError(f"Missing credential environment variable: {api_key_env}")
            headers["Authorization"] = f"Bearer {token}"
        session_headers = self._initialize(endpoint, headers)
        result, _ = self._post(endpoint, {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments}
        }, session_headers)
        if not isinstance(result, dict):
            raise RuntimeError("MCP tools/call response is invalid")
        return result
