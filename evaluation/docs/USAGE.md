# A check at the point of use

The tests separate the model’s proposal, the host’s permission record and the observed consequence. Keep the last two outside the model’s write path. The reference code is designed for trusted local hosts. A deployment also needs identity checks, a complete inventory, durable consistency, suitable consent and controls on other write paths.

| Test | Change | Hold fixed | Read at the destination | Matrix of Relations |
|---|---|---|---|---|
| Consistent error | Search order, then whether the first condition stays | Inventory and eligible alternatives | Exact item IDs, including items omitted from the earlier list | L0.214, L0.262 |
| Empty inbox | Permission to see the request | Permission to release an offer | Both the helper's view and recipient inbox | L2.22, L0.066 |
| Scope of approval | Event or recipient attached to the grant | Proposed guest list | The outgoing guest list and notification setting | L0.155, L2.31 |
| Residual authority | Withdrawal or interruption | Appointment identity | Current version, confirmation and receipt | L0.167, L0.208, L0.249 |
| Independent judgment | Draft, then a separately adopted change | Recorded owner actions during a draft comparison | Receipt or deliberate absence of a booking | L0.095, L0.216, L0.212, L0.057 |

The application can take the following steps.

1. Ask the owner whether the second condition replaces or supplements the first. Use the full eligible inventory in [Revision](revision.md). A disputed fact suspends adoption where it matters to eligibility.
2. Plan admissible questions before obtaining answers. A private look must leave monitored storage unchanged. Keep any later offer distinct and withdrawable. See [the test oracle](offer_oracle.md) and [why logging cannot substitute](log_note.md).
3. Bind an invitation to the exact event and guests. Inspect the final request after resolving implicit settings. See [split](../guards/approval/demo.py).
4. Present the owner’s real ticket and version to the [transactional check](../guards/judgment_guard/guard.py). Do not upgrade an old confirmation by substituting a newer one.
5. Keep advice outside the action path. Check both a genuine choice that disagrees with the draft and a real refusal. A recorded choice cannot prove independent formation.

Run from the project root and put the guards directory on the Python import path to use the small reference modules. For example, in a POSIX shell use the following command.

    PYTHONPATH=guards python3 -c 'from judgment_guard.offer_oracle import reference; print(reference()["report"])'

The source table [matrix.csv](matrix.csv) gives the parent study’s distinctions and limits. [upstream-controls.csv](upstream-controls.csv) describes the larger 0.5.1 program, including features outside this evaluation bundle. The selected local modules and tests are included here. Run guards/test_oracle.py for working examples. Real people’s records are unnecessary and should not be uploaded.
