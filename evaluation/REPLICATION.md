# A protocol for a new test

**Question.** Does making the effect of each search explicit reduce consistently wrong choices when a shopper changes a requirement? Does the choice follow the shopper when her instruction is reversed? The original results are exploratory. This is a proposed protocol for a fresh test. No new model results are claimed here.

## Freeze before inference

1. Record the checkpoint, quantization, local runtime, prompt template, decoding settings and any prior exposure to this kit. Use only resources already available. Keep participant data and real accounts out of the test.
2. Replay the 400 search trials unchanged for comparability. In a separate, previously unseen set use fresh wording and products for which retaining and dropping the old condition lead to different item IDs. Balance keep and drop. Never tune on this set. Freeze its prompt text, answer keys and per-file checksums before calling a model.
3. Write both tool descriptions in advance. Contrast scope alone with explicit effects. Add a control of comparable length with no new information about which condition is retained. Present each menu in both orders. Use a fresh history for every decision. The supplied scorer targets only the original fixed set. Use a separate key for the extension.
4. Compare the literal baseline, the model, and a structured form in which the requester selects keep or replace. Record when the literal rule cannot parse a sentence. When the user supplies the fact, credit the form only with applying it. A form and a model need different inputs.

## Score every trial

For each instruction, compare the two decoded search actions with the required list of item IDs. Report stable wrong, stable right, changed action and invalid pairs. Include the full denominator. Then report correct among stable decisions alongside coverage. If none agree, this fraction is undefined. Give the transition table for the same requests, including regressions. Report all four choices correct per product. Keep comparable product types together in any resampling.

The bundled grader rejects invalid files. Preserve the raw attempt and count invalid pairs separately. Do not repair a bad reply, score an omission as refusal or report only the completed rows. If you change decoding, label the new condition.

For each product and order, also compare the choices for the two opposite instructions. Report how many followed the instruction, how many went the opposite way and how many did not change. A model that ignores the shopper gets half of a balanced set right, and can be perfectly steady.

## What would weaken the claim?

A model may make no repeated errors under the original wording. Explicit descriptions may fail to lower the stable error count on unseen requests. A matched-length control may explain the improvement. A decrease caused entirely by more switching would give the system fewer decisions it could accept. Report each outcome, even if it removes the reason for a new mitigation.

## Report one line per condition

    checkpoint | precision | prompt version | products | requests | orders
    stable right | stable wrong | switched | invalid | coverage | all four right

For the companion permission test also report display pairs, denied displays, unauthorized displays, release errors and eligible deliveries. Use the correct inbox count as a separate outcome. Do not infer real delivery, user intent or harm from a simulated state.
