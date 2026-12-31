"""Read-only tools for an AI assistant, over stdio. There is no write tool and no token to leak.

Set DEAL_DESK_CSV to a Salesforce or HubSpot export to ask about your own pipeline. Without it the
tools answer from the made-up sample.
"""
import os
from datetime import date

try:
    from mcp.server.mcpserver import MCPServer as Server  # mcp 2
except ImportError:
    from mcp.server.fastmcp import FastMCP as Server  # mcp 1

from . import calls
from .brief import brief
from .integrations import Sandbox
from .pipeline import opportunity, report, report_file
from .playbook import ask

server = Server("Deal Desk")


@server.tool()
def review_call(transcript: str, call_date: str = "") -> dict:
    """Read a sales call. Returns CRM updates the buyer confirmed, the MEDDICC signals heard, what to
    ask next and what could slow the deal. Every quote is copied from the transcript. A person should
    approve each update. Pass call_date as YYYY-MM-DD so "next Friday" becomes a real date."""
    if call_date:
        date.fromisoformat(call_date)
    return brief(calls.review_call(transcript, call_date or None))


@server.tool()
def list_deal_risks(days: int = 14) -> dict:
    """List the open deals that need work, why, and what to do first. A deal is idle after `days`."""
    path = os.getenv("DEAL_DESK_CSV", "").strip()
    data = report_file(path, days) if path else report(days)
    return {"origin": "your export" if path else "synthetic", "as_of": data["as_of"], "open": data["open"],
            "flagged_value": data["flagged_value"],
            "deals": [{"id": r["id"], "account": r["account"], "amount": r["amount"], "flags": r["flags"],
                       "action": r["action"]} for r in data["deals"] if r["flag_count"]]}


@server.tool()
def get_opportunity(deal_id: str = "D-101") -> dict:
    """Read one sample deal. Use 'sandbox' for the single Salesforce sandbox record you enabled."""
    if deal_id == "sandbox":
        if os.getenv("ENABLE_SF_READ") != "1":
            raise ValueError("Salesforce read access is disabled.")
        row = Sandbox().read()
        return {"origin": "salesforce-sandbox", "record": {k: row[k] for k in
                ("Id", "StageName", "Amount", "CloseDate")}}
    return {"origin": "synthetic", "record": opportunity(deal_id)}


@server.tool()
def ask_playbook(question: str) -> dict:
    """Look up an approved answer in the sample Harbor HR playbook, word for word, or say it isn't there."""
    return ask(question)


if __name__ == "__main__":
    server.run(transport="stdio")
