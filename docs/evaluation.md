# Measurement notes

## Call review

Only Amount, CloseDate and NextStep are eligible. The review process checks that a proposal quotes an exact buyer line, that the value appears there in an expected format and that the field is allowed. Conflicting explicit values suppress a proposal. These checks are conservative and cannot resolve every contradiction or identify every misleading statement.

| Example | Expected behavior |
| --- | --- |
| [Buyer confirms details](../data/sample_call.txt) | Propose three fields. A target date leaves the stage untouched. |
| [Rep suggests price and timing](../data/uncertain_call.txt) | Propose nothing. |
| Two conflicting agreed annual amounts | Withhold Amount for manual review. |
| Opportunity changed since the initial read | Stop before the sandbox write. |

The field-level **agreement rate** divides unchanged acceptances by all reviewed proposals, including edits and skips. Reports separate the local and Claude paths. It cannot reveal omitted fields or determine if a rep approved a mistake. For a factual accuracy study, label a separate set of transcripts with expected values and omitted fields before running the model.

## Sales playbook

The [100 questions](../data/questions.csv) cover 72 supported prompts across 12 fictional policies and 28 prompts that should be refused. The engine receives only the question and source passages. The evaluator loads the expected ID separately.

| Metric | Definition |
| --- | --- |
| Accuracy | Exact expected ID or correct UNKNOWN divided by all 100 questions. |
| False answers | Count of answered questions where the source does not match the key, including unsupported questions. |
| Unsupported text | Count of answers without a citation or with text different from the cited source. The renderer copies the source verbatim, making this a construction check. |
| Unnecessary abstentions | Supported questions returned as UNKNOWN. |
| Latency | Wall-clock milliseconds per lookup, excluding report writing. Median and nearest-rank p95. |
| API cost | Input tokens times input rate plus output tokens times output rate, divided by one million. Report both cost per query and cost per non-abstained answer. |

Compare [the first run](../reports/first-run.json), [initial patterns](../reports/first-rules.json) and [the revised run](../reports/local.json). These are self-authored synthetic regression checks. No Claude benchmark has been claimed. Both versions used the same questions, and changes were informed by the errors.

The two remaining misses ask about quarterly installments and a timing objection. Both receive an abstention. For the next evaluation, freeze the matcher first and collect a blind set of paraphrases, exceptions, multi-intent requests and unsupported questions. Report failures alongside any aggregate score.

## Deal risk

The [SQL](../sql/risks.sql) runs against [fictional records](../sql/seed.sql) dated December 20, 2026. It aggregates contact roles before the join, excludes two closed opportunities and uses an inclusive inactivity threshold. A missing date is a separate flag. No contacts and a single contact are different cases. Multiple risks do not multiply dollar values.

The results rank deals by flag count, then face value. Arrowhead has one known contact, no recorded economic buyer and 35 idle days. Bayline has recent activity and two contacts but lacks a confirmed economic buyer. The query surfaces a reason to follow up, without inferring a probability of loss.

## Test boundaries

Python tests cover extraction, evidence rejection, decisions, approval and stale-write checks, the reference evaluation, SQL edge cases and Slack payloads. External HTTP tests replace the network adapter. The MCP test connects a real local client and server over stdio, with remote CRM reads disabled. JavaScript tests exercise the offline controls in a DOM and compare all 100 decisions with Python.
