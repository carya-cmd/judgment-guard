# The application boundary

## Places where the system can intervene

The host imports source facts, binds the active owner to a case and provides a local destination. The assistant has access only to an advisory interface under host control. It must never receive the Python object, filesystem, operator shell, link or credentials for a write. A caller that already controls the host can impersonate a source or write the database directly. The package does not isolate processes for the integrator.

The local editor uses a temporary link for one case on 127.0.0.1. Anyone holding it can operate that case. Use a trusted single-user machine with a private directory, a trusted browser and a local SQLite filesystem. Keep the link out of shared logs. Stop the process to retire that link. The editor is intended for local use only. It is unsuitable for shared or public hosting. The host application must supply identity and access controls for any managed deployment.

## Feeding one case

The working code in examples/integrate.py is the shortest complete adapter. The following calls are conceptual boundaries in that program.

1. Call `Guard(db_path).register(case, owner, calendar, day, required=...)` once. Use stable opaque IDs. The case, owner, calendar, UTC day and set of required checks are immutable. A different obligation or owner requires reassessing the old case and pausing it before starting a new one. This release models one choice per case and one place per slot. Calendar plus day plus slot ID must uniquely identify the same opportunity across cases. No interval-overlap test can be inferred from an ID.
2. Call `feed` separately for catalog, witness and authority. The host must establish that each payload belongs to that exact case, authentic source and version before import. The catalog and witness provide the same normalized complete list at the same positive integer version. They must come from different observation routes in a pilot. A different string in the origin field cannot prove that. The two inventories in the demo intentionally use the same fixture.
3. Each slot has the fields id, label, start, travel, available, provider and work. Start counts UTC minutes after midnight on the case day. Travel is an integer in minutes. Available must be a Boolean. Start ranges from 0 to 1439. Travel ranges from 0 to 1440. Keep labels and IDs short, printable, unambiguous and stable. Use at most 1,000 slots. The editor displays in chronological order with ID as a tie breaker. Equal treatment here means the same controls, never a guarantee of equal attention.
4. The authority feed has its own increasing version, the catalog_version it covers, an enabled flag for the bound case and owner, and one matching grant per slot. Bind id, provider and work exactly. Reply is yes, no or pending. The optional checks object must contain exactly the names specified at registration. True passes, False excludes and None remains unresolved. A change of personal priority cannot reverse a failed joint check. An incomplete or malformed set of grants suspends the case. The operator is responsible for checking that the source has authority to grant each act and for collecting any required joint release.
5. All channels name an origin, the Unix second until which the feed is current, complete and records. Mark incomplete information with complete=False. Revoke using a higher authority version with enabled=False. Replace changed values under an increased version. An older positive version is ignored and logged. Divergent payloads under the same version block the channel until a newer one arrives. For material changes provide new matching catalog and witness versions and a new authority revision covering that catalog. Treat feed errors as a reason to stop the case and reconcile. An external change takes effect here only on receipt or expiry. Pause before a non-atomic upstream change. Keep the clock accurate.
6. The optional `observe(case, draft)` classifies a suggested slot ID as known, unknown or absent. It retains the category in the local log and discards the content. The user receives no preselection. A draft update cannot invalidate an owner's preview. For two reversed displays the separate `inspect_orders` function in judgment_guard.advisory reports order dependence or a tie. Send only the same underlying context reordered by stable IDs. Consistency cannot establish correctness.
7. In a trusted host, call `owner(case, authenticated_owner, message)`. The public editor accepts only an operation and its fields. It never accepts case, owner or grant claims from the browser. View requires only op=view. Every mutation must supply the epoch last displayed. One that is out of date is refused, with a single exception. A challenge takes effect from any screen while the case is open. Treat any rejected result as a failed command. Read the state again. A returned receipt may be an earlier effect.

## Owner operations

| Operation | Additional fields | Effect |
| --- | --- | --- |
| priority | priority of early, short or open | Set the first standard or begin a revision. No appointment selected |
| adopt or keep | None | Resolve a proposed revision without carrying a preview forward |
| preview | option ID in option | Compare the requested slot against all eligible slots. Worse on the active priority goes to review. Tied best is allowed |
| confirm | Current ticket | Reserve the precise preview once if still current. The default preview lasts at most five minutes |
| withdraw | None | Retire the current preview or revision |
| decline or defer | None | Stop before a receipt. Resume must be explicit |
| resume | None | Recheck facts and return to an unresolved decision |
| challenge | None | Withdraw any preview and pause for review, whatever epoch the screen shows. On a deferred or declined case the hold applies on resuming. After a booking the receipt stands. No external notification |
| resolve | None | Acknowledge a newer matched inventory and return to choosing. No automatic rebooking |

The owner's first stated priority and current priority apply only to this case. The act of entering them cannot establish their psychological origin. An initial priority that already reflects unseen advice can pass every check. An operator reviewing a challenge must investigate the missing fact and provide matching current records. A higher version alone cannot prove the correction is adequate. The case remains held until the owner reviews it.

## What happens on confirmation

An immediate SQLite transaction rechecks the current typed records, epoch, deadline, slot availability and pending preview, writes one local reservation and updates the case and event log. A competing reservation consumes the same calendar, day and slot ID. A newly occupied option reopens any affected comparison. No automatic alternative is attempted. The host may read `receipt(case)` after an uncertain response. A committed snapshot records the owner, selected slot, exact grant, priorities and supporting source revisions. Inspect the actual reservation as well as the event history.

If the service pauses after confirmation or a changed feed arrives, a review flag preserves the original reservation. Revocation does not undo it. There is no automatic cancellation or external dispatch. For a remote destination a separate integration would have to enforce recipient and action scope where the effect occurs, check for prior completion, deal with an unknown response, and reconcile cancellation and downstream obligations. A local ticket alone is insufficient.

## Trial and stop

Run the local package in a separate work area. Begin with fictional records. On an authorized host feed mirrored cases into a disposable database without destination permissions. Compare records with an ordinary direct editor. Include both owner alternatives, challenged sources and timeouts. Check false holds, abandoned decisions, workload, exclusions and completed effects separately. Decide in advance who may inspect disagreements and correct sources. No external trial was performed for this release.

For a single case use the operator console in another terminal. Replace the example case and file as appropriate.

    judgment-guard pause --db example-duty.sqlite --case visit
    judgment-guard inspect --db example-duty.sqlite --case visit
    judgment-guard unpause --db example-duty.sqlite --case visit

Stop the local server and all writers to suspend the entire pilot. Reconcile existing receipts before returning to a manual process. Never interpret an interrupted response as proof that nothing happened. A confirmed reservation can still exist. Unpausing grants no fresh ticket. For a material source defect also supersede the affected records before unpausing. Track unreviewed challenges locally because the application sends no messages.

The database, local terminal and inspection output can contain sensitive facts. Store only necessary identifiers and facts. Use private file permissions. The event table is an operational record in the same database, not independent evidence or a tamper-proof audit. It records operations and reasons without raw proposals. It does not retain every past version of an option. Keep evidence history in the authoritative system. The application has no automatic retention or deletion policy. Set that policy locally and account for backups. Use only fictional records until a responsible operator has provided appropriate protections.

## Objections across screens

A same-owner objection processed before a booking can stop the case even if the person used an older screen. The current preview is invalidated. A correction must be newer than the inventory known at the stop, and the owner must review it. If another objection arrives after corrected sources have landed, those sources can no longer resolve it. A repeated objection at the same version leaves the existing hold in place. An inactive case cannot be resumed by an objection.

An older decline or deferral can stop an active case. An older withdrawal clears the current preview for the same uncommitted case, even if it now shows a different appointment. This favors a fresh review over completing a contested booking. It may cause extra work. No old affirmative action can book or resolve a hold. Once a booking commits, a later objection cannot remove it. Use a separate authorized process to address that prior effect. Ordering is by local transaction, not by the time someone began composing an objection. The demo has no automatic routing to a reviewer.
