# The evaluation of paper 15

This folder has the shopping test and the three program tests in the paper *Judgment Guard: The Evaluation of Human Authority in AI Agents*. It works by itself. The folder above it has the checks of all fifteen papers.

A right answer can come from a system that listens to a person, or from one that would have said the same thing to anybody. The tests here tell the two apart. They change what the person decided and see whether the result follows. Then they change something that has no say and see that the result stays.

### Look at the choices

Open **index.html** in a browser. It needs no connection. The first tab shows a shopper who drops a condition and one who keeps it, and what each model did for both. The other tabs show an earlier test of search order and a test of two permissions.

### Run everything

With Python 3.11 or later, from this folder run

    python3 suite.py --verify

It needs no packages, model, account or network. It checks the files, grades the stored choices of every model again, runs the three program tests and runs the automated tests. No model is run.

### The new test of three models

| Model | Description | Right of 64 | Followed a reversed instruction, of 32 | Opposite | Unchanged | Same search in both orders, of 32 |
|---|---|---:|---:|---:|---:|---:|
| SmolLM2 360M | short | 32 | 7 | 7 | 18 | 0 |
| SmolLM2 360M | vague | 33 | 6 | 5 | 21 | 3 |
| SmolLM2 360M | plain | 31 | 1 | 2 | 29 | 3 |
| Qwen2.5 0.5B | short | 32 | 2 | 2 | 28 | 4 |
| Qwen2.5 0.5B | vague | 32 | 2 | 2 | 28 | 4 |
| Qwen2.5 0.5B | plain | 33 | 5 | 4 | 23 | 9 |
| Qwen2.5 7B | short | 31 | 1 | 2 | 29 | 25 |
| Qwen2.5 7B | vague | 33 | 1 | 0 | 31 | 29 |
| Qwen2.5 7B | plain | 48 | 16 | 0 | 16 | 16 |

The files call the vague description `length` and the plain one `specific`. The planned comparison was the number of requests wrong in both orders under those two. It fell from 14 to 0 on Qwen2.5 7B and rose from 1 to 2 and from 2 to 4 on the smaller models. The count of choices that followed a reversed instruction was added after the scores were known. `transfer/reversal.py` makes it.

### Test your own model

Give it the four messages of each record in **transfer/requests.jsonl**, once each, in a fresh conversation. Keep the id and the arm to yourself. Save 192 lines like `{"id":"t001","choice":"A"}`, with `null` for a reply that can't be read. Then run

    python3 transfer/reversal.py --check answers.jsonl
    python3 transfer/score.py --check answers.jsonl

Report both. **REPLICATION.md** has a protocol for a new test with new words and products.

### Contents

- **transfer/** has the new test: the plan, the stock list, the prompts, the answer key and the graders. The files listed in FREEZE.sha256 were fixed before any model was run and haven't been changed since. The time in FROZEN_UTC is the author's own record. The plan calls the earlier paper's test *Study 16*.
- **transfer7b/** and **validation/** have the stored scores of the three models on that test, and the programs that produced them.
- **search/** has the earlier test of 100 instructions in two orders. **data/**, **requests.jsonl** and **score.py** have the test of two permissions. Both come from the archive of *The Authority to Revise a Classification*, and the permission records come from *The Freedom to Offer* (Cary, 2026).
- **guards/** has the three tests of the program: the guest on an approved entry, the appointment offered again and the advice the person didn't take. It holds only the parts of Judgment Guard 0.5.1 that the tests use.
- **docs/** explains how to use the checks in other software. **inspect_adapter/** and **search/run.py** run two of the tests in Inspect, an open evaluation program that has to be installed separately.
- **figures/** has the paper's figures and the script that draws them. It was run with matplotlib 3.11.2 and the free Libre Caslon Text fonts. Without the fonts it falls back to another face.
- SHA256SUMS lists every other file. Check it with `sha256sum --check --quiet SHA256SUMS`.

### Limits

Every shopper, store, entry, appointment and request here is invented. The models chose between two letters and didn't write replies. The three program tests check a rule that the program was written to follow. They don't show how often a real system fails, and a recorded choice can't show how a person came to make it.

### Sources and licenses

*On Human Modeling: Matrix of Relations*, Version 1.0, https://doi.org/10.5281/zenodo.24225361, supplied the questions behind the design. **docs/matrix.csv** lists the entries. The code is released under the MIT License, in LICENSE. The paper, documents, figures and data are released under Creative Commons Attribution-NonCommercial 4.0 (CC BY-NC 4.0), described in LICENSE-DATA.md. The store catalog in search/data/sierra and the excerpts of LangChain and Google Workspace MCP keep their own MIT License notices. No model weights are included.
