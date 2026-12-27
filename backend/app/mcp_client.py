
import json
import httpx


MCP_URL = "http://127.0.0.1:8001/mcp"
MCP_PROTOCOL_VERSION = "2025-03-26"


class TwiggyMCPClient:
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.session_id = None
        self.request_id = 0
        self.client = httpx.Client(timeout=60.0)

    def _headers(self):
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }

        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
            headers["MCP-Protocol-Version"] = MCP_PROTOCOL_VERSION

        return headers

    def _next_id(self):
        self.request_id += 1
        return self.request_id

    def _parse_response(self, response):
        response.raise_for_status()

        session_id = response.headers.get("Mcp-Session-Id")
        if session_id:
            self.session_id = session_id

        if not response.content:
            return None

        content_type = response.headers.get("content-type", "")

        if "text/event-stream" in content_type:
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    data = line[5:].strip()
                    if data:
                        return json.loads(data)

            return None

        return response.json()

    def _post(self, payload):
        response = self.client.post(
            MCP_URL,
            headers=self._headers(),
            json=payload
        )
        return self._parse_response(response)

    def initialize(self):
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {
                    "name": "twiggy-genie-ai",
                    "version": "1.0.0"
                }
            }
        }

        result = self._post(payload)

        if not result or "result" not in result:
            raise RuntimeError(f"MCP initialization failed: {result}")

        notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized"
        }

        self._post(notification)

        return result["result"]

    def list_tools(self):
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "tools/list",
            "params": {}
        }

        result = self._post(payload)

        if not result or "result" not in result:
            raise RuntimeError(f"MCP tools/list failed: {result}")

        return result["result"].get("tools", [])

    def call_tool(self, name: str, arguments: dict):
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "tools/call",
            "params": {
                "name": name,
                "arguments": arguments
            }
        }

        result = self._post(payload)

        if not result:
            raise RuntimeError("MCP returned an empty tool response")

        if "error" in result:
            raise RuntimeError(str(result["error"]))

        return result.get("result", {})

    def close(self):
        try:
            if self.session_id:
                self.client.delete(
                    MCP_URL,
                    headers=self._headers()
                )
        except httpx.HTTPError:
            pass
        finally:
            self.client.close()
