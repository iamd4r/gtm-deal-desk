"""End to end: the official client starts the server as its own process and talks to it over stdio."""
import importlib.util
import json
import sys
import unittest

from desk import DATA, ROOT


@unittest.skipUnless(importlib.util.find_spec("mcp"), "Install requirements-mcp.txt for the MCP test")
class Protocol(unittest.IsolatedAsyncioTestCase):
    async def talk(self, steps, **env):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        params = StdioServerParameters(command=sys.executable, args=["-m", "desk", "mcp"], cwd=str(ROOT), env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await steps(session)

    async def test_every_tool_answers_and_none_can_write(self):
        async def steps(session):
            tools = (await session.list_tools()).tools
            self.assertEqual({t.name for t in tools}, {"review_call", "list_deal_risks", "get_opportunity", "ask_playbook"})
            call = (DATA / "samples/bayline.txt").read_text(encoding="utf8")
            for tool, arguments, check in [
                ("review_call", {"transcript": call, "call_date": "2026-12-18"}, lambda d: d["updates"][0]["value"] == "48000"),
                ("list_deal_risks", {"days": 14}, lambda d: d["flagged_value"] == 278000),
                ("get_opportunity", {"deal_id": "D-101"}, lambda d: d["origin"] == "synthetic"),
                ("ask_playbook", {"question": "Core pricing?"}, lambda d: d["source"] == "P01"),
            ]:
                result = await session.call_tool(tool, arguments)
                self.assertFalse(result.isError, tool)
                self.assertTrue(check(result.structuredContent or json.loads(result.content[0].text)), tool)
            for tool, arguments in [("get_opportunity", {"deal_id": "sandbox"}), ("review_call", {"transcript": ""}),
                                    ("review_call", {"transcript": call, "call_date": "Friday"})]:
                self.assertTrue((await session.call_tool(tool, arguments)).isError, arguments)
        await self.talk(steps, ENABLE_SF_READ="0")

    async def test_your_own_export(self):
        async def steps(session):
            result = await session.call_tool("list_deal_risks", {"days": 14})
            data = result.structuredContent or json.loads(result.content[0].text)
            self.assertEqual((data["origin"], data["open"]), ("your export", 5))
        await self.talk(steps, DEAL_DESK_CSV=str(DATA / "samples/salesforce_export.csv"))

    def test_recorded_exchange_still_happens(self):
        from desk.brief import brief
        from desk.calls import review_call
        saved = json.loads((ROOT / "reports/mcp-session.json").read_text(encoding="utf8"))
        asked = json.loads(saved["request"])
        text = (ROOT / asked["transcript"]).read_text(encoding="utf8")
        self.assertEqual(json.loads(saved["response"]), json.loads(json.dumps(brief(review_call(text, asked["call_date"])))))
