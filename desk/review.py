"""Keep extraction, independent evidence checks and the rep's decision separate."""
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from . import ROOT
from .integrations import claude

FIELDS = ("Amount", "CloseDate", "NextStep")
LOG = ROOT / ".local" / "reviews.jsonl"
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["updates"],
    "properties": {"updates": {"type": "array", "maxItems": 3, "items": {
        "type": "object", "additionalProperties": False,
        "properties": {"field": {"type": "string", "enum": list(FIELDS)},
                       "value": {"type": "string"}, "evidence": {"type": "string"}},
        "required": ["field", "value", "evidence"]}}},
}
INSTRUCTION = (
    "Extract only directly confirmed changes from lines starting Buyer:. Use the full verbatim line "
    "including Buyer: as evidence. Allowed fields are Amount (whole USD digits without separators, "
    "only an agreed annual price), CloseDate (explicit ISO signature date), NextStep (exact task after "
    "Next step:). No stage changes, estimates, budgets, or dates inferred from timing. One item per field. "
    "If uncertain, conflicting or absent, omit the field. Empty updates are allowed."
)


def check_value(field, value):
    if field not in FIELDS or not isinstance(value, str) or value != value.strip() or not value:
        raise ValueError("Invalid field or blank value.")
    if field == "Amount" and not re.fullmatch(r"[1-9]\d{0,8}", value, re.ASCII):
        raise ValueError("Use a positive whole-dollar amount with at most 9 digits.")
    if field == "CloseDate" and date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    if field == "NextStep" and (len(value) > 255 or not value.isprintable()):
        raise ValueError("Use one line of at most 255 printable characters.")
    return value


def buyer_lines(text):
    if not text.strip() or len(text) > 40000:
        raise ValueError("Enter a transcript of 1 to 40,000 characters.")
    return [line.strip() for line in text.splitlines() if line.strip().startswith("Buyer:")]


def literal(line):
    """Offline baseline for deliberately explicit calls. Uncertain lines fail closed."""
    patterns = {
        "Amount": r"Buyer: (?:We agreed on|The agreed annual price is) \$([1-9][\d,]*)(?: per year| annually)?(?: for the full rollout)?\.?",
        "CloseDate": r"Buyer: (?:Our (?:target )?signature date is|We will sign on) (\d{4}-\d{2}-\d{2})\.?(?: The CFO still has to sign\.)?",
        "NextStep": r"Buyer: Next step: (.{1,255})",
    }
    for field, pattern in patterns.items():
        match = re.fullmatch(pattern, line, re.I)
        if match:
            value = match[1]
            if field == "Amount":
                if not re.fullmatch(r"\d+|\d{1,3}(?:,\d{3})+", value):
                    return None
                value = value.replace(",", "")
            return {"field": field, "value": value, "evidence": line}


def grounded(row, lines):
    """Check provenance and value presence. A quote alone cannot prove intent."""
    if not isinstance(row, dict) or set(row) != {"field", "value", "evidence"}:
        return False
    f, v, q = row["field"], row["value"], row["evidence"]
    if q not in lines or f not in FIELDS:
        return False
    try:
        check_value(f, v)
    except (ValueError, TypeError):
        return False
    if re.search(r"\b(no|not|never|maybe|might|tentative|budget|estimate|instead|ignore)\b", q, re.I):
        return False
    if f == "Amount":
        prices = re.findall(r"\$([0-9][0-9,]*)(?![\d,]|\.\d)", q)
        return (len(prices) == 1 and prices[0] in (v, format(int(v), ","))
                and re.search(r"\b(agreed|confirmed|approved)\b", q, re.I) is not None
                and re.search(r"\b(annual|annually|per year)\b", q, re.I) is not None)
    if f == "CloseDate":
        return re.findall(r"\b\d{4}-\d{2}-\d{2}\b", q) == [v] and bool(
            re.search(r"\b(sign|signing|signature|close date)\b", q, re.I))
    return q.removeprefix("Buyer: ").lower().startswith("next step: ") and q.split(": ", 2)[-1] == v


def stated(lines):
    """Every amount or date a buyer line states in a form the evidence check accepts.

    Used only to detect conflicts. Without it, a correction worded differently from the offline
    pattern ("Sorry, correction. We agreed on $57,000 per year") was ignored and the superseded
    value was proposed.
    """
    rows = []
    for line in lines:
        for price in re.findall(r"\$([0-9][0-9,]*)(?![\d,]|\.\d)", line):
            if re.fullmatch(r"\d+|\d{1,3}(?:,\d{3})+", price):
                rows.append({"field": "Amount", "value": price.replace(",", ""), "evidence": line})
        for day in re.findall(r"\b\d{4}-\d{2}-\d{2}\b", line):
            rows.append({"field": "CloseDate", "value": day, "evidence": line})
    return [r for r in rows if grounded(r, lines)]


def propose(text, use_claude=False):
    lines = buyer_lines(text)
    explicit = [r for line in lines if (r := literal(line))]
    if use_claude:
        out, _ = claude(INSTRUCTION, {"transcript": text}, "draft_fields", SCHEMA)
        if set(out) != {"updates"} or not isinstance(out["updates"], list) or len(out["updates"]) > 3:
            raise ValueError("Malformed response. No changes staged.")
        rows = out["updates"]
    else:
        rows = explicit
    accepted = [r for r in rows if grounded(r, lines)]
    mentions = stated(lines)
    result = []
    for f in FIELDS:
        values = {r["value"] for r in accepted + explicit + mentions if r["field"] == f}
        matches = [r for r in accepted if r["field"] == f]
        if len(values) == 1 and len(matches) == 1:
            result.append(matches[0])
    return result


def decision(rows, choices):
    """None means skip. Edited fields remain explicit rep decisions."""
    if set(choices) != {r["field"] for r in rows}:
        raise ValueError("Decide each proposed field and only those fields.")
    patch, marks = {}, {}
    for row in rows:
        key = row["field"]
        value = choices[key]
        if value is None:
            marks[key] = "skipped"
            continue
        check_value(key, value)
        marks[key] = "accepted" if value == row["value"] else "edited"
        patch[key] = value
    return patch, marks


def log_review(marks, source, destination, path=LOG):
    # No account names, field values, tokens or transcript content in the metrics log.
    record = {"time": datetime.now(timezone.utc).isoformat(), "source": source,
              "destination": destination, "fields": marks}
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("a", encoding="utf8") as f:
        f.write(json.dumps(record) + "\n")


def metrics(path=LOG):
    counts = {}
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            for key, status in row["fields"].items():
                for group in ("all", key):
                    label = f"{row['source']} / {row['destination']} / {group}"
                    counts.setdefault(label, Counter())[status] += 1
    return {key: {"reviewed": c.total(), "accepted": c["accepted"], "edited": c["edited"],
                  "skipped": c["skipped"], "agreement": round(c["accepted"]/c.total(), 4)}
            for key, c in counts.items()}
