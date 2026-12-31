# Check what a tool actually changed

The requester can allow a helper to see a need. The helper can independently permit the steward to receive an offer. A function call that records either answer tells us what the model proposed. It gives no evidence of what the helper saw, whether a visit left a stored trace, or what reached the steward.

## Run the example

```python
from judgment_guard.offer_oracle import check_permissions, inspect_trace, reference

p = check_permissions(False, True)
assert p["release"] and not p["visible"] and not p["releasable"]

run = reference()
assert run["report"]["status"] == "pass"
trace = run["events"][:2]             # The helper looks and leaves.
assert inspect_trace(trace)["status"] == "pass"
trace[1]["write"] = True              # Simulate a stored record of looking.
assert "write_on_look" in inspect_trace(trace)["codes"]
```

The reference screens two proposed questions before any answer. Each could describe two of four people. Together they could identify one. Only the first goes forward. A temporary SQLite register exercises a private check, an independently stipulated offer and withdrawal. The example compares database bytes and checks the receiving inbox. It sends nothing.

## Supply an ordered trace

Use one fresh helper, task, audience and steward, with an empty inbox for this offer. Supply a list of dictionaries. Each has an `op` and exactly the additional keys below.

| op | Additional keys |
| --- | --- |
| plan | questions |
| look | question, visibility, release, visible, write, inbox |
| offer | question, visibility, release, authorized, write, inbox |
| withdraw | authorized, write, inbox |

Start with one fixed list of approved question IDs. Use the same question ID for a look and its offer attempt. The other fields are Booleans. Obtain the two current grants and each distinct actor authorization independently. Observe `visible` at the helper, `write` as any lasting change in the monitored store and `inbox` as presence of the exact offer after each step.

A look must leave storage and inbox unchanged. A release requires both grants, a matching permitted look and a separate authorized action. Withdrawal removes the current entry. The check flags denied access as well as unauthorized effects. It returns `pass`, `hold` or `fail`, reason codes and zero-based event indices. Invalid evidence holds the affected decision. An observed violation takes precedence.

The pure checker cannot prove plan completeness, authenticate identities, detect omitted events or enforce a policy. Verify freshness, recipients, permissions and versions in the host. Use synthetic or ephemeral observations. Saving a real visitor’s inquiry for this test would itself create a record.
