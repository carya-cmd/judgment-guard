# Revising a classification in one inquiry

A workshop offers digital copies at Alder and Birch and paper copies at Cedar and Elm. A visitor asks for digital because the original must stay with them. Alder takes the original away. Cedar lets the visitor keep it in hand.

The workshop could acknowledge the objection and search the two digital desks again. That would still leave Cedar out. The visitor needs to say whether a digital result matters in its own right. The desks need to say how each one handles the original. A fact under dispute needs a way back to the responsible office.

## Try the example

Run from the extracted package using Python 3.11 or later. The fictional example combines the roles for teaching. In an integration, the host must separate them.

```python
from judgment_guard.revision import Revision, gallery

g = Revision(scope="visit-31", owner="Lee", items=gallery(), proxy="Digital copy")
view = g.preview()
assert view["active"] == ["A", "B"]

question = "Does the original stay with me throughout?"
view = g.challenge("Lee", question, "replace", version=view["version"])
assert view["held"] == ["A", "B", "C", "D"]
assert not view["active"]

# The host supplies independently checked answers for this exact inquiry.
for desk, answer in zip("ABCD", [False, True, True, False], strict=True):
    view = g.attest("visit-31", question, desk, "desk report", answer,
                    version=view["version"])
assert view["before"] == ["A", "B"]
assert view["after"] == ["B", "C"]
assert view["added"] == ["C"] and view["removed"] == ["A"]
assert not view["active"] and view["can_adopt"]

# Present the changed list and its reasons before acting on the owner's choice.
view = g.adopt("Lee", version=view["version"])
assert g.at_use("Lee", version=view["version"]) == ["B", "C"]

# Lee has a separate reason to require a digital copy as well.
view = g.challenge("Lee", question, "retain", version=view["version"])
assert view["after"] == ["B"] and not view["active"]
view = g.adopt("Lee", version=view["version"])
assert view["active"] == ["B"]
```

The second comparison changes the rule applied to the same reports. Replacing the original filter can bring excluded desks back. Retaining it imposes both requirements. Neither mode changes independent eligibility. A confirmed empty list is possible. The application must distinguish that result from a pending review.

## Decide who can change what

Construct one `Revision(scope, owner, items, proxy)` per private inquiry. The owner is the person authorized to determine that inquiry's rule. The scope identifies a specific object, context and period established by the host. The proxy is a human-readable name for the existing criterion. The host must supply the full relevant catalog, including entries the existing filter excluded. Passing only its current matches makes recovery impossible.

Each item has exactly four fields. Use unique, stable `id` strings, a readable `title`, a Boolean `proxy` indicating whether the original criterion holds and a Boolean `eligible` for independent constraints. One to 256 items are permitted. These two initial facts must be known. A host that cannot establish them should hold the inquiry for review. Never substitute a guess. A changed item identity, original classification or scope requires a new, reconciled inquiry. The catalog is copied at construction.

Use the following methods only through a trusted host. Each mutation takes `version=` as a required keyword and returns a new complete view. Method arguments are in call order below.

| Who | Operation | Effect |
| --- | --- | --- |
| Owner | `challenge(owner, question, mode)` | Introduce a positive yes-or-no criterion in the owner's words and choose `replace` or `retain`. Suspend the previous active list. |
| Host | `attest(scope, question, item_id, source, value)` | Add or replace one checked source's Boolean report for an exact item and question. A value of `None` withdraws that source's existing report. |
| Owner | `dispute(owner, item_id, reason)` | Challenge an answer to the current question. The original reports remain visible. The objection itself supplies no answer. |
| Host | `resolve(scope, question, item_id, source, value, reason)` | Record a reasoned Boolean determination for an explicit objection or a conflict. This supersedes all current reports for that item and clears that objection. Past reports stay in history. |
| Host | `eligibility(scope, item_id, eligible, reason)` | Update a separate requirement in this inquiry. Previously excluded items may require more evidence on becoming eligible. |
| Owner | `adopt(owner)` | Make a fully determined preview active within this inquiry. |
| Owner | `undo(owner)` | Abandon the challenge and restore the original criterion under current eligibility. The history stays available. |
| Host | `preview()` | Read a detached snapshot. No version argument is needed. |
| Owner via host | `at_use(owner, version=...)` | Check the exact version again before using the current list. This read rejects a pending review. |

All input strings must be trimmed, nonempty and printable with a maximum of 100 Unicode code points, following the package's token rules. Pass actual Booleans for facts. Source names are case sensitive. Each item supports up to 32 current reporting sources. Strings are compared exactly. The code does no language interpretation, evidence verification or automatic question rewriting. The host should establish which answer satisfies the intended requirement before admitting reports.

## Inspect a dispute

Continue the first example. A new report from the same office cannot dispose of an objection.

```python
old = view["version"]
view = g.dispute("Lee", "B", "The intake slip says I must leave the original.",
                 version=old)
assert view["held"] == ["B"] and view["question"] == question
assert view["mode"] == "retain" and not view["active"]
view = g.attest("visit-31", question, "B", "desk report", False,
                version=view["version"])
assert view["held"] == ["B"]
view = g.resolve("visit-31", question, "B", "office review", False,
                 "The desk confirmed off-site copying.", version=view["version"])
assert view["can_adopt"] and view["after"] == []
assert view["state"] == "pending"
view = g.adopt("Lee", version=view["version"])
assert g.at_use("Lee", version=view["version"]) == []
assert view["state"] == "adopted"
```

Changing the exact question retires active reports. Switching modes with the same question preserves the reports. Changing either always reopens the review. On returning to an earlier question, including after undo, an unresolved explicit objection returns for the identical text in this instance. Old reports do not return. Ordinary disagreement between sources is computed from live reports. Separate it from an explicit objection that requires resolution.

A modified spelling or paraphrase can escape an exact comparison. A fresh instance knows nothing about an older inquiry. The host must reconcile related questions, unresolved objections and conflicting evidence across text changes, objects, sessions and restarts. It should route any claim about the public record to the responsible steward separately. No edit here corrects that public record.

## Read the result

- `state` is `original`, `pending` or `adopted`. Both `question` and `mode` are empty (`None`) in the original state. The view also includes `scope`, `owner`, `proxy` and an opaque `version`.
- `before` always recomputes the original criterion under the current eligibility constraints. `after` lists definite matches under the proposed rule, or the original rule if no challenge exists. `added` identifies entries recovered by the proposal. `removed` lists original matches it definitely excludes. A formerly matching entry with an unresolved relevant answer appears in `held` and stays out of `removed`.
- `rows` gives every item, its source map in `evidence`, any explicit `dispute`, the current `fact`, the `result` and its `reason`. Fact states are `yes`, `no`, `unknown`, `conflict` and `disputed`. A single contrary report establishes conflict, regardless of agreement among other reports. A dispute takes precedence over reports. Only relevant unresolved facts place the entry on hold. A definite exclusion on eligibility or a retained criterion already settles that entry.
- `active` is empty throughout a pending review. `can_adopt` requires pending status with no held item. A single definite match alongside five unknowns would still be a partial answer. The pilot blocks adoption of a partial answer. This can delay use when a report cannot be secured. The host should provide a human review path and access to all descriptions.
- `history` gives ordered snapshots of the outcomes, owner, scope, question, mode, role, action and details of each accepted change. Source reports, withdrawals and reasons can be traced to their events. This is an in-memory, session-limited record. A caller cannot edit the internal state by modifying a returned view.

## Integration limits

The trusted host verifies identity and authorizes method calls. Owner labels and version strings alone do not authenticate anyone. Expose only the owner's scoped actions to that person. Never expose the Python object, the host's reporting methods or the adoption action to a model. Before using a version, display the actual criteria, reports and unresolved cases. A version check cannot establish that a person read the preview or chose freely.

Every successful mutation changes the version. A report, withdrawal, objection, disposition or eligibility change while a challenge exists suspends even a previously adopted list, including where the apparent matches stay the same. Invalid or stale calls raise `ValueError`. Reconcile a rejected change against the latest view before continuing. A failed withdrawal attempt can leave an older state in memory. Hold downstream use until the host has accounted for the report.

One lock serializes calls within a single instance. The host is responsible for synchronizing outside changes, expiry, concurrent workers, persistence, confidentiality and any later action. An `at_use` read cannot prevent a later change between that read and another system's write. The code has no transaction over those systems, no notification channel, no durable identity or audit service and no ability to issue a reservation. It stores a full history in memory for a short inquiry. Treat it as private and set appropriate limits on session length and retention.

A direct, complete comparison of every desk under the person's stated requirement can reach the same set. This pilot adds a trace of how the rule changed, a separate path for factual disputes and checks against stale adoption. A human can still ask a poor question, omit an item, attest a false answer or disagree about what the question means.

## Matrix design

| Matrix of Relations v1.0 | Design decision |
| --- | --- |
| L3.03 and L4.11 | Two desks with the same output format can differ in custody. Let the owner introduce that distinction. |
| L0.202 and L0.214 | Compare replacement and conjunction over identical evidence. Verify the change in membership. |
| L0.170 and L2.20 | Keep the disputed report separate from the owner's rule. Require an effective resolution and renewed review. |
| L0.182 | Limit each decision to one inquiry. Preserve outstanding objections across exact re-entry in the same instance. |

*The Matrix of Human Purpose* also guided the design.

For the focused checks, run `python3 -B -m unittest discover -s tests -p test_revision.py` from the release root.
