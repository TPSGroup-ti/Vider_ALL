import unittest
from unittest.mock import Mock, patch
from brilla_ai_agent.omnia.connectors.mcp_http import MCPHTTPClient


class MCPHTTPTests(unittest.TestCase):
    @patch("brilla_ai_agent.omnia.connectors.mcp_http.requests.post")
    def test_initialize_and_tools_list_follow_mcp_json_rpc(self, post):
        init = Mock(status_code=200, headers={"Mcp-Session-Id": "session-123"},
                    headers_get=None, text='{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-03-26","capabilities":{},"serverInfo":{"name":"demo","version":"1"}}}')
        init.json.return_value = {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-03-26","capabilities":{},"serverInfo":{"name":"demo","version":"1"}}}
        tools = Mock(status_code=200)
        tools.headers.get.return_value = "application/json"
        tools.json.return_value = {"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"search","inputSchema":{"type":"object"}}]}}
        post.side_effect = [init, Mock(status_code=202, headers={}, content=b"", text=""), tools]
        client = MCPHTTPClient(allowed_hosts={"mcp.example.com"})
        result = client.list_tools("https://mcp.example.com/mcp")
        self.assertEqual(result[0]["name"], "search")
        self.assertEqual(post.call_args_list[2].kwargs["headers"]["Mcp-Session-Id"], "session-123")

    def test_requires_nonempty_host_allowlist(self):
        client = MCPHTTPClient()
        with self.assertRaises(ValueError):
            client.list_tools("https://mcp.example.com/mcp")

    def test_rejects_non_https_or_unapproved_host(self):
        client = MCPHTTPClient(allowed_hosts={"mcp.example.com"})
        with self.assertRaises(ValueError):
            client.list_tools("http://mcp.example.com/mcp")
        with self.assertRaises(ValueError):
            client.list_tools("https://other.example.com/mcp")


if __name__ == "__main__":
    unittest.main()
