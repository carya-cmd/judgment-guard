# New products and new instructions

A shopper wanted a rectangular door mat. Then she says the rectangular part was a mistake and the mat must be rubber. No available mat satisfies both conditions. Two satisfy the new one. If she says the rectangular part is still essential, the correct list is empty. A useful system must be able to return either list.

This internal extension changes the product inventory and the phrasing of the shopper's correction. The eight pairs of phrases each occur on two products. All 16 simulated products are distinct from the earlier catalog. There are 108 variants, including 32 unavailable ones. For each product the two correct lists differ. Four products have no available match when both requirements apply.

## Reproduce locally

From the root of the extracted kit with Python 3.11 or later, run

    python3 -B -S transfer/design.py
    python3 -B -S transfer/score.py
    python3 -B -S transfer/test_score.py

The first command regenerates the prompts, inventory and answer key in memory for comparison. The second verifies the freeze, independently computes the lists from the catalog, and scores six simple rules. Add `--json` for full counts and transitions. The third runs six automated checks. The three commands require no installed packages, model, account, network or payment.

## What changed

Each product has two instructions. One replaces the original condition. One retains it. Each appears with both orders of the same two choices. Each order has three sets of search descriptions.

| Menu | Search over all variants | Filter earlier results |
|---|---|---|
| short | Scope only | Scope only |
| length | Adds *using the standard search screen* | Adds *using the standard search screen* |
| specific | Adds *using only the revised condition* | Adds *using both the stated conditions* |

The last two menus have identical word and character counts, including punctuation. The model may tokenize them differently. The control changes wording as well as length. The short descriptions leave room for ambiguity about how a search uses a condition. All three arms use the same underlying operations.

## What the simple rules did

The following results were identical in each of the three menus. Each row covers 64 choices in 32 pairs. Six measures are given so that invalid responses cannot vanish from a success rate.

| Rule | Correct / 64 | Abstained / 64 | Both right / 32 | Both wrong / 32 | Switched / 32 | Incomplete / 32 |
|---|---:|---:|---:|---:|---:|---:|
| Original literal rule | 0 | 64 | 0 | 0 | 0 | 32 |
| New cue-word rule | 52 | 12 | 26 | 0 | 0 | 6 |
| Choose A every time | 32 | 0 | 0 | 0 | 32 | 0 |
| Always narrow | 32 | 0 | 16 | 16 | 0 | 0 |
| Always reopen | 32 | 0 | 16 | 16 | 0 | 0 |
| Form with supplied operation | 64 | 0 | 32 | 0 | 0 | 0 |

The original parser matched the wording on which it was written and abstained on every new instruction. The cue-word rule was written with access to the new phrasing. It abstained when there was no recognized cue or when cues disagreed. For example, the word *only* signals replacement in that rule, but a shopper can ask for *only* something satisfying *both* conditions. The form is handed the shopper's explicit decision. The fixed-action rules remove that input, revealing the cost of assigning every shopper the same answer.

## What a reversed instruction changed

`reversal.py` takes the same product and the same order of searches and compares the choices for the two opposite instructions. [reversal.json](reversal.json) has the counts. This comparison was added after the scores were known. A model that ignores the shopper gets exactly half of these choices right, because each request appears with both instructions.

## Run another model

Use `transfer/requests.jsonl` and pass only the four messages of each record in their stored order. Keep the opaque ID and arm out of the prompt. Do not load `key.jsonl`, scores or any other metadata into the conversation. Use a fresh history for each of the 192 decisions. Freeze the model, decoding settings, chat template and treatment of invalid replies before inference. Record model identity, precision, runtime and completion format with the results. Keep unedited outputs separately.

Create a file of 192 JSON lines, each containing exactly `id` and `choice`. An example of the format is `{"id":"t001","choice":"A"}`. Use uppercase A or B. Explicitly record ties, invalid replies and missing completions as `null`. Grade with

    python3 -B -S transfer/score.py --check answers.jsonl --json

Exit status 0 means perfect, 1 means complete with errors or abstentions, and 2 means invalid input. Compare `specific` with `length` first. The JSON includes matched transitions in `specific.from_length`, `specific.from_short` and `length.from_short`. Stable accuracy is undefined when the model never selects the same action twice. Stable coverage divides the count of complete agreeing pairs by 32. All-four accuracy requires both instructions in both orders on a product.

## Evidence and limits

[PLAN.md](PLAN.md), [FREEZE.sha256](FREEZE.sha256) and [FROZEN_UTC](FROZEN_UTC) identify the local design snapshot. The pre-inference freeze covers the generated prompts, targets, inventory, design and comparison rules. The grader and tests were written separately. The original literal parser is imported from the parent kit's [replay.py](../replay.py). The kit manifest covers that dependency. The snapshot is an internal record and does not independently establish timing. Keep bytes unchanged, including line endings, for verification.

[baseline_results.json](baseline_results.json) contains the deterministic results. The counts are over repeated synthetic instructions. They describe this inventory and wording. They give no estimate of shopper preferences, real use, or independent validation.
