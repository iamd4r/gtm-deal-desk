"""Optional second reader: a language model reads the call through the Claude API, and this file checks its work.

The model proposes, code decides. A quote has to appear word for word in a turn that exists, and a
deal signal has to come from a buyer. A price must be one the local parser reads in that same quote.
A date must be one it can work out from it. Anything that fails is dropped and listed, so an invented
quote never reaches the CRM. `python -m desk calls-eval --engine claude` grades it on the same calls.
"""
from datetime import date

from .calls import SIGNALS, WHEN, money, resolve, review_call
from .integrations import claude

FIELDS = ("Amount", "CloseDate", "NextStep")
KEYS = [s["key"] for s in SIGNALS]
SPOT = {"turn": {"type": "integer"}, "quote": {"type": "string"}}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["updates", "signals"],
    "properties": {
        "updates": {"type": "array", "maxItems": 3, "items": {
            "type": "object", "additionalProperties": False, "required": ["field", "value", "turn", "quote"],
            "properties": {"field": {"type": "string", "enum": list(FIELDS)}, "value": {"type": "string"}, **SPOT}}},
        "signals": {"type": "array", "maxItems": 24, "items": {
            "type": "object", "additionalProperties": False, "required": ["signal", "turn", "quote"],
            "properties": {"signal": {"type": "string", "enum": KEYS}, **SPOT}}}}}
INSTRUCTION = """You read one sales call and report only what the people on it said.
Each turn has a number and a side. Copy every quote character for character from that turn.

Updates, at most one of each:
- Amount: an annual price in whole dollars, digits only, that a buyer says is agreed, approved or confirmed.
  Not a budget, a guess, a monthly price, another vendor's price or a number only the seller said.
- CloseDate: the day a buyer says they will sign, as YYYY-MM-DD, worked out from call_date.
  Not a go-live date, a meeting, a board vote or an NDA.
- NextStep: the most important follow-up either side committed to or asked for, in at most 200 characters.

Signals, buyers only, strongest quote first:
- metrics: puts a number on the problem or the result they want
- economic_buyer: says who controls or approves the money
- decision_criteria: says what the product must do or prove to win
- decision_process: describes the steps, people or meetings between now and a yes
- paper_process: mentions legal, security, procurement, contract terms or how signing happens
- pain: describes a problem they have now or had recently
- champion: acts, or promises to act, for the deal inside their company
- competition: names another vendor, the current one, or doing it themselves

Leave out anything you are not sure of. Empty lists are fine."""


def place(turns, item, buyers_only):
    """Where the quote sits in the call, or None if nobody (or the wrong side) said it."""
    n, quote = item.get("turn"), item.get("quote")
    if type(n) is not int or not 1 <= n <= len(turns) or not isinstance(quote, str) or not quote.strip():
        return None
    said, quote = turns[n - 1], quote.strip()
    start = said["text"].find(quote)
    if start < 0 or (buyers_only and said["ours"]):
        return None
    return {"turn": n, "start": start, "end": start + len(quote), "quote": quote}


def problem(turns, item, call):
    """Why a proposed update cannot stand, or None if the transcript backs it."""
    field, value = item.get("field"), item.get("value")
    spot = place(turns, item, field != "NextStep")
    if field not in FIELDS or not isinstance(value, str) or not value.strip():
        return "Not a field this tool can update."
    if not spot:
        return "That quote is not in the call, or a buyer did not say it."
    if field == "Amount":
        heard = [m["value"] for m in money(spot["quote"], 0, len(spot["quote"])) if m["period"] not in ("month", "head")]
        return None if value.isdecimal() and int(value) in heard else "The quote does not contain that price."
    if field == "CloseDate":
        days = {day.isoformat() for m in WHEN.finditer(spot["quote"]) if (day := resolve(m, call, None)[0])}
        return None if value in days else "The quote does not give that day."
    return None if len(value) <= 255 and value.isprintable() else "Too long for the Next Step field."


def read(text, call_date=None, ours=None):
    """The same shape as calls.review_call, with the model's checked answers in place of the local ones."""
    base = review_call(text, call_date, ours)
    turns, call = base["turns"], date.fromisoformat(call_date) if call_date else None
    sent = {"call_date": call_date, "turns": [{"turn": t["n"], "side": "seller" if t["ours"] else "buyer",
                                               "speaker": t["speaker"], "text": t["text"]} for t in turns]}
    out, usage = claude(INSTRUCTION, sent, "report_call", SCHEMA, max_tokens=4000)
    fields, dropped = dict.fromkeys(FIELDS), []
    for item in out.get("updates", []):
        why = problem(turns, item, call) or ("Proposed twice." if fields[item["field"]] else None)
        if why:
            dropped.append({"what": item.get("field"), "value": item.get("value"), "why": why})
        else:
            fields[item["field"]] = {"value": item["value"].strip(), **place(turns, item, False), "note": ""}
    signals = {k: {"heard": False, "evidence": []} for k in KEYS}
    for item in out.get("signals", []):
        spot = place(turns, item, True)
        if item.get("signal") in signals and spot:
            signals[item["signal"]]["heard"] = True
            signals[item["signal"]]["evidence"].append({**spot, "points": 0})
        else:
            dropped.append({"what": item.get("signal"), "value": item.get("quote"),
                            "why": "That quote is not in the call, or a buyer did not say it."})
    return {**base, "fields": fields, "signals": signals, "dropped": dropped, "usage": usage,
            "missing": [k for k in KEYS if not signals[k]["heard"]]}
