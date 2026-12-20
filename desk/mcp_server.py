"""Read-only stdio tools. The model never receives a write tool or a token."""
import os

from mcp.server.fastmcp import FastMCP

from .integrations import Sandbox
from .pipeline import opportunity, report
from .playbook import ask

server = FastMCP("GTM Deal Desk")


@server.tool()
def get_opportunity(deal_id: str = "D-101") -> dict:
    """Read one local sample. Use 'sandbox' for the single explicitly enabled Salesforce record."""
    if deal_id == "sandbox":
        if os.getenv("ENABLE_SF_READ") != "1":
            raise ValueError("Salesforce read access is disabled.")
        row = Sandbox().read()
        return {"origin": "salesforce-sandbox", "record": {k: row[k] for k in
                ("Id", "StageName", "Amount", "CloseDate")}}
    return {"origin": "synthetic", "record": opportunity(deal_id)}


@server.tool()
def list_deal_risks(days: int = 14) -> dict:
    """List risks on the synthetic SQL snapshot only. No remote query or Slack post."""
    data = report(days)
    return {"origin": "synthetic", "as_of": data["as_of"], "flagged_value": data["flagged_value"],
            "deals": [{"id": r["id"], "account": r["account"], "flags": r["flags"],
                       "action": r["action"]} for r in data["deals"] if r["flag_count"]]}


@server.tool()
def ask_playbook(question: str) -> dict:
    """Look up a cited answer in the fictional Harbor HR demo policies."""
    return ask(question)


if __name__ == "__main__":
    server.run(transport="stdio")
