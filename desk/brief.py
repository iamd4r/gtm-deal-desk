"""Turn a full call review into the short version: what to change, what was said, what to ask next.

The command line and the MCP server both use this. Every quote is copied from the transcript.
"""
from .calls import SIGNALS

LABELS = {"Amount": "Annual amount", "CloseDate": "Signing date", "NextStep": "Next step"}


def brief(review):
    turns = review["turns"]

    def who(turn):
        return turns[turn - 1]["speaker"]

    updates = [{"field": f, "value": got["value"], "said_by": who(got["turn"]), "quote": got["quote"]}
               for f, got in review["fields"].items() if got]
    heard, ask = [], []
    for s in SIGNALS:
        found = review["signals"][s["key"]]["evidence"]
        if found:
            heard.append({"signal": s["name"], "said_by": who(found[0]["turn"]), "quote": found[0]["quote"]})
        else:
            ask.append({"signal": s["name"], "question": s["ask"]})
    return {"call_date": review["call_date"], "updates": updates, "heard": heard, "ask_next": ask,
            "watch": [{"said_by": who(w["turn"]), "quote": w["quote"]} for w in review["watch"]]}


def amount(value):
    return f"${int(value):,}"


def as_text(review):
    b = brief(review)
    sides = {side: ", ".join(s["name"] for s in review["speakers"] if s["ours"] is side) for side in (True, False)}
    lines = [f"Call on {b['call_date'] or 'an unknown date'}. Buyers: {sides[False] or 'unknown'}. "
             f"Our side: {sides[True] or 'unknown'}.", ""]
    found = {u["field"]: u for u in b["updates"]}
    for field, label in LABELS.items():
        u = found.get(field)
        value = "nothing the buyer confirmed" if not u else amount(u["value"]) if field == "Amount" else u["value"]
        lines.append(f"{label:<18}{value}")
        if u:
            lines.append(f"{'':<18}{u['said_by']}: \"{u['quote']}\"")
    lines += ["", f"Deal check, {len(b['heard'])} of {len(SIGNALS)} heard"]
    lines += [f"{h['signal']:<18}\"{h['quote']}\"" for h in b["heard"]]
    lines += [f"{a['signal']:<18}Not heard. Ask: {a['question']}" for a in b["ask_next"]]
    if b["watch"]:
        lines += ["", "Could slow this down"] + [f"{w['said_by']}: \"{w['quote']}\"" for w in b["watch"]]
    return "\n".join(lines)
