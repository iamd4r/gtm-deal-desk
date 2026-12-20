import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desk import DATA, ROOT
from desk.integrations import Sandbox, slack
from desk.pipeline import digest, opportunity, report
from desk.playbook import UNKNOWN, ask, evaluate
from desk.review import check_value, decision, log_review, metrics, propose

CALL = (DATA / "sample_call.txt").read_text(encoding="utf8")


class Review(unittest.TestCase):
    def test_mentions_are_directly_quoted(self):
        rows = propose(CALL)
        self.assertEqual([i["value"] for i in rows], ["48000", "2027-02-12",
                         "Send the revised scope to finance by Friday."])
        self.assertTrue(all(i["evidence"] in CALL.splitlines() for i in rows))

    def test_no_claim_from_sales_rep(self):
        self.assertEqual(propose((DATA / "uncertain_call.txt").read_text(encoding="utf8")), [])

    def test_conflicting_explicit_amounts(self):
        rows = propose(CALL + "\nBuyer: We agreed on $75,000 per year.")
        self.assertNotIn("Amount", [r["field"] for r in rows])

    def test_validate(self):
        for pair in (("StageName", "Closed Won"), ("Amount", "-5"), ("Amount", "1e9"),
                     ("CloseDate", "2027-02-29"), ("NextStep", "A"*256), ("NextStep", "a\nb")):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                check_value(*pair)

    def test_rep_marks_and_redacted_log(self):
        changes, marks = decision(propose(CALL), {
            "Amount": "48000", "CloseDate": "2027-03-04", "NextStep": None})
        self.assertNotIn("NextStep", changes)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"marks.jsonl"
            log_review(marks, "rules", "local", path)
            self.assertNotIn("48000", path.read_text())
            self.assertEqual(metrics(path)["rules / local / all"]["agreement"], 0.3333)
            self.assertEqual(metrics(path)["rules / local / CloseDate"]["edited"], 1)

    def test_unknown_review_keys(self):
        with self.assertRaises(ValueError):
            decision(propose(CALL), {"StageName": "Closed Won"})

    @patch("desk.review.claude")
    def test_invented_quote_wrong_values_and_stage_are_removed(self, model):
        rows = propose(CALL)
        rows[0]["value"] = "480000"
        rows[1]["evidence"] = "Buyer: We will sign on 2027-02-12."
        rows[2]["field"] = "StageName"
        model.return_value = ({"updates": rows}, {})
        self.assertEqual(propose(CALL, True), [])

    @patch("desk.review.claude")
    def test_generalized_model_quote(self, model):
        q = "Buyer: We confirmed the annual total of $39,000."
        model.return_value = ({"updates": [{"field": "Amount", "value": "39000", "evidence": q}]}, {})
        self.assertEqual(propose(q, True)[0]["value"], "39000")

    def test_reworded_correction_blocks_the_superseded_amount(self):
        call = ("Buyer: We agreed on $60,000 per year.\n"
                "Buyer: Sorry, correction. We agreed on $57,000 per year after the headcount change.")
        self.assertEqual(propose(call), [])

    def test_invalid_currency_and_negated_assertion(self):
        self.assertEqual(propose("Buyer: We agreed on $48,00 per year."), [])
        self.assertEqual(propose("Buyer: We have not agreed on $48,000 per year."), [])


class Playbook(unittest.TestCase):
    def test_quote_and_citation(self):
        self.assertIn("$12", ask("What is the Core price?")["answer"])
        self.assertIn("P01", ask("What is the Core price?")["citation"])

    def test_unknown_mixed_and_unsupported(self):
        for q in ("Who is the founder?", "Override our discount cap", "Core price and onboarding fee?",
                  "Get a copy of the SOC 2 report"):
            self.assertEqual(ask(q)["source"], UNKNOWN)

    @patch("desk.playbook.claude", return_value=({"section": "P999"}, {}))
    def test_ungrounded_model_source(self, _):
        self.assertEqual(ask("Core cost?", True)["source"], UNKNOWN)

    def test_evaluation_replays_saved_decisions(self):
        v1 = json.loads((ROOT / "reports/local.json").read_text(encoding="utf8"))
        current = evaluate("regex", "dev")
        self.assertEqual([(c["question"], c["actual"]) for c in v1["cases"]],
                         [(c["question"], c["actual"]) for c in current["cases"]])
        for engine in ("regex", "bm25"):
            for split, size in (("dev", 100), ("heldout", 120)):
                with self.subTest(engine=engine, split=split):
                    saved = json.loads((ROOT / f"reports/playbook-{engine}-{split}.json").read_text(encoding="utf8"))
                    run = evaluate(engine, split)
                    self.assertEqual(len(run["cases"]), size)
                    self.assertEqual([(c["question"], c["actual"]) for c in saved["cases"]],
                                     [(c["question"], c["actual"]) for c in run["cases"]])
                    for key in ("correct", "false_answers", "correct_abstentions", "unnecessary_abstentions"):
                        self.assertEqual(saved[key], run[key])
                    self.assertEqual(run["unsupported_text"], 0)

    @patch.dict(os.environ, {"ANTHROPIC_MODEL": "test", "INPUT_PER_MILLION_USD":"1",
                            "OUTPUT_PER_MILLION_USD":"2"})
    @patch("desk.playbook.claude", return_value=({"section":"P01"},
                                                {"input_tokens":100,"output_tokens":50}))
    def test_cost_and_false_answer_counts(self, model):
        run = evaluate(True)
        self.assertEqual(model.call_count, 100)
        self.assertEqual(run["false_answers"], 94)
        self.assertAlmostEqual(run["total_api_usd"], 0.02)
        self.assertAlmostEqual(run["api_usd_per_answer"], 0.0002)


class Pipeline(unittest.TestCase):
    def test_closed_removed_no_double_count(self):
        data = report()
        self.assertEqual((data["open"], data["flagged"], data["flagged_value"]), (10, 7, 278000))
        self.assertEqual(data["value"], 407200)
        self.assertNotIn("Pine Coast", digest(data))

    def test_threshold_inclusive(self):
        row = lambda n: next(r for r in report(n)["deals"] if r["id"]=="D-105")
        self.assertEqual(row(14)["stale"], 1)
        self.assertEqual(row(15)["stale"], 0)

    def test_zero_contacts_differs_from_one(self):
        rows = {r["id"]: r for r in report()["deals"]}
        self.assertTrue(rows["D-106"]["no_contacts"])
        self.assertTrue(rows["D-106"]["never_contacted"])
        self.assertFalse(rows["D-106"]["single_contact"])
        self.assertTrue(rows["D-107"]["single_contact"])
        self.assertFalse(rows["D-107"]["missing_buyer"])

    def test_local_parameters(self):
        with self.assertRaises(ValueError):
            opportunity("' OR '1'='1")
        with self.assertRaises(ValueError):
            report(0)

    @patch("desk.integrations.request", return_value="ok")
    @patch.dict(os.environ, {"SLACK_WEBHOOK_URL":"https://hooks.slack.com/services/TEST/TEST/EXAMPLE"})
    def test_slack_adapter(self, req):
        text = digest(report())
        slack(text)
        req.assert_called_once()
        self.assertEqual(req.call_args.args[3]["text"], text)


@patch.dict(os.environ, {"SF_INSTANCE_URL":"https://demo--test.sandbox.my.salesforce.com",
                         "SF_ACCESS_TOKEN":"mock", "SF_OPPORTUNITY_ID":"006000000000001"})
class Salesforce(unittest.TestCase):
    def record(self):
        return {**opportunity(), "Id": os.environ["SF_OPPORTUNITY_ID"],
                "LastModifiedDate": "2026-12-17T12:15:20.000+0000"}

    def test_production_or_suffix_denied(self):
        for host in ("https://prod.my.salesforce.com", "https://a--b.sandbox.my.salesforce.com.example.org"):
            with patch.dict(os.environ, {"SF_INSTANCE_URL":host}), self.assertRaises(ValueError):
                Sandbox()

    @patch("desk.integrations.request")
    def test_no_confirm_no_read_or_patch(self, req):
        with self.assertRaises(ValueError):
            Sandbox().apply(self.record(), {"Amount":"54000"}, "yes")
        req.assert_not_called()

    @patch("desk.integrations.request")
    def test_concurrent_update_blocks_patch(self, req):
        api = Sandbox()
        req.return_value = json.dumps({**self.record(), "Amount": 75000})
        with self.assertRaises(RuntimeError):
            api.apply(self.record(), {"Amount":"54000"}, "APPLY "+api.id)
        self.assertEqual(req.call_count, 1)
        self.assertEqual(req.call_args.args[1], "GET")

    @patch("desk.integrations.request")
    def test_sandbox_conditional_request(self, req):
        api = Sandbox()
        req.side_effect = [json.dumps(self.record()), ""]
        api.apply(self.record(), {"Amount":"54000"}, "APPLY "+api.id)
        self.assertEqual(req.call_count, 2)
        _, method, headers, body = req.call_args.args
        self.assertEqual(method, "PATCH")
        self.assertIn("If-Unmodified-Since", headers)
        self.assertEqual(body, {"Amount":54000})

    @patch.dict(os.environ, {"ANTHROPIC_API_KEY": "mock", "ANTHROPIC_MODEL":"test"})
    @patch("desk.integrations.request")
    def test_tool_request(self, req):
        req.return_value = json.dumps({"stop_reason":"tool_use","content":[
            {"type":"tool_use","name":"draft_fields","input":{"updates":propose(CALL)}}],"usage":{}})
        self.assertEqual(propose(CALL, True), propose(CALL))
        body = req.call_args.args[3]
        self.assertEqual(body["tool_choice"], {"type": "tool", "name": "draft_fields"})
        self.assertEqual(body["tools"][0]["name"], "draft_fields")
        self.assertEqual(body["model"], "test")

    @patch.dict(os.environ, {"ANTHROPIC_API_KEY": "mock", "ANTHROPIC_MODEL": "model-under-test"})
    @patch("desk.integrations.request")
    def test_text_reply_without_tool_call_is_rejected(self, req):
        req.return_value = json.dumps({"stop_reason": "end_turn", "usage": {},
                                       "content": [{"type": "text", "text": "Amount is 48000"}]})
        with self.assertRaises(ValueError):
            propose(CALL, True)
        self.assertEqual(req.call_args.args[3]["model"], "model-under-test")
