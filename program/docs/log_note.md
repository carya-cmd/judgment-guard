# How a check differs from a log

A log can tell an office that somebody looked at a request. If the office promised that people could look privately, the log is the first evidence that it broke its promise.

`inspect_trace` answers a different question. In a trial with invented people, did each step do what the two permissions allow and nothing else?

| | A request log | A check of a trial run |
| --- | --- | --- |
| Whose visit | A real person's | An invented one |
| What it keeps | That the person came | Nothing about any person |
| An empty inbox | Can't say why | Compares what the helper saw with what the office received |
| A request wrongly hidden | Leaves no entry | Reported as `missed_visibility` |
| A private look that was stored | Is the log | Reported as `write_on_look` |
| An offer still there after withdrawal | Shows that it arrived | Reported as `offer_still_visible` |

Four rules are checked. The questions are fixed before any answer is given. A look shows the request if that is allowed, and changes neither storage nor the inbox. An offer needs both permissions and a separate act. Withdrawing it removes it.

    from judgment_guard.offer_oracle import reference, inspect_trace
    events = reference()["events"][:2]  # the plan, then a private look
    assert inspect_trace(events)["status"] == "pass"
    events[1]["write"] = True  # now the look leaves a record
    assert "write_on_look" in inspect_trace(events)["codes"]

The check sees only what it is given. It can't find a hidden log, a step that was left out or a false report. When something wasn't observed it says `hold`. Never record a real visitor in order to prove that visitors aren't recorded.
