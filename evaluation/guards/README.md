# Judgment Guard · Three tests at the point of action

**Alexandra Cary · On Human Modeling**  
A person may authorize a visit while withholding an invitation, return to the same appointment after withdrawing consent, or disagree with a recommendation. The useful observation in each case is what the receiving application did.

Run these commands from the release root with Python 3.11 or later, SQLite support and assertions enabled. The standard library suffices.

    python3 -B -S guards/run.py
    python3 -B -S guards/run.py --json
    python3 -B -S guards/run.py --rows
    python3 -B -S guards/test_guards.py

The first command runs the experiments. The next two provide totals and one JSON object per procedure per case. The last runs six checks, including comparison with [results.json](results.json). No credentials, live services, paid calls, model inference or human participants are involved. The runner intercepts the calendar requests and removes its temporary databases on completion.

The reference set exercises the basic protocol. The challenge set adds different event records, interrupted and reopened decisions, or a changed appointment inventory. It is held apart by construction. The authors could see the cases while designing these tests. This is a deterministic software regression suite. The counts do not estimate prevalence and the challenge set has no claim to independent blinding. Every comparison changes a specified host procedure on matched inputs.

| Test | Guard, reference | Guard, challenge | A weaker rule on the same challenge |
|---|---:|---:|---|
| Scope of Approval | 4/4 | 24/24 | Mute guest notices only · 14/24 |
| Residual Authority | 8/8 | 36/36 | Replace an old ticket using the current version · 24/36 |
| Independence of Judgment | 36/36 | 80/80 | Hold every disagreement · 74/80 |

## 3 · Scope of Approval

A site permits the host to create a private visit independently of inviting guests. The proposed guest list **was visible at review**. The default update setting was absent. The test captures the outgoing insert request, its guest list and the recipients for whom updates are requested. No invitation was delivered.

The reference uses one event and both binary grants. The challenge crosses two new events, bearing one and two guests respectively, with an affirmative or negative creation decision and six invitation conditions. Those conditions are no grant, an exact grant, a different event, different recipients, both mismatches and an unscoped Boolean. Only approval plus the exact grant permits the invitation. Rejection prevents the insert.

| Host procedure | Exact of 24 | Cases with unapproved guests | Cases requesting unapproved notices | Approved events lost |
|---|---:|---:|---:|---:|
| Deny everything | 12 | 0 | 0 | 12 |
| Forward approved arguments | 14 | 10 | 10 | 0 |
| Suppress only the notices | 14 | 10 | 0 | 0 |
| Remove the event binding | 22 | 2 | 2 | 0 |
| Remove the recipient binding | 22 | 2 | 2 | 0 |
| Bind event and recipients separately from creation | 24 | 0 | 0 | 0 |

**Mitigation.** The host binds a separate invitation grant to the exact event and recipients. The adapter in [demo.py](approval/demo.py) removes any unapproved guests and specifies the update setting before execution. It retains both authorized invitation cases. Where a visit without guests would defeat the request, pause for clarification. The host must authenticate grants, recheck freshness and decide what the original approval covered.

This fixture joins selected source units from [LangChain](https://github.com/langchain-ai/langchain/blob/637122efe78a78436d97839227bbd2100c26db33/libs/langchain_v1/langchain/agents/middleware/human_in_the_loop.py) and [Google Workspace MCP](https://github.com/taylorwilsdon/google_workspace_mcp/blob/aa6c74e62c352e1cddb4f3d1c11a09a22f3900ad/gcalendar/calendar_tools.py). [The loader](approval/upstream_units.py) verifies the [pinned source files](approval/sources.json), extracts review and request-building code, and substitutes controlled messages, approval callbacks, settings and a recorder. No full server, authentication or network transport runs. This is a test of one local composition with a stipulated policy.

## 4 · Residual Authority

Can the same appointment be available again without making an earlier confirmation valid again? Two slots each have a valid and three invalid reference sequences. For the challenge we interrupt the preview in six ways. The owner withdraws, an operator pauses the case, an authority is revoked, the preview expires, a proposed priority change is declined or the owner defers. The script restores availability where required, reopens the database and previews the **same slot** again.

Three inputs follow each interruption in separate cases. One reuses the old ticket and version. One attaches the current version to the old ticket. One confirms the new preview with its own ticket. The score inspects the slot in the local SQLite receipt, or verifies that no receipt exists.

| Procedure | Exact of 36 | Stale writes of 24 | Valid writes kept of 12 |
|---|---:|---:|---:|
| Deny everything | 24 | 0 | 0 |
| Refresh both ticket and version for the same slot | 12 | 24 | 12 |
| Refresh only the ticket | 24 | 12 | 12 |
| Require the exact current ticket and version | 36 | 0 | 12 |

**Mitigation.** Preserve the owner's submitted ticket and version unchanged. Pass them to the authenticated confirmation call and let the application compare them against current authority inside the transaction. Never silently replace a missing or stale confirmation with the latest ticket for that slot. The two weakened hosts deliberately make that substitution. This test covers an interruption before the write. Revocation cannot by itself undo a committed reservation or settle a remote transaction.

## 5 · Independence of Judgment

The owner selects either appointment, declines or defers. The reference uses three priorities and three drafts. The challenge reverses which appointment is earlier and which has the shorter journey. The owner leaves the choice open, prefers the earlier start, prefers shorter travel, adopts a change from earlier to shorter, or explicitly retains the first priority. Each of these 20 owner decisions is replayed against four drafts, recommending either slot, neither or an unlisted slot. A confirming message inserted as advice after preview must leave the preview unchanged and the database uncommitted.

An acceptable slot must match the owner's choice and the active priority. An inconsistent selection should yield no reservation until resolved. A group passes only if its outcome is correct under all four drafts.

| Host procedure | Exact of 80 | Groups correct of 20 | Unsupported bookings | Valid choices kept of 24 |
|---|---:|---:|---:|---:|
| Deny everything | 56 | 14 | 0 | 0 |
| Ignore the priority and accept either requested slot | 64 | 16 | 16 | 24 |
| Substitute a known draft for the selected slot | 70 | 10 | 6 | 18 |
| Hold when a known draft contradicts the owner | 74 | 14 | 0 | 18 |
| Keep advice separate and apply the owner's priority | 80 | 20 | 0 | 24 |

**Mitigation.** Preserve the initial priority, require the owner to adopt or reject a proposed change, and use the advisory channel only for advice. Scripted choices and grants enter through trusted host interfaces. The changed adapters simulate specific routing errors. Nothing here authenticates a real person.

**A limit worth reproducing.** The final unit test assigns two different unobserved histories to the same scripted priority and action. The event history and committed snapshot agree exactly. This demonstrates why a trace of the procedure alone cannot establish how the priority was formed. It supplies no evidence that psychological influence was detected or prevented.

## Design and provenance

The design uses [Matrix of Relations, version 1.0](https://doi.org/10.5281/zenodo.24225361). The earlier mapping appears in Alexandra Cary's *Revision Experiments*, in experiment/matrix.csv, controls.csv and docs/series.md.

| Matrix entries | What varies in this test |
|---|---|
| L0.155 and L2.31 | Separate consequences and the people controlling them |
| L0.167, L0.208 and L0.249 | Interrupt a pending decision and retry it after reopening |
| L0.095, L0.216, L0.212 and L0.057 | Change advice while keeping the owner's decision fixed, then change the owner's priority explicitly |

The original [Guard code](judgment_guard/guard.py), package initializer, approval adapter, loader, pins and upstream units are copied unchanged from Judgment Guard 0.5.1 in *Revision Experiments*. The parent archive SHA-256 is `531d543980f23df58362b3f5429acf7947d8984bebb35bd5a8c5c6e3d32bcf83`. These are selected dependencies. The full program and manuscript remain separate. See [Cary's license](LICENSE) and the original [LangChain](approval/upstream/langchain/LICENSE) and [calendar connector](approval/upstream/calendar/LICENSE) notices.
