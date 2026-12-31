"""The call engine: formats, prices, dates, quotes, and proof that the blind results still hold."""
import hashlib
import json
import re
import unittest

from desk import DATA, ROOT
from desk.brief import as_text, brief
from desk.calls import SIGNALS, parse, review_call
from desk.calls_eval import SETS, evaluate, fingerprint

DAY = "2026-12-18"  # A Friday.


def every_call():
    for name in SETS.values():
        for path, label in json.loads((DATA / name).read_text(encoding="utf8"))["calls"].items():
            yield path, (DATA / path).read_text(encoding="utf8"), label["call_date"]


def buyer(line, rep="When can we get this done?"):
    return review_call(f"Dar (Rep): {rep}\nElena (Buyer): {line}", DAY)["fields"]


class Formats(unittest.TestCase):
    def test_common_transcript_layouts(self):
        layouts = {
            "name and colon": "Dar: How is payroll?\nElena: It takes two days.",
            "bracketed time": "[00:00:04] Dar: How is payroll?\n[00:00:09] Elena: It takes two days.",
            "time then name": "0:04 Dar\nHow is payroll?\n\n0:09 Elena\nIt takes two days.",
            "name then time": "Dar  0:04\nHow is payroll?\n\nElena  0:09\nIt takes two days.",
            "vtt captions": "WEBVTT\n\n1\n00:00:04.000 --> 00:00:06.000\nDar: How is payroll?\n\n2\n"
                            "00:00:09.000 --> 00:00:11.000\nElena: It takes two days.",
            "teams captions": "WEBVTT\n\n00:00:04.000 --> 00:00:06.000\n<v Dar>How is payroll?</v>\n\n"
                              "00:00:09.000 --> 00:00:11.000\n<v Elena>It takes two days.</v>",
            "srt captions": "1\n00:00:04,000 --> 00:00:06,000\nDar: How is payroll?\n\n2\n"
                            "00:00:09,000 --> 00:00:11,000\nElena: It takes two days.",
        }
        for name, text in layouts.items():
            with self.subTest(layout=name):
                turns = parse(text)["turns"]
                self.assertEqual([(t["speaker"], t["text"]) for t in turns],
                                 [("Dar", "How is payroll?"), ("Elena", "It takes two days.")])

    def test_plain_notes_still_work(self):
        got = review_call("Payroll takes two people most of a Friday. We agreed on $48,000 a year.", DAY)
        self.assertFalse(got["labelled"])
        self.assertEqual(got["fields"]["Amount"]["value"], "48000")

    def test_empty_and_huge_calls_are_refused(self):
        for text in ("", "   \n", "x" * 400001):
            with self.assertRaises(ValueError):
                review_call(text)


class Prices(unittest.TestCase):
    def test_a_buyer_has_to_agree(self):
        cases = {
            "We agreed on $48,000 a year.": "48000",
            "Finance approved 57.5k annually.": "57500",
            "The budget is about $60,000 a year.": None,
            "Your competitor quoted us $30,000 a year.": None,
            "We agreed on $4,000 a month.": None,
            "We have not agreed on $48,000 a year.": None,
        }
        for line, want in cases.items():
            with self.subTest(line=line):
                got = buyer(line)["Amount"]
                self.assertEqual(got and got["value"], want)

    def test_a_reps_number_is_never_proposed(self):
        got = review_call("Dar (Rep): We agreed on $52,000 a year, right?\nElena (Buyer): I'd have to check.", DAY)
        self.assertIsNone(got["fields"]["Amount"])
        self.assertIn((52000, "You said it. They never confirmed it."), [(h["value"], h["why"]) for h in got["heard"]])

    def test_a_correction_wins(self):
        got = review_call("Dar (Rep): Where did we land?\nElena (Buyer): We agreed on $60,000 a year.\n"
                          "Dar (Rep): Great.\nElena (Buyer): Sorry, correction. We agreed on $57,000 a year.", DAY)
        self.assertEqual(got["fields"]["Amount"]["value"], "57000")


class Dates(unittest.TestCase):
    def test_signing_days_are_worked_out_from_the_call(self):
        cases = {
            "We can sign by January 15th.": "2027-01-15",
            "We'll sign next Friday.": "2026-12-25",
            "We'll have it signed by the end of the month.": "2026-12-31",
            "We will sign on 2027-02-12.": "2027-02-12",
            "We want to go live on February 1st.": None,
        }
        for line, want in cases.items():
            with self.subTest(line=line):
                got = buyer(line)["CloseDate"]
                self.assertEqual(got and got["value"], want)

    @unittest.expectedFailure
    def test_known_mistake_earliest_day_read_as_the_day(self):
        """Found after the engine was frozen for the blind test, so it is listed in docs/evaluation.md instead of patched."""
        self.assertIsNone(buyer("We can't sign before March 1st.")["CloseDate"])

    def test_no_call_date_means_no_guess(self):
        got = review_call("Dar (Rep): When will you sign?\nElena (Buyer): We'll sign next Friday.")
        self.assertIsNone(got["fields"]["CloseDate"])


class Quotes(unittest.TestCase):
    def test_every_quote_is_copied_from_the_call(self):
        checked = 0
        for path, text, day in every_call():
            got = review_call(text, day)
            turns = got["turns"]
            spots = [e for s in got["signals"].values() for e in s["evidence"]] + got["watch"] + got["steps"]
            for e in spots:
                self.assertEqual(turns[e["turn"] - 1]["text"][e["start"]:e["end"]], e["quote"], path)
                checked += 1
            for f in filter(None, got["fields"].values()):
                self.assertIn(f["quote"], turns[f["turn"] - 1]["text"], path)
            for key, s in got["signals"].items():
                self.assertFalse(any(turns[e["turn"] - 1]["ours"] for e in s["evidence"]), f"{path} {key}")
        self.assertGreater(checked, 500)

    def test_short_version_names_who_said_it_and_what_to_ask(self):
        got = review_call((DATA / "samples/bayline.txt").read_text(encoding="utf8"), DAY)
        short = brief(got)
        self.assertEqual([(u["field"], u["value"], u["said_by"]) for u in short["updates"]],
                         [("Amount", "48000", "Frank Dufour"), ("CloseDate", "2027-01-15", "Frank Dufour"),
                          ("NextStep", "Set up fifteen minutes with Denise on Tuesday.", "Elena Ruiz")])
        self.assertEqual([a["signal"] for a in short["ask_next"]], ["Competition"])
        self.assertIn("Annual amount     $48,000", as_text(got))

    def test_the_stalled_sample_proposes_no_price_and_no_date(self):
        got = review_call((DATA / "samples/arrowhead.txt").read_text(encoding="utf8"), DAY)["fields"]
        self.assertIsNone(got["Amount"])
        self.assertIsNone(got["CloseDate"])


class Blind(unittest.TestCase):
    """The published numbers only count if the engine and the calls are the ones that were locked."""

    def test_engine_is_the_one_that_was_frozen(self):
        frozen = json.loads((ROOT / "reports/calls-frozen.json").read_text(encoding="utf8"))
        self.assertEqual(fingerprint(), frozen["second_blind_run"],
                         "The call engine changed. Its blind results no longer apply: lock new calls and run again.")

    def test_outside_calls_are_unchanged(self):
        calls = json.loads((DATA / "external/manifest.json").read_text(encoding="utf8"))["calls"]
        self.assertEqual(len(calls), 75)
        for name, row in calls.items():
            raw = (DATA / "external" / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), row["sha256"], name)

    def test_second_blind_run_replays(self):
        saved = json.loads((ROOT / "reports/calls-blind-second-run.json").read_text(encoding="utf8"))
        self.assertEqual(saved.pop("engine_sha256"), fingerprint())
        self.assertEqual(json.loads(json.dumps(evaluate("blind2"))), saved)

    def test_first_blind_run_is_kept_as_it_was(self):
        first = json.loads((ROOT / "reports/calls-blind-first-run.json").read_text(encoding="utf8"))
        frozen = json.loads((ROOT / "reports/calls-frozen.json").read_text(encoding="utf8"))
        self.assertEqual(first["engine_sha256"], frozen["first_blind_run"])
        self.assertEqual((first["all_signals"]["tp"], first["all_signals"]["fp"], first["all_signals"]["fn"]), (42, 19, 23))

    def test_training_sentences_do_not_copy_blind_calls(self):
        def plain(s):
            return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
        said = set()
        for name in ("calls_blind.json", "calls_blind2.json"):
            for path in json.loads((DATA / name).read_text(encoding="utf8"))["calls"]:
                said |= {plain(t["text"]) for t in review_call((DATA / path).read_text(encoding="utf8"))["turns"]}
        lines = [plain(x.split("|")[-1]) for f in sorted((DATA / "training").glob("*.txt"))
                 for x in f.read_text(encoding="utf8").splitlines() if x.strip() and not x.startswith("#")]
        self.assertGreater(len(lines), 100)
        self.assertFalse({x for x in lines if len(x.split()) > 5} & said)

    def test_signals_are_the_eight_in_the_guide(self):
        guide = (ROOT / "docs/labelling-guide.md").read_text(encoding="utf8")
        self.assertEqual(len(SIGNALS), 8)
        self.assertTrue(all(f"`{s['key']}`" in guide for s in SIGNALS))
