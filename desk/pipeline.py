"""Which open deals need work, and why. The flags are SQL (sql/risks.sql).

Runs on the sample portfolio, or on a CSV exported from Salesforce or HubSpot. web/pipeline.js is
the browser version, and tests/parity.test.cjs checks that both give the same answer.
"""
import csv
import io
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from . import SQL, TODAY

COLUMNS = {
    "id": "opportunityid opportunityid18 dealid recordid id",
    "account": "accountname account companyname company associatedcompany primarycompany customer client",
    "name": "opportunityname dealname opportunity deal name",
    "amount": "amount dealamount acv arr annualamount opportunityamount dealvalue value totalcontractvalue tcv",
    "stage": "stage stagename dealstage salesstage",
    "close_date": "closedate expectedclosedate closingdate targetclosedate",
    "next_step": "nextstep nextsteps nextaction",
    "last_activity": "lastactivity lastactivitydate lastcontacted lasttouch",
    "owner": "opportunityowner owner dealowner ownername opportunityownername accountexecutive salesrep",
    "contacts": "contacts numberofcontacts contactcount numberofassociatedcontacts contactroles",
    "buyer": "economicbuyer decisionmaker primarydecisionmaker",
}
NEEDED = {"amount": "Amount", "stage": "Stage", "close_date": "Close Date"}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
PHASES = (
    ("closed", re.compile(r"\b(?:won|lost|closed|dead|disqualified|abandoned)\b|closed ?(?:won|lost)", re.I)),
    ("late", re.compile(r"negotiat|contract|legal|verbal|commit|procure|paper|redline|sign", re.I)),
    ("early", re.compile(r"prospect|qualif|discover|needs|appoint|lead|new|intro|interest|research|connect", re.I)),
)
KNOWN = {"knows_contacts": 1, "knows_buyer": 1, "knows_activity": 1, "knows_next": 1}


def phase(stage):
    """early, middle, late or closed. Covers the default Salesforce and HubSpot stages."""
    return next((name for name, pattern in PHASES if pattern.search(stage or "")), "middle")


def to_amount(text):
    digits = re.sub(r"[^\d.]", "", text or "")
    return int(float(digits)) if re.fullmatch(r"\d+(?:\.\d*)?|\.\d+", digits) else 0


def day_first(values):
    """12/31/2026 or 31/12/2026? One value above 12 settles it for the whole column."""
    pairs = [m for v in values if (m := re.match(r"(\d{1,2})[/.](\d{1,2})[/.]\d", (v or "").strip()))]
    return any(int(m[1]) > 12 for m in pairs) and not any(int(m[2]) > 12 for m in pairs)


def to_day(text, dmy=False):
    t = (text or "").strip()
    if m := re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif m := re.match(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2})(?!\d)", t):
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        mo, d = (b, a) if dmy else (a, b)
        y += 2000 if y < 100 else 0
    elif m := re.match(r"([A-Za-z]{3})[a-z]*\.? (\d{1,2}),? (\d{4})", t):
        mo, d, y = MONTHS.index(m[1].lower()) + 1 if m[1].lower() in MONTHS else 0, int(m[2]), int(m[3])
    elif m := re.match(r"(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ -](\d{4})", t):
        d, mo, y = int(m[1]), MONTHS.index(m[2].lower()) + 1 if m[2].lower() in MONTHS else 0, int(m[3])
    else:
        return None
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def read_csv(text):
    """Turn a CRM export into deals. Returns (deals, notes, which columns we can trust)."""
    text = text.lstrip("\ufeff")
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first.count)
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise ValueError("That file has no rows under its header.")
    keys = [re.sub(r"[^a-z0-9]", "", c.lower()) for c in rows[0]]
    where = {}
    for field, names in COLUMNS.items():
        spot = next((keys.index(n) for n in names.split() if n in keys), None)
        if spot is not None:
            where[field] = spot
    lost = [label for field, label in NEEDED.items() if field not in where]
    if "account" not in where and "name" not in where:
        lost.insert(0, "Account Name")
    if lost:
        raise ValueError("Add these columns to the export and try again: " + ", ".join(lost) + ".")

    def cell(row, field):
        spot = where.get(field)
        return row[spot].strip() if spot is not None and spot < len(row) else ""

    body = rows[1:]
    dmy = day_first([cell(r, f) for r in body for f in ("close_date", "last_activity")])
    deals, notes, seen = [], [], set()
    for n, r in enumerate(body, 1):
        name = cell(r, "account") or cell(r, "name")
        stage = cell(r, "stage")
        close = to_day(cell(r, "close_date"), dmy)
        if not name or not stage or not close:
            notes.append(f"Row {n + 1} skipped: it needs a name, a stage and a close date.")
            continue
        key = cell(r, "id") or f"R{n:03d}"
        if key in seen:
            notes.append(f"Row {n + 1} skipped: {key} appears twice.")
            continue
        seen.add(key)
        contacts = re.match(r"\d+", cell(r, "contacts"))
        deals.append({"id": key, "account": name, "amount": to_amount(cell(r, "amount")), "stage": stage,
                      "close_date": close, "next_step": cell(r, "next_step"),
                      "last_activity": to_day(cell(r, "last_activity"), dmy), "owner": cell(r, "owner"),
                      "contact_count": int(contacts[0]) if contacts else 0,
                      "has_buyer": int(cell(r, "buyer").lower() not in ("", "no", "false", "0", "n", "none", "-"))})
    if not deals:
        raise ValueError("No usable deals in that file. Each row needs a name, a stage and a close date.")
    known = {"knows_contacts": int("contacts" in where), "knows_buyer": int("buyer" in where),
             "knows_activity": int("last_activity" in where), "knows_next": int("next_step" in where)}
    return deals, notes, known


def database(deals=None):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.create_function("phase", 1, phase, deterministic=True)
    conn.executescript((SQL / "schema.sql").read_text(encoding="utf8"))
    if deals is None:
        conn.executescript((SQL / "seed.sql").read_text(encoding="utf8"))
    else:
        conn.executemany("INSERT INTO deals VALUES (:id, :account, :amount, :stage, :close_date, :next_step, "
                         ":last_activity, :owner, :contact_count, :has_buyer)", deals)
    return conn


def sample_deals():
    """The sample portfolio in the same shape as an imported file."""
    with closing(database()) as conn:
        rows = conn.execute("""SELECT d.*, COUNT(c.contact_id) AS n,
                                      COALESCE(MAX(c.role = 'Economic buyer'), 0) AS b
                               FROM deals d LEFT JOIN contacts c ON c.deal_id = d.id GROUP BY d.id ORDER BY d.id""")
        return [{**{k: r[k] for k in ("id", "account", "amount", "stage", "close_date", "next_step",
                                      "last_activity", "owner")}, "contact_count": r["n"], "has_buyer": r["b"]}
                for r in rows]


def opportunity(deal_id="D-101"):
    with closing(database()) as conn:
        row = conn.execute("SELECT * FROM deals WHERE id=?", (deal_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown sample deal ID.")
    return {"Id": row["id"], "Name": row["account"], "StageName": row["stage"],
            "Amount": row["amount"], "CloseDate": row["close_date"], "NextStep": row["next_step"]}


def flag_labels(r):
    return [label for key, label in (
        ("stale", f"{r['age_days']}d idle"), ("never_contacted", "No activity"),
        ("single_contact", "One contact"), ("no_contacts", "No contacts"),
        ("missing_buyer", "No economic buyer"), ("past_close", "Close date passed"),
        ("closing_early", f"Closes in {r['days_to_close']}d, still {r['stage']}"),
        ("no_next_step", "No next step")) if r[key]]


def next_move(r):
    """The one thing to do first."""
    for key, move in (
            ("past_close", "Agree a new signing date, or close it out."),
            ("no_contacts", "Find a project sponsor."),
            ("missing_buyer", "Ask who signs the budget and request an introduction."),
            ("closing_early", "Move the date or move the deal. It is still early for this month."),
            ("single_contact", "Bring an operational lead into the next call."),
            ("never_contacted", "Log a first conversation."),
            ("stale", "Reconfirm timing and the next meeting."),
            ("no_next_step", "Agree a next step and put a date on it.")):
        if r[key]:
            return move
    return r["next_step"]


def report(days=14, as_of=TODAY, deals=None, known=None):
    if type(days) is not int or not 1 <= days <= 365:
        raise ValueError("Choose a staleness threshold of 1 to 365 days.")
    date.fromisoformat(as_of)
    with closing(database(deals)) as conn:
        rows = [dict(r) for r in conn.execute((SQL / "risks.sql").read_text(encoding="utf8"),
                                              {"as_of": as_of, "days": days, **(known or KNOWN)})]
    for r in rows:
        r["flags"], r["action"] = flag_labels(r), next_move(r)
    flagged = [r for r in rows if r["flag_count"]]
    return {"as_of": as_of, "days": days, "open": len(rows), "flagged": len(flagged),
            "value": sum(r["amount"] for r in rows), "flagged_value": sum(r["amount"] for r in flagged),
            "deals": rows}


def report_file(path, days=14, as_of=None):
    deals, notes, known = read_csv(Path(path).read_text(encoding="utf-8-sig"))
    return {**report(days, as_of or date.today().isoformat(), deals, known), "notes": notes}


def digest(snapshot, title="Sample data"):
    lines = [f"Deal review | {snapshot['as_of']} | {title} | Idle threshold {snapshot['days']}d",
             f"{snapshot['flagged']}/{snapshot['open']} open deals flagged | "
             f"${snapshot['flagged_value']:,} in flagged pipeline"]
    for r in snapshot["deals"]:
        if r["flags"]:
            owner = f" · {r['owner']}" if r["owner"] else ""
            lines.append(f"{r['account']} (${r['amount']:,}){owner} · {', '.join(r['flags'])}\n  {r['action']}")
    return "\n".join(lines)
