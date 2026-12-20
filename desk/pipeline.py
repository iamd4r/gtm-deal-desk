"""Offline CRM and SQL risk report. SQL is the source of truth for the flags."""
import sqlite3
from contextlib import closing
from datetime import date

from . import SQL, TODAY


def database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    for name in ("schema", "seed"):
        conn.executescript((SQL / (name + ".sql")).read_text(encoding="utf8"))
    return conn


def opportunity(deal_id="D-101"):
    with closing(database()) as conn:
        row = conn.execute("SELECT * FROM deals WHERE id=?", (deal_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown sample deal ID.")
    return {"Id": row["id"], "Name": row["account"], "StageName": row["stage"],
            "Amount": row["amount"], "CloseDate": row["close_date"], "NextStep": row["next_step"]}


def report(days=14, as_of=TODAY):
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError("Choose a staleness threshold of 1 to 365 days.")
    date.fromisoformat(as_of)
    with closing(database()) as conn:
        rows = [dict(r) for r in conn.execute((SQL / "risks.sql").read_text(encoding="utf8"),
                                              {"as_of": as_of, "days": days})]
    for r in rows:
        r["flags"] = [label for key, label in (
            ("stale", f"{r['age_days']}d idle"), ("never_contacted", "No activity"),
            ("single_contact", "One contact"), ("no_contacts", "No contacts"),
            ("missing_buyer", "No economic buyer")) if r[key]]
        if r["no_contacts"]:
            action = "Find a project sponsor."
        elif r["missing_buyer"]:
            action = "Ask who signs the budget and request an introduction."
        elif r["single_contact"]:
            action = "Bring an operational lead into the next call."
        elif r["stale"]:
            action = "Reconfirm timing and the next meeting."
        else:
            action = r["next_step"]
        r["action"] = action
    flagged = [r for r in rows if r["flag_count"]]
    return {"as_of": as_of, "days": days, "open": len(rows), "flagged": len(flagged),
            "value": sum(r["amount"] for r in rows), "flagged_value": sum(r["amount"] for r in flagged),
            "deals": rows}


def digest(snapshot):
    lines = [f"Deal review | {snapshot['as_of']} | Sample data | Idle threshold {snapshot['days']}d",
             f"{snapshot['flagged']}/{snapshot['open']} open deals flagged | "
             f"${snapshot['flagged_value']:,} in flagged pipeline"]
    for r in snapshot["deals"]:
        if r["flags"]:
            lines.append(f"{r['account']} (${r['amount']:,}) · {r['owner']} · "
                         f"{', '.join(r['flags'])}\n  {r['action']}")
    return "\n".join(lines)
