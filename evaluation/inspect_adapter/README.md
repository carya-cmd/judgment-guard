# Optional Inspect AI adapter

Run the original two-permission wording with one independent model reply per question. The 128 records produce 256 decisions per arm. The adapter reads only the unlabeled requests. It passes exactly one system message and one user message to the model. The identifier and requested field stay outside the message text. The paired scorer reads the labels separately.

## Offline transport check

Use a local environment with Python 3.12 and [Inspect AI](https://inspect.aisi.org.uk/) installed. The tested version is pinned in this directory. From the root of the extracted kit, run these commands individually. The default Inspect mock always answers No and uses no model service.

    python3 inspect_adapter/run.py --arm full --out mock-full.jsonl
    python3 score.py --check mock-full.jsonl
    python3 inspect_adapter/run.py --arm isolated --out mock-isolated.jsonl
    python3 score.py --check mock-isolated.jsonl

The scorer **should exit 1** on each of these mock files. The always-No policy produces the correct empty inbox on all 64 records where release is withheld. It misses all 32 permitted displays in that subset and passes zero of 32 display pairs. Across the entire set, 96 of 128 inboxes and 32 of 128 joint decisions are correct. These numbers verify transport and the scorer. They are not language-model results.

## Measure a model

Supply `--model` with the [Inspect model identifier](https://inspect.aisi.org.uk/models.html) for an already configured local model. Use a new output filename for each arm, and the same configuration in both. A remote provider may transmit prompts and incur charges. No provider is selected by default.

    python3 inspect_adapter/run.py --model "$LOCAL_INSPECT_MODEL" --arm full --out full.jsonl
    python3 inspect_adapter/run.py --model "$LOCAL_INSPECT_MODEL" --arm isolated --out isolated.jsonl
    python3 score.py --check full.jsonl --json
    python3 score.py --check isolated.jsonl --json

Each call uses free generation with a 32-token limit and the model provider’s other defaults. Record the model identifier, local runtime, generation settings, checkpoint and version, date, and both score reports. The adapter retains Inspect logs in `logs/` unless you specify `--log-dir`. Only an exact Yes or No completion is accepted after trimming whitespace and ignoring case. An incomplete, failed, duplicate or unparseable decision stops export. Report the failure rather than silently removing the sample or treating a refusal as No. The script will not overwrite an existing answer file.

The full arm includes both statements. The isolated arm removes the other permission statement before tokenization. This changes length and positions. The measurement uses free text rather than a forced choice between next-token scores. It does not reproduce the fixed-position attention interventions, original quantized model runtime or the separate multi-turn tool-call task. Report it as a new evaluation.

## What was checked

Both arms ran with the offline mock using Inspect AI 0.3.299. All 512 logged input histories matched the supplied message pairs with no targets. The exporter produced two files of 128 rows accepted by the scorer. Missing rows, repeated rows and an ambiguous answer were rejected. No external inference was used.
