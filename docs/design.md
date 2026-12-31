# Why it is built this way

**Only the buyer can confirm.** Reps hear what they hope to hear. A price the rep said and the buyer never repeated is listed under "Heard, but not proposed", not put in the CRM. This costs some recall: "Sounds good" to a rep's number is not enough.

**The engine points, it doesn't write.** It returns a turn and a character range. The quote on screen is copied from that range. A wrong pick is still something the buyer said, and you can see it in place.

**A small model, on purpose.** The deal signals come from rules plus eight logistic regressions with whole-number weights. They run in the browser in about two milliseconds a call, give the same answer every time, and never see a network. A large language model would likely read more loosely worded lines. That is why there is an optional one, with its work checked: a quote that isn't in the call, or a number that isn't in the quote, is dropped before anyone sees it ([desk/llm_reader.py](../desk/llm_reader.py)). It has not been run against the live API yet.

**A missing signal becomes a question.** The engine misses about one signal in four, so "not heard" is never shown as a fact about the deal. It is shown as the next thing to ask.

**The date and the stage have to agree.** Approving a January signing date on a Discovery deal raises a flag at once. The engine won't move the stage for you. It is your judgement, and it is one click.

**One file, with the doors locked.** The page's security policy allows only its own script and style, by hash, and no background requests at all. You can check that in the Network tab, or by turning off your wifi. This matters more than a privacy statement when the input is a customer call.

**Two languages, one answer.** Python for the command line and the assistant, JavaScript for the page. Whole-number weights make the scores match exactly, and a test compares both on 524 inputs.

**Lock the test, then run it.** Outside calls were picked by hash before the engine existed. The engine was hashed before each blind set was opened, and `tests/test_calls.py` fails if the engine changes. The cost is real: a mistake found later stays unfixed until there are new calls to test on. There is one, and it is [listed](evaluation.md#known-since).

**Writes are narrow.** The optional Salesforce connection accepts one record in a sandbox, three fields, a typed confirmation, and refuses if the record changed since it was read.

## What would come next

1. Twenty real, consented calls labelled by someone else. Every other number is a stand-in for that one.
2. Champion. It found one of six. People show it by what they did last week, in many different words.
3. The language model reader, scored on the same locked calls.
