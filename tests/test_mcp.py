"""End-to-end protocol test with the official client and a subprocess over stdio."""
import importlib.util
import json
import sys
import unittest

from desk import ROOT


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Install requirements-mcp.txt for the MCP test")
class Protocol(unittest.IsolatedAsyncioTestCase):
    async def test_roundtrip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        params = StdioServerParameters(command=sys.executable, args=["-m","desk","mcp"], cwd=str(ROOT),
                                       env={"ENABLE_SF_READ":"0"})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                self.assertEqual(names, {"get_opportunity","list_deal_risks","ask_playbook"})
                for tool, params, key, expected in [
                    ("get_opportunity", {"deal_id": "D-101"}, "origin", "synthetic"),
                    ("list_deal_risks", {"days": 14}, "flagged_value", 278000),
                    ("ask_playbook", {"question": "Core pricing?"}, "source", "P01"),
                ]:
                    result = await session.call_tool(tool, params)
                    self.assertFalse(result.isError)
                    data = result.structuredContent or json.loads(result.content[0].text)
                    self.assertEqual(data[key], expected)
                blocked = await session.call_tool("get_opportunity", {"deal_id":"sandbox"})
                self.assertTrue(blocked.isError)
