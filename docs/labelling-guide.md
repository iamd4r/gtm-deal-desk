# How the calls are labelled

These rules were written before the call engine. The development calls and the blind calls are labelled the same way.

Turns are numbered from 1 in the order people speak. Header lines (title, participants) are not turns.

## Fields

| Field | Label it when | Leave it empty when |
| --- | --- | --- |
| `Amount` | A buyer says, in their own turn, that an annual price is agreed, approved or confirmed. Whole dollars. If they use shorthand (“142 for year one”) and the rep's last number settles what it means, label the full number. | The buyer only says yes to the rep's number. It is a budget, a guess, a monthly price, another vendor's price or a cost they described. |
| `CloseDate` | A buyer names the day they will sign, or repeats a day the rep proposed. Relative days (“next Friday”) are worked out from the call date. “End of the month” means its last day. | The buyer only says yes to the rep's date. The timing is vague (“sometime in Q1”) or depends on a concession nobody has granted. The date is a go-live, a meeting, a board vote or an NDA. |
| `NextStep` | Every turn where either side commits to, or asks for, a concrete action. More than one turn can be right. | Nobody commits to anything. |

## Deal signals

Only a buyer's words count as evidence. Each signal lists the turns that prove it.

| Signal | The buyer… |
| --- | --- |
| `metrics` | puts a number on the problem or on the result they want |
| `economic_buyer` | says who controls or approves the money |
| `decision_criteria` | says what the product must do or prove to win |
| `decision_process` | describes the steps, people or meetings between now and a yes |
| `paper_process` | mentions legal, security, procurement, contract terms or how signing happens |
| `pain` | describes a problem they have now or had recently |
| `champion` | acts, or promises to act, for the deal inside their company |
| `competition` | names another vendor, the current one, or doing it themselves |

`yes` turns are clear evidence. `maybe` turns are ones two fair people could disagree about. If the engine picks a `maybe` turn, or stays silent on a signal that has only `maybe` turns, that signal is left out of the score.

## Scoring

The engine's first quote for a signal is graded. A quote outside `yes` and `maybe` is one false positive, and also one miss if a `yes` turn exists. A wrong field value counts the same way.
