"""Read a sales call and propose CRM updates, with the buyer's own words as proof.

Three rules hold everywhere in this file:
  1. Only a buyer can confirm a price or a signing date. A rep's number is reported, never proposed.
  2. Every proposal points at a turn and a character range. The quote is copied from the call,
     so it cannot be invented.
  3. When something is unclear, it is listed under "heard" with the reason it was not proposed.

web/engine.js is a line-for-line port. Both read data/signals.json, and tests/parity.test.cjs fails
if they disagree on a single character for any call in the repository.
"""
import base64
import json
import math
import re
from array import array
from datetime import date, timedelta

from . import DATA
from .retriever import stem

RULES = json.loads((DATA / "signals.json").read_text(encoding="utf8"))
FLAGS = re.I | re.ASCII
MONTHS = ("january february march april may june july august september october november "
          "december").split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
NOT_NAMES = {"call", "calls", "participants", "participant", "attendees", "type", "date", "time", "topic",
             "subject", "title", "duration", "location", "note", "notes", "summary", "agenda", "recording",
             "meeting", "present", "stage", "account", "company", "opportunity", "re", "from", "to", "cc",
             "next step", "next steps", "action items", "webvtt", "http", "https", "pricing", "budget",
             "status", "context", "goal", "goals", "background"}


def rx(pattern):
    return re.compile(pattern, FLAGS)


# ---------------------------------------------------------------- transcript formats

CLOCK = r"\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s?[AaPp][Mm])?"
NAME = r"[A-Z][A-Za-z0-9.'\-]*(?: (?:[A-Z0-9][A-Za-z0-9.'\-]*|de|da|van|von|la|del|der))*"
INLINE = re.compile(rf"^(?:[\[(]?({CLOCK})[\])]?\s*[|\-]?\s*)?({NAME})(?:\s*\(([^()]*)\))?"
                    rf"(?:\s*[\[(]({CLOCK})[\])])?\s*:\s+(\S.*)$", re.ASCII)
TIME_NAME = re.compile(rf"^[\[(]?({CLOCK})[\])]?\s*[|\-]?\s*({NAME})(?:\s*\(([^()]*)\))?$", re.ASCII)
NAME_TIME = re.compile(rf"^({NAME})(?:\s*\(([^()]*)\))?\s*[|\-]?\s*[\[(]?({CLOCK})[\])]?$", re.ASCII)
VOICE = re.compile(r"<v(?:\.[^ >]*)? ([^>]+)>")


def tidy(text):
    """Straighten quotes and spaces. Nothing else about the call changes."""
    for a, b in (("\ufeff", ""), ("\r\n", "\n"), ("\r", "\n"), ("\u200b", ""),
                 ("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\t", " ")):
        text = text.replace(a, b)
    return re.sub("[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\x0b\x0c\x1c-\x1f\x85]", " ", text)


def turn(speaker, note, time, text):
    return {"speaker": speaker, "note": note or "", "time": time or "", "text": text}


def captions(lines):
    """WebVTT and SRT from Zoom, Teams and Meet. One speaker's captions are joined back together."""
    turns, time = [], ""
    for i, line in enumerate(lines):
        if "-->" in line:
            time = line.split("-->")[0].strip().split(".")[0].split(",")[0]
            continue
        if not line or line.startswith(("WEBVTT", "NOTE", "Kind:", "Language:")):
            continue
        if re.fullmatch(r"\d+", line, re.ASCII) and i + 1 < len(lines) and "-->" in lines[i + 1]:
            continue
        voice = VOICE.search(line)
        inline = INLINE.match(line)
        if voice:
            speaker, note, words = voice[1].strip(), "", re.sub(r"<[^>]*>", "", line).strip()
        elif inline:
            speaker, note, words = inline[2], inline[3], inline[5]
        else:
            speaker, note, words = (turns[-1]["speaker"] if turns else "Speaker"), "", line
        if turns and turns[-1]["speaker"] == speaker:
            turns[-1]["text"] += " " + words
        else:
            turns.append(turn(speaker, note, time, words))
    return turns


ROLE_WORD = re.compile(r"^(?:prospect|customer|buyer|client|lead|rep|seller|vendor|ae|csm|coordinator|manager|"
                       r"director|owner)$", re.I)


def real_names(turns):
    """'Prospect (Ravi, Ops Lead)' is Ravi. The role moves into the note."""
    for t in turns:
        first, _, rest = t["note"].partition(",")
        if ROLE_WORD.match(t["speaker"]) and re.fullmatch(NAME, first.strip(), re.ASCII):
            t["note"] = t["speaker"] + (", " + rest.strip() if rest.strip() else "")
            t["speaker"] = first.strip()
    return turns


def parse(text):
    """Turn any common transcript layout into turns, and keep the header for its clues."""
    lines = [line.strip() for line in tidy(text).split("\n")]
    lines = [line for line in lines if not re.fullmatch(CLOCK, line, re.ASCII)]  # Google Meet puts times alone.
    if any("-->" in line for line in lines):
        return {"format": "captions", "header": "", "turns": captions(lines), "labelled": True}
    filled = [line for line in lines if line]
    if sum(bool(TIME_NAME.match(x) or NAME_TIME.match(x)) for x in filled) >= 2:
        turns, header = [], []
        for line in filled:
            a, b = TIME_NAME.match(line), NAME_TIME.match(line)
            if a:
                turns.append(turn(a[2], a[3], a[1], ""))
            elif b:
                turns.append(turn(b[1], b[2], b[3], ""))
            elif turns:
                turns[-1]["text"] = (turns[-1]["text"] + " " + line).strip()
            else:
                header.append(line)
        return {"format": "name above", "header": " ".join(header),
                "turns": [t for t in turns if t["text"]], "labelled": True}
    return by_label(lines, filled)


def by_label(lines, filled):
    """`Name: words`, with or without times, on one line or wrapped over several."""
    seen, labelled = {}, 0
    for line in filled:
        m = INLINE.match(line)
        if m and m[2].lower() not in NOT_NAMES:
            seen[m[2]] = seen.get(m[2], 0) + 1
            labelled += 1
    one_per_line = labelled >= 0.85 * len(filled)
    turns, header, after_blank = [], [], True
    for line in lines:
        if not line:
            after_blank = True
            continue
        m = INLINE.match(line)
        name = m[2] if m else None
        if name and name.lower() not in NOT_NAMES and (seen[name] > 1 or after_blank or one_per_line):
            turns.append(turn(name, m[3], m[1] or m[4], m[5]))
        elif turns:
            turns[-1]["text"] += " " + line
        else:
            header.append(line)
        after_blank = False
    if len(turns) >= 2:
        return {"format": "name first", "header": " ".join(header), "turns": real_names(turns), "labelled": True}
    bullets = [line for line in filled if re.match(r"^[-*\u2022]\s+", line)]
    rows = [re.sub(r"^[-*\u2022]\s+", "", line) for line in (bullets or filled)]
    header = [line for line in filled if line not in bullets] if bullets else []
    return {"format": "notes", "header": " ".join(header),
            "turns": [turn("Notes", "", "", r) for r in rows], "labelled": False}


# ---------------------------------------------------------------- who is on our side

OWN_ROLE, THEIR_ROLE = rx(RULES["own_role"]), rx(RULES["their_role"])
OWN_TALK = [(rx(p), w) for p, w in RULES["own_talk"]]
THEIR_TALK = [(rx(p), w) for p, w in RULES["their_talk"]]
COLLEAGUE = rx(r"\b(?:our|my) (?:solutions?|sales|technical|implementation|product|account|colleague|teammate|manager|se|"
               r"engineer)\b")


def same_person(a, b):
    a, b = a.lower().split(), b.lower().split()
    return a == b or (len(a) == 1 and a[0] in b) or (len(b) == 1 and b[0] in a)


def guess_ours(parsed):
    """Best guess at the selling side. The header and labels decide; talk habits only break ties."""
    names = list(dict.fromkeys(t["speaker"] for t in parsed["turns"]))
    if not parsed["labelled"] or len(names) < 2:
        return []
    header, sure = parsed["header"], {}
    for m in re.finditer(rf"({NAME}) \(([^()]*)\)", header, re.ASCII):
        for n in names:
            if same_person(n, m[1]):
                sure[n] = bool(OWN_ROLE.search(m[2]))
    m = re.search(rf"\b(?:[Rr]ep|AE|CSM|SE|[Ss]eller): ({NAME})", header, re.ASCII)
    for n in names:
        if m and same_person(n, m[1]):
            sure[n] = True
    for t in parsed["turns"]:
        for label in (t["speaker"], t["note"]):
            if OWN_ROLE.search(label):
                sure[t["speaker"]] = True
            elif THEIR_ROLE.search(label):
                sure[t["speaker"]] = False
    if any(sure.values()):
        ours = [n for n in names if sure.get(n)]
        return ours if len(ours) < len(names) else ours[:1]
    score = {}
    for n in names:
        said = [t["text"] for t in parsed["turns"] if t["speaker"] == n]
        points = sum(w for s in said for p, w in OWN_TALK if p.search(s))
        points -= sum(w for s in said for p, w in THEIR_TALK if p.search(s))
        points += 3 * sum(s.count("?") for s in said) / len(said)
        score[n] = points / math.sqrt(len(said)) + (0.5 if n == names[0] else 0) - (9 if sure.get(n) is False else 0)
    best = max(names, key=lambda n: (score[n], -names.index(n)))
    notes = {t["speaker"]: t["note"] for t in parsed["turns"] if t["note"]}
    ours = [n for n in names if n == best or (notes.get(n) and notes.get(n) == notes.get(best))]
    for t in parsed["turns"]:  # "I've got Dana on, she's our solutions engineer."
        for a, b in sentences(t["text"]) if t["speaker"] == best else []:
            if COLLEAGUE.search(t["text"][a:b]):
                ours += [n for n in names if n not in ours and re.search(rf"\b{re.escape(n.split()[0])}\b", t["text"][a:b])]
    return ours if len(ours) < len(names) else [best]


# ---------------------------------------------------------------- sentences and questions

ABBREV = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|St|Inc|Co|vs|No|Jr|Sr|e\.g|i\.e)\.$", re.ASCII)


def sentences(text):
    """Split a turn into (start, end) ranges."""
    out, start = [], 0
    for m in re.finditer(r"[.!?][\"')]*\s+(?=[A-Z0-9\"'$(])", text, re.ASCII):
        if ABBREV.search(text[start:m.start() + 1]):
            continue
        end = m.start() + len(m[0].rstrip())
        out.append((start, end))
        start = m.end()
    if start < len(text):
        out.append((start, len(text)))
    return out


def clauses(text, start, end):
    """Split one sentence at commas, semicolons and joining words."""
    out, at = [], start
    for m in re.finditer(r"[,;] |\s(?=(?:and|but|then|as long as|so) )", text[start:end], re.ASCII):
        out.append((at, start + m.start()))
        at = start + m.end()
    out.append((at, end))
    return [(a, b) for a, b in out if b > a]


# ---------------------------------------------------------------- money

UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SCALES = {"hundred": 100, "thousand": 1000, "grand": 1000, "million": 1000000}
WORD = "|".join([*UNITS, *TENS, *SCALES])
SPELLED = rx(rf"\b(?:a )?(?:{WORD})(?:[ -](?:and )?(?:{WORD}))+\b")
DOLLARS = rx(r"[$\u00a3\u20ac]\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!,?\d)(?:\s?(k|thousand|grand|million|m)\b)?")
SCALED = rx(r"(?<![\d$,.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s?(k|thousand|grand|million)\b")
GROUPED = rx(r"(?<![\d$,.])(\d{1,3}(?:,\d{3})+)(?![\d,]*\d)")
SHORT = rx(r"(?<![\d$,.:/])(\d{2,3})(?:\.(5)| and a (half))?(?= (?:for year one|a year|per year|annually))")
YEARLY = rx(r"\b(?:a year|per year|annual(?:ly)?|yearly|for the year|(?:for )?year one|first year|each year)\b|/\s?(?:yr|year)\b")
MONTHLY = rx(r"\b(?:a month|per month|monthly|each month)\b|/\s?mo(?:nth)?\b")
PER_HEAD = rx(r"\bper (?:employee|user|seat|head|person)\b|\bpepm\b")
PRICE_WORD = rx(r"\b(?:price|quote|proposal|number|figure|total|deal|contract|agreed|approved)\b")
AGREE, AGREE_OPEN, ACCEPT = rx(RULES["agree"]), rx(RULES["agree_open"]), rx(RULES["accept"])
PRICE_NO, HEDGE = rx(RULES["price_no"]), rx(RULES["hedge_before"])
WHY_NOT = [(rx(p), why) for p, why in RULES["price_not_reason"]]
CORRECTION, AFFIRM = rx(RULES["correction"]), rx(RULES["affirm"])
MULTI_YEAR = rx(RULES["multi_year"])


def spelled(words):
    """'sixty-one thousand two hundred' -> 61200. Returns 0 when it is not a plain number."""
    total = part = 0
    for w in re.findall(r"[a-z]+", words.lower()):
        if w in UNITS:
            part += UNITS[w]
        elif w in TENS:
            part += TENS[w]
        elif w == "hundred":
            part = max(part, 1) * 100
        elif w in SCALES:
            total += max(part, 1) * SCALES[w]
            part = 0
        elif w not in ("and", "a"):
            return 0
    return total + part


def number(whole, decimals, scale):
    size = {"k": 1000, "m": 1000000, **SCALES}.get((scale or "").lower(), 1)
    digits = whole.replace(",", "")
    cents = (decimals or "")[:3]
    return (int(digits) * 1000 + int((cents + "000")[:3])) * size // 1000


def nearest(pattern, text, start, end):
    """Distance from a range to the closest match, preferring one that follows it."""
    best = None
    for m in pattern.finditer(text):
        if m.start() < end and m.end() > start:  # "end of next month" is not a mention of something ending.
            continue
        gap = m.start() - end if m.start() >= end else start - m.end() + 6
        if best is None or gap < best:
            best = gap
    return best


def money(text, start, end):
    """Every price-like number in one sentence, with its period."""
    s, found = text[start:end], []
    for m in DOLLARS.finditer(s):
        found.append((m.start(), m.end(), number(m[1], m[2], m[3]), False))
    for m in SCALED.finditer(s):
        found.append((m.start(), m.end(), number(m[1], m[2], m[3]), False))
    for m in GROUPED.finditer(s):
        if YEARLY.search(s) or MONTHLY.search(s) or PRICE_WORD.search(s):
            found.append((m.start(), m.end(), number(m[1], None, None), False))
    for m in SPELLED.finditer(s):
        if spelled(m[0]) >= 1000 and (YEARLY.search(s) or MONTHLY.search(s) or PRICE_WORD.search(s)):
            found.append((m.start(), m.end(), spelled(m[0]), False))
    for m in SHORT.finditer(s):
        found.append((m.start(), m.end(), int(m[1]) * 1000 + (500 if m[2] or m[3] else 0), True))
    out = []
    for a, b, value, short in sorted(found):
        if value <= 0 or (out and a < out[-1]["end"] - start):
            continue
        year, month = nearest(YEARLY, s, a, b), nearest(MONTHLY, s, a, b)
        head = PER_HEAD.search(s[b:b + 40])
        period = None
        if year is not None and (month is None or year < month):
            period = "year"
        elif month is not None:
            period = "month"
        if head:
            period = "head"
        out.append({"start": start + a, "end": start + b, "value": value, "short": short, "period": period,
                    "hedged": bool(HEDGE.search(s[:a]))})
    return out


def find_amount(turns):
    """The annual price a buyer agreed to, plus every number that did not qualify and why."""
    agreed, heard, said = [], [], {}
    for i, t in enumerate(turns):
        opener = bool(AGREE_OPEN.search(t["text"]))
        for n, (a, b) in enumerate(sentences(t["text"])):
            s = t["text"][a:b]
            for m in money(t["text"], a, b):
                item = {**m, "turn": i + 1, "quote": s, "s": a, "e": b}
                if t["ours"]:
                    said[m["value"]] = i
                    after = turns[i + 1] if i + 1 < len(turns) else None
                    if m["period"] != "head" and m["value"] >= 1000 and not m["short"]:
                        nod = after and not after["ours"] and AFFIRM.search(after["text"])
                        heard.append({**item, "why": "You said it and they said yes. Get it in writing." if nod
                                      else "You said it. They never confirmed it."})
                    continue
                if m["period"] is None:
                    near = [x["text"] for x in turns[i + 1:i + 3]]
                    if any(YEARLY.search(x) for x in near) and not any(MONTHLY.search(x) for x in near):
                        item["period"] = "year"
                if m["short"]:
                    known = m["value"] in said
                    terms = [x for x in money(t["text"], 0, len(t["text"])) if not x["short"]]
                    if not known and not any(x["value"] in (2 * m["value"], 3 * m["value"]) for x in terms):
                        heard.append({**item, "why": "Shorthand. Confirm the full number."})
                        continue
                why = next((w for p, w in WHY_NOT if p.search(s)), None)
                yes = AGREE.search(s) or (opener and n > 0) or (opener and AGREE.search(t["text"][:b]))
                if item["period"] in ("month", "head"):
                    heard.append({**item, "why": "A monthly price, not an annual one." if item["period"] == "month"
                                  else "A price per person, not the total."})
                elif item["period"] is None and (MULTI_YEAR.search(s) or m["value"] in (
                        [2 * x["value"] for x in agreed] + [3 * x["value"] for x in agreed])):
                    heard.append({**item, "why": "The total over the full term, not one year."})
                elif m["hedged"]:
                    heard.append({**item, "why": why or "A rough figure, not a commitment."})
                elif yes and not (why or PRICE_NO.search(s)):
                    agreed.append(item)
                else:
                    heard.append({**item, "why": why or "Mentioned, but nobody agreed to it.",
                                  "open": item["period"] == "year" and not why})
    if not agreed:
        agreed = later_yes(turns, heard)
    if not agreed:
        return None, heard
    values = list(dict.fromkeys(x["value"] for x in agreed))
    last = agreed[-1]
    if len(values) > 1:
        fixed = CORRECTION.search(turns[last["turn"] - 1]["text"])
        if not fixed or last["turn"] == agreed[0]["turn"]:
            first = agreed[0]
            if last["turn"] != first["turn"] or not YEARLY.search(first["quote"]):
                heard += [{**x, "why": "Two different prices were agreed. Ask which one stands."} for x in agreed]
                return None, heard
            last = first
        else:
            heard += [{**x, "why": "Replaced later in the call."} for x in agreed if x["value"] != last["value"]]
    note = ("" if last["period"] == "year" else "No period given. Check that it is per year.")
    if last["short"]:
        note = "They used shorthand. Check the full number."
    return {"value": str(last["value"]), "turn": last["turn"], "start": last["start"], "end": last["end"],
            "quote": last["quote"], "note": note}, [h for h in heard if h["value"] != last["value"]]


def later_yes(turns, heard):
    """'So that's $66,000 a year' ... 'Then we have a deal.' The buyer named the number, then took it."""
    named = [h for h in heard if h.get("open")]
    if not named:
        return []
    for i, t in enumerate(turns):
        if t["ours"] or not ACCEPT.search(t["text"]) or re.search(r"\bnot\b|n't", t["text"], FLAGS):
            continue
        before = [h for h in named if h["turn"] <= i + 1]
        if before:
            return [before[-1]]
    return []


# ---------------------------------------------------------------- dates

MONTH = "|".join(MONTHS) + "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
DAY = "|".join(DAYS)
WHEN = rx(
    rf"\b(\d{{4}})-(\d{{2}})-(\d{{2}})\b"
    rf"|\b({MONTH})\.? (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}})\b)?"
    rf"|\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({MONTH})\b(?:,? (\d{{4}})\b)?"
    rf"|(?<![\d$/])(\d{{1,2}})/(\d{{1,2}})(?:/(\d{{4}}|\d{{2}}))?(?![\d/])"
    rf"|\bthe (\d{{1,2}})(?:st|nd|rd|th)\b(?! (?:quarter|half|one|time|floor|call|meeting|phase|year))"
    rf"|\bend of (the |this |next )?(month|quarter|year|week)\b|\b(month|year)[- ]end\b"
    rf"|\bend of ({MONTH}|q[1-4])\b"
    rf"|\b(next |this |on |by )?({DAY})\b"
    rf"|\b(today|tonight|this afternoon|tomorrow)\b")
SIGN, SIGN_NO, SIGN_IF = rx(RULES["sign"]), rx(RULES["sign_no"]), rx(RULES["sign_if_cheaper"])
OTHER = rx(RULES["date_other"])


def month_number(word):
    return [m[:3] for m in MONTHS].index(word.lower()[:3]) + 1


def real(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def month_end(y, m):
    return (date(y + m // 12, m % 12 + 1, 1)) - timedelta(days=1)


def upcoming(call, m, d):
    """The next time this month and day come around, allowing a week of slack for late notes."""
    for y in (call.year, call.year + 1):
        day = real(y, m, d)
        if day and day >= call - timedelta(days=7):
            return day
    return None


def resolve(m, call, context):
    """One WHEN match -> (date or None, worked_out). worked_out marks dates that lean on the call date."""
    g = m.groups()
    if g[0]:
        return real(int(g[0]), int(g[1]), int(g[2])), False
    if g[3] or g[7]:
        mon, day, year = (g[3], g[4], g[5]) if g[3] else (g[7], g[6], g[8])
        if year:
            return real(int(year), month_number(mon), int(day)), False
        return (upcoming(call, month_number(mon), int(day)) if call else None), True
    if g[9]:
        if g[11]:
            return real(int(g[11]) + (2000 if len(g[11]) == 2 else 0), int(g[9]), int(g[10])), False
        ok = call and 1 <= int(g[9]) <= 12
        return (upcoming(call, int(g[9]), int(g[10])) if ok else None), True
    if not call:
        return None, True
    if g[12]:
        day = int(g[12])
        if context and real(context.year, context.month, day) and real(context.year, context.month, day) >= call:
            return real(context.year, context.month, day), True
        if day >= call.day:
            return real(call.year, call.month, day), True
        return real(call.year + call.month // 12, call.month % 12 + 1, day), True
    if g[14] or g[15]:
        unit = (g[14] or g[15]).lower()
        ahead = int((g[13] or "").strip().lower() == "next")
        if unit == "month":
            return month_end(call.year + (call.month - 1 + ahead) // 12, (call.month - 1 + ahead) % 12 + 1), True
        if unit == "quarter":
            last = (call.month - 1) // 3 * 3 + 2 + 3 * ahead
            return month_end(call.year + last // 12, last % 12 + 1), True
        if unit == "week":
            return call + timedelta(days=(4 - call.weekday()) % 7 + 7 * ahead), True
        return date(call.year + ahead, 12, 31), True
    if g[16]:
        word = g[16].lower()
        mon = int(word[1]) * 3 if word[0] == "q" else month_number(word)
        year = call.year + (1 if mon < call.month else 0)
        return month_end(year, mon), True
    if g[18]:
        gap = DAYS.index(g[18].lower()) - call.weekday()
        if (g[17] or "").strip().lower() == "next":
            return call + timedelta(days=gap + 7), True
        return call + timedelta(days=gap if gap > 0 else gap + 7), True
    return call + timedelta(days=1 if g[19].lower() == "tomorrow" else 0), True


def find_close(turns, call):
    """The day a buyer says they will sign. Go-live dates, meetings and NDAs do not count."""
    firm, soft, heard, context = [], [], [], None
    for i, t in enumerate(turns):
        text, before = t["text"], turns[i - 1] if i else None
        asked = bool(before and before["ours"] and not t["ours"] and SIGN.search(before["text"])
                     and (WHEN.search(before["text"]) or "?" in before["text"]))
        for a, b in sentences(text):
            s = text[a:b]
            parts = clauses(text, a, b)
            for m in WHEN.finditer(s):
                day, worked = resolve(m, call, context)
                if day and (m[4] or m[7] or m[1] or m[10]):
                    context = day
                p0, p1 = a + m.start(), a + m.end()
                ca, cb = next(((x, y) for x, y in parts if x <= p0 < y), (a, b))
                clause = text[ca:cb]
                sign = nearest(SIGN, clause, p0 - ca, p1 - ca)
                other = nearest(OTHER, clause, p0 - ca, p1 - ca)
                item = {"turn": i + 1, "start": p0, "end": p1, "quote": s, "text": m[0], "s": a, "e": b,
                        "value": day.isoformat() if day else None, "worked": worked}
                direct = sign is not None and (other is None or sign <= other)
                implied = sign is None and other is None and asked
                if t["ours"]:
                    if direct and day:
                        after = turns[i + 1] if i + 1 < len(turns) else None
                        nod = after and not after["ours"] and AFFIRM.search(after["text"])
                        heard.append({**item, "why": "You said it and they said yes. Get it in writing." if nod
                                      else "You said it. They never confirmed it."})
                    continue
                if not (direct or implied):
                    continue
                if SIGN_NO.search(s):
                    heard.append({**item, "why": "They said they won't sign then, or it's an NDA."})
                elif SIGN_IF.search(s):
                    heard.append({**item, "why": "Only if the price drops."})
                elif not day:
                    heard.append({**item, "why": "Needs the call date to work out the day." if worked
                                  else "That day doesn't exist."})
                else:
                    (firm if direct else soft).append(item)
    firm_turns = {x["turn"] for x in firm}
    picks = sorted(firm + [x for x in soft if x["turn"] not in firm_turns], key=lambda x: (x["turn"], x["start"]))
    if not picks:
        return None, heard
    last = picks[-1]
    heard = [h for h in heard if h["value"] != last["value"]]
    heard += [{**x, "why": "Replaced later in the call."} for x in picks if x["value"] != last["value"]]
    note = f"Worked out from \u201c{last['text']}\u201d and the call date." if last["worked"] else ""
    if call and last["value"] < call.isoformat():
        note = "This day is before the call."
    return {"value": last["value"], "turn": last["turn"], "start": last["start"], "end": last["end"],
            "quote": last["quote"], "note": note}, heard


# ---------------------------------------------------------------- next steps

LABEL, COMMIT, REQUEST = rx(RULES["next_label"]), rx(RULES["commit"]), rx(RULES["request"])
MEET, DO, NOT_STEP = rx(RULES["meet"]), rx(RULES["do_verb"]), rx(RULES["not_a_step"])
SOON = rx(r"\b(?:today|tonight|tomorrow|this (?:week|afternoon|morning)|next week|end of day|in the next hour|before five|"
          rf"{DAY}|week of)\b")
OPENING = rx(r"^(?:(?:and|so|also|ok(?:ay)?|great|perfect|alright|sure|yes|yeah|yep|fine|fair|cool|sounds good|got it|totally fair|"
             r"works for me|good(?: to \w+)?|understood|then|separately|honestly|actually|noted)[,.]?\s+(?:[\u2014\u2013-]\s+)?)+")
SEGMENT = rx(r", (?:so |and |but )?| [\u2014\u2013-] |; ")
STARTS = rx(r"^(?:i'll|i will|we'll|we will|i'm going to|let me|let's|can you|could you|please|send|give|get|email|call|share)\b")
VAGUE = rx(r"^\w+ (?:it|that|this|them|out)\b(?! (?:to|with|over|by|on|in|up)\b)")
PROMISE = rx(r"^(?:i'll|i will|we'll|we will|i can|i'm going to|we're going to|let me|you'll have)\s+")


def step_text(s, kind):
    """Trim the small talk so the step reads like a CRM entry. The words stay theirs."""
    s = OPENING.sub("", s).strip()
    if kind == "label":
        s = LABEL.sub("", s, count=1).strip()
    elif not STARTS.search(s):  # "That's fair, I'll send it Friday" starts at the promise.
        for m in SEGMENT.finditer(s):
            if STARTS.search(s[m.end():]):
                s = s[m.end():]
                break
    if s.lower().startswith("let's get this moving") and STARTS.search(s.partition(" \u2014 ")[2]):
        s = s.partition(" \u2014 ")[2]
    if s.lower().startswith("you'll have "):
        s = "Send " + s[12:]
    else:
        s = PROMISE.sub("", s)
    return s[:1].upper() + s[1:255]


def find_steps(turns, call):
    """Everything someone promised or asked for, best candidate first."""
    out = []
    for i, t in enumerate(turns):
        for a, b in sentences(t["text"]):
            s = t["text"][a:b]
            bare = OPENING.sub("", s)
            label = LABEL.search(s)
            if label and s[label.end():].strip():
                kind, points = "label", 6 + (0.5 if not t["ours"] else 0)
            elif NOT_STEP.search(bare) or len(bare.split()) < 4:
                continue
            elif REQUEST.search(bare):
                kind, points = "request", 2.3
            elif COMMIT.search(s) and DO.search(s[COMMIT.search(s).end():]):
                kind, points = "commit", 2 + (0.3 if not t["ours"] else 0)
            elif MEET.search(s):
                kind, points = "meet", 1.4
            else:
                continue
            when = WHEN.search(s)
            due = resolve(when, call, None)[0] if when else None
            dated = bool(when or SOON.search(s))
            said = step_text(s, kind)
            points += (1 if dated else -0.4 if VAGUE.search(said) else 0) + (i + 1) / len(turns)
            ours = t["ours"] if kind in ("commit", "meet") else not t["ours"]
            if kind == "label":
                ours = t["ours"] if COMMIT.search(s) else not t["ours"]
            who = "You" if ours else t["speaker"] if not t["ours"] else next(
                (x["speaker"] for x in reversed(turns[:i]) if not x["ours"]), "Them")
            out.append({"turn": i + 1, "start": a, "end": b, "quote": s, "text": said,
                        "kind": kind, "ours": ours, "who": who, "due": due.isoformat() if due else None,
                        "points": int(points * 1000 + 0.5)})
    return sorted(out, key=lambda x: (-x["points"], x["turn"], x["start"]))


# ---------------------------------------------------------------- deal signals

NUMBER = rx(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|"
            r"sixty|seventy|eighty|ninety|hundred|thousand|dozen|half|couple|third|an? (?:hour|day|week))\b")
SIGNALS = [{**s, "asked": rx(s["asked"]), "block": rx(s["block"]), "patterns": [(rx(p), w) for p, w in s["patterns"]]}
           for s in RULES["signals"]]
VENDORS = re.compile(r"\b(?:" + "|".join(RULES["vendors"]) + r")\b", re.ASCII)
INTEGRATION = rx(RULES["integration"])
WATCH = [(rx(p), w) for p, w in RULES["watch"]]
THEIR_COST = rx(r"\b(?:cost(?:s|ing)? (?:us|me)|los(?:e|es|t|ing)|wast\w+|spend(?:s|ing)?|spent)\b")
BRUSH_OFF = rx(r"^(?:no|nope|none|nothing|not (?:yet|really|sure|that)|i don't know|i do not know|hard to say|okay)\b")
PROPER = re.compile(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]{2,}", re.ASCII)


def score_sentence(rule, s, first, question):
    if rule["block"].search(s) or (rule.get("need_number") and not NUMBER.search(s)):
        return 0
    points = sum(w for p, w in rule["patterns"] if p.search(s))
    if rule.get("vendors") and VENDORS.search(s) and not INTEGRATION.search(s):
        points += 2
    if question and first and len(s.split()) >= 2 and rule["asked"].search(question) and not BRUSH_OFF.search(s):
        points += 1.2
        if rule.get("vendors") and PROPER.search(s):
            points += 1
    return points


# A small classifier (tools/train_signals.py) weighs these features. Weights are whole numbers, so
# Python and JavaScript add up to exactly the same score.
MODEL_FILE = DATA / "signal_model.json"
MODEL = json.loads(MODEL_FILE.read_text(encoding="utf8")) if MODEL_FILE.exists() else None
COLUMN = {name: i for i, name in enumerate(MODEL["features"])} if MODEL else {}
SWAPS = [(rx(r"\$\s?\d[\d,.]*(?:\s?(?:k|m|million|thousand)\b)?"), " money "), (rx(r"\d[\d,.]*\s?(?:%|percent\b)"), " pct "),
         (rx(r"\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|"
             r"seventy|eighty|ninety|hundred|thousand)\b|\d[\d,.:]*"), " num "),
         (rx(rf"\b(?:{'|'.join(MONTHS)})\b"), " month "), (rx(rf"\b(?:{DAY})s?\b"), " weekday ")]


FILLER = set("the of to and in is it that we you for on our be was were at as with this have has had but so they he she "
             "his her their them its are do did not an".split())
TABLE_FILE = DATA / "word_vectors.json"


def load_table():
    """A small table of word meanings: 24 whole numbers per word."""
    raw = json.loads(TABLE_FILE.read_text(encoding="utf8"))
    return {"dims": raw["dims"], "row": {w: i for i, w in enumerate(raw["words"].split(" "))},
            "data": array("b", base64.b64decode(raw["data"]))}


TABLE = load_table() if TABLE_FILE.exists() else {"dims": 24, "row": {}, "data": array("b")}


def meaning(s):
    """Add up the meanings of a sentence's words. Returns the total and its length."""
    dims, row, data = TABLE["dims"], TABLE["row"], TABLE["data"]
    total = [0] * dims
    for w in re.findall(r"[a-z]{2,}", PROPER.sub(" ", s).lower().replace("'s", "")):
        at = row.get(w)
        if at is not None:
            for d in range(dims):
                total[d] += data[at * dims + d]
    return total, math.sqrt(sum(v * v for v in total))


def tokens(s):
    """Words, stemmed, with names, numbers and dates replaced by what kind of thing they are."""
    s = PROPER.sub(" name ", VENDORS.sub(" vendor ", s))
    for pattern, swap in SWAPS:
        s = pattern.sub(swap, s)
    out = []
    for w in re.findall(r"[a-z]+", s.lower().replace("'", "")):
        if not (out and out[-1] == w and w in ("num", "name")):
            out.append(stem(w))
    return out


def last_question(text):
    asked = [text[a:b] for a, b in sentences(text) if "?" in text[a:b]]
    return asked[-1] if asked else ""


def features(s, first, question):
    """The words, the pairs of words, the question it answers, and what the hand-written rules saw."""
    words = tokens(s)
    out = {f"w {w}" for w in words} | {f"p {a} {b}" for a, b in zip(["^", *words], words)}
    if question and first:
        out |= {f"q {w}" for w in tokens(last_question(question))}
    for rule in SIGNALS:
        points = score_sentence(rule, s, first, question)
        for level in (0.6, 1.2, 2, 3):
            if points >= level - 1e-9:
                out.add(f"r {rule['key']} {level}")
    return out


def model_scores(s, first, question):
    found = [COLUMN[f] for f in features(s, first, question) if f in COLUMN]
    total, norm = meaning(s)
    out = {}
    for key, m in MODEL["signals"].items():
        out[key] = m["bias"] + sum(m["weights"][i] for i in found)
        if norm:
            out[key] += math.floor(sum(a * b for a, b in zip(m["meaning"], total)) / norm)
    return out


def is_price_talk(text, a, b):
    return any(m["period"] for m in money(text, a, b)) and not THEIR_COST.search(text[a:b])


def find_signals(turns):
    """Score every buyer sentence for each MEDDICC element and keep the best quotes."""
    hits = {rule["key"]: [] for rule in SIGNALS}
    for i, t in enumerate(turns):
        if t["ours"]:
            continue
        question = turns[i - 1]["text"] if i and turns[i - 1]["ours"] else ""
        for n, (a, b) in enumerate(sentences(t["text"])):
            s = t["text"][a:b]
            scores = model_scores(s, n == 0, question)
            for key, points in scores.items():
                if key == "metrics" and (not NUMBER.search(s) or is_price_talk(t["text"], a, b)):
                    continue
                if points >= MODEL["signals"][key]["threshold"]:
                    hits[key].append({"turn": i + 1, "start": a, "end": b, "quote": s, "points": points})
    out = {}
    for key, found in hits.items():
        found.sort(key=lambda h: (-h["points"], h["turn"], h["start"]))
        out[key] = {"heard": bool(found), "evidence": found[:3]}
    return out


def find_watch(turns):
    """Reasons this deal could slip, in the buyer's words."""
    hits = []
    for i, t in enumerate(turns):
        if t["ours"]:
            continue
        for a, b in sentences(t["text"]):
            points = sum(w for p, w in WATCH if p.search(t["text"][a:b]))
            if points >= RULES["watch_threshold"]:
                hits.append({"turn": i + 1, "start": a, "end": b, "quote": t["text"][a:b],
                             "points": int(points * 100 + 0.5)})
    return sorted(hits, key=lambda h: (-h["points"], h["turn"]))[:4]


# ---------------------------------------------------------------- the whole call

def talk(turns):
    words = {True: 0, False: 0}
    longest = 0
    for t in turns:
        n = len(t["text"].split())
        words[t["ours"]] += n
        if t["ours"]:
            longest = max(longest, n)
    total = words[True] + words[False]
    return {"our_words": words[True], "their_words": words[False],
            "our_share": (200 * words[True] + total) // (2 * total) if total else 0,
            "our_questions": sum(t["text"].count("?") for t in turns if t["ours"]), "longest": longest}


def review_call(text, call_date=None, ours=None):
    """Read one call. `ours` names the selling side; leave it out to use the best guess."""
    if not text or not text.strip() or len(text) > 400000:
        raise ValueError("Paste a call of 1 to 400,000 characters.")
    call = date.fromisoformat(call_date) if call_date else None
    parsed = parse(text)
    if not parsed["turns"]:
        raise ValueError("No words found in that call.")
    names = list(dict.fromkeys(t["speaker"] for t in parsed["turns"]))
    guessed = ours is None
    mine = guess_ours(parsed) if guessed else [n for n in names if any(same_person(n, o) for o in ours)]
    turns = [{"n": i + 1, "ours": t["speaker"] in mine, **t} for i, t in enumerate(parsed["turns"])]
    amount, heard_amounts = find_amount(turns)
    close, heard_dates = find_close(turns, call)
    steps = find_steps(turns, call)
    top = steps[0] if steps else None
    keep = ("turn", "start", "end", "quote", "value", "why")
    heard = [{"field": "Amount", **{k: h[k] for k in keep}} for h in heard_amounts]
    heard += [{"field": "CloseDate", **{k: h[k] for k in keep}} for h in heard_dates]
    signals = find_signals(turns)
    return {
        "format": parsed["format"], "labelled": parsed["labelled"], "call_date": call_date, "guessed": guessed,
        "speakers": [{"name": n, "note": next((t["note"] for t in turns if t["speaker"] == n and t["note"]), ""),
                      "ours": n in mine, "turns": sum(t["speaker"] == n for t in turns)} for n in names],
        "turns": turns,
        "fields": {"Amount": amount, "CloseDate": close,
                   "NextStep": top and {"value": top["text"], "turn": top["turn"], "start": top["start"],
                                        "end": top["end"], "quote": top["quote"], "note": ""}},
        "heard": sorted(heard, key=lambda h: (h["turn"], h["start"], h["field"])),
        "steps": steps, "signals": signals,
        "missing": [r["key"] for r in SIGNALS if not signals[r["key"]]["heard"]],
        "watch": find_watch(turns), "talk": talk(turns),
    }
