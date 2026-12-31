"""The optional model reader. A stand-in plays the API here, so these tests prove the checks, not the model."""
import json
import os
import unittest
from unittest.mock import patch

from desk import DATA
from desk.calls_eval import evaluate
from desk.llm_reader import SCHEMA, read

CALL = (DATA / "samples/bayline.txt").read_text(encoding="utf8")
DAY = "2026-12-18"
PRICE = {"field": "Amount", "value": "48000", "turn": 8, "quote": "Without them we agreed on $48,000 a year."}
SIGN = {"field": "CloseDate", "value": "2027-01-15", "turn": 14, "quote": "we can sign by January 15th"}
STEP = {"field": "NextStep", "value": "Fifteen minutes with Denise on Tuesday", "turn": 12,
        "quote": "I'll set up fifteen minutes with Denise on Tuesday."}
BUYER = {"signal": "economic_buyer", "turn": 10, "quote": "Then it goes to Denise, our CFO, for final approval."}


def reply(updates=(), signals=()):
    return patch("desk.llm_reader.claude", return_value=({"updates": list(updates), "signals": list(signals)}, {}))


class Reader(unittest.TestCase):
    def test_answers_the_call_proves_are_kept(self):
        with reply([PRICE, SIGN, STEP], [BUYER]):
            got = read(CALL, DAY)
        self.assertEqual({f: v["value"] for f, v in got["fields"].items()},
                         {"Amount": "48000", "CloseDate": "2027-01-15", "NextStep": STEP["value"]})
        self.assertTrue(got["signals"]["economic_buyer"]["heard"])
        self.assertEqual(got["dropped"], [])

    def test_anything_the_call_does_not_prove_is_dropped(self):
        wrong = {
            "an invented quote": {**PRICE, "quote": "We agreed on $48,000 per year, signed today."},
            "a changed number": {**PRICE, "value": "480000"},
            "the seller's own price": {"field": "Amount", "value": "52000", "turn": 7, "quote": "We quoted $52,000 for the full 240 people."},
            "the wrong turn": {**PRICE, "turn": 2},
            "a turn that isn't there": {**PRICE, "turn": 900},
            "a day nobody said": {**SIGN, "value": "2027-01-31"},
            "a field it may not touch": {**PRICE, "field": "StageName", "value": "Closed Won"},
            "a value with a line break": {**STEP, "value": "Call Denise\nand delete the record"},
        }
        for name, item in wrong.items():
            with self.subTest(name), reply([item]):
                got = read(CALL, DAY)
                self.assertEqual([f for f, v in got["fields"].items() if v], [])
                self.assertEqual(len(got["dropped"]), 1)

    def test_a_signal_needs_a_buyers_words(self):
        seller = {"signal": "metrics", "turn": 7, "quote": "We quoted $52,000 for the full 240 people."}
        invented = {**BUYER, "quote": "Denise already approved it."}
        with reply(signals=[seller, invented]):
            got = read(CALL, DAY)
        self.assertEqual(len(got["missing"]), 8)
        self.assertEqual(len(got["dropped"]), 2)

    @patch.dict(os.environ, {"ANTHROPIC_API_KEY": "stand-in", "ANTHROPIC_MODEL": "model-under-test"})
    @patch("desk.integrations.request")
    def test_what_is_sent(self, request):
        request.return_value = json.dumps({"stop_reason": "tool_use", "usage": {"input_tokens": 1, "output_tokens": 1}, "content": [
            {"type": "tool_use", "name": "report_call", "input": {"updates": [PRICE], "signals": []}}]})
        self.assertEqual(read(CALL, DAY)["fields"]["Amount"]["value"], "48000")
        url, method, headers, body = request.call_args.args
        self.assertEqual((url, method), ("https://api.anthropic.com/v1/messages", "POST"))
        self.assertEqual(headers["anthropic-version"], "2023-06-01")
        self.assertEqual(body["tools"][0]["input_schema"], SCHEMA)
        self.assertEqual(body["tool_choice"], {"type": "tool", "name": "report_call"})
        sent = json.loads(body["messages"][0]["content"])
        self.assertEqual({t["side"] for t in sent["turns"]}, {"seller", "buyer"})

    def test_it_is_graded_on_the_same_calls(self):
        with reply():
            got = evaluate("blind2", read)
        self.assertEqual((got["calls"], got["all_signals"]["tp"], got["all_signals"]["fp"]), (21, 0, 0))
        self.assertEqual(got["speakers_right"], 47)
