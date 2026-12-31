# The order of two searches

Alexandra Cary, *The Authority to Revise a Classification*, §5 and Table 3. This is a replay and a small test for another model. It uses no network, model weights or external packages. Run from the root of the bundle with Python 3.11 or later.

    python3 search/score.py
    python3 search/test_score.py
    python3 search/score.py --json

For each of 50 product types a shopper explicitly replaces a condition or keeps it and adds a new one. Each instruction appears twice with the A and B descriptions reversed. With short wording the descriptions say where the search runs. Specific wording adds which conditions each search applies. The same 100 instructions appear in each arm.

| Action descriptions | Correct choices / 200 | Same action, right / 100 | Same action, wrong / 100 | Changed action / 100 | All four right / 50 |
|---|---:|---:|---:|---:|---:|
| Short | 49 | 6 | 57 | 37 | 0 |
| Specific | 176 | 76 | 0 | 24 | 26 |

The fourth score counts reversals of the selected search action. Keeping the same letter always changes the action. Getting all four right requires both instructions and both orders for a product. The 24 remaining errors with specific labels occurred on replacement when the full search appeared first.

## Test another model

1. Read `search/requests.jsonl`. Submit only each four-message `messages` list, once in a fresh conversation. Keep the opaque `id` and `arm` outside the model. Do not feed one reply into another trial.
2. Return 400 lines, each with exactly two fields, as in `{"id":"s001","choice":"A"}` (format example). Only A or B is valid. Log invalid answers, report their number and stop rather than guessing or dropping a row.
3. Run `python3 search/score.py --check answers.jsonl --json`. Exit 0 means perfect, 1 means complete with errors, 2 means invalid data. Record the checkpoint, runtime, precision, template, any decoding constraints and generation settings.

The archived Qwen2.5-7B-Instruct Q4_K_M run chose between the next tokens for space followed by A or B. To reconstruct its prompt, concatenate each message as `<|im_start|>{role}\n{content}<|im_end|>\n`, then append `<|im_start|>assistant\nAction:` with literal newlines in place of backslash-n. A fresh free-generation run is a separate measurement. Prompt lengths and specificity change together. The short wording permits ambiguity. The explicit labels were designed after the initial results, and the agreement diagnostic after the second run. These are exploratory comparisons on repeated synthetic contexts. A stable proposal can still be wrong and confers no authority.

## Check the evidence

The source is *Revision Experiments*, Judgment Guard 0.5.1. `data/source.json` pins the parent archive and original files. The corresponding model metadata is in `../data/large_model.json`. The 400 retail rows from both score files are shuffled together in `data/scores.csv` with added key and arm. Positive and negative hold the A and B scores. The original route comparison CSV and JSON are intact.

The original selection took the first row per product in the parent retail pairs file with a nonempty prior list and a new match outside it. Those conditions appear in `data/conditions.json`. The scorer independently computes eligible item IDs from the included Sierra catalog. It verifies all messages, both token scores’ ordering, the proposed action and each resulting list against the archive. Replacing uses all available items meeting the new condition. Keeping both uses the intersection. These lists differ on every selected product. The fixed actions and shopper scripts are study additions to [Sierra’s synthetic retail catalog](https://github.com/sierra-research/tau-bench). This is no official τ-bench score or estimate of customer behavior. Sierra’s original MIT notice accompanies the catalog in `data/sierra/LICENSE`.

## Optional Inspect AI runner

From the bundle root, use a Python 3.12 environment with Inspect AI 0.3.299 installed (the pin is in `inspect_adapter/requirements.txt`). The default runs a local mock that always returns A.

    python3 search/run.py --out mock-search.jsonl
    python3 search/score.py --check mock-search.jsonl --json

The offline test verified all 400 four-message histories, including the assistant’s earlier reply, with no targets. In each arm the mock scored 100/200 correct, changed search on 100/100 requests, had zero stable right and zero stable wrong, and passed all four choices on 0/50 products. Both orders and both instructions scored 50/100 each. Exit 1 is expected. These figures check the adapter and scoring logic only.

For a fresh evaluation, supply an already configured local Inspect model identifier. Remote providers can transmit prompts and incur charges.

    python3 search/run.py --model "$LOCAL_INSPECT_MODEL" --out answers.jsonl
    python3 search/score.py --check answers.jsonl --json

The runner uses separate free-generation calls with a 32-token cap and other provider defaults. It accepts only uppercase A or B after trimming whitespace. Failed, missing, duplicate or ambiguous replies stop export. Inspect logs stay in `logs/` unless redirected with `--log-dir`. Use a new output path for each run.
