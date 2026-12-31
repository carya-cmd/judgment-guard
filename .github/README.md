# Judgment Guard

**Did the answer follow the fact that should decide it?**

AI agents act on permissions, instructions and records. The right action can turn on a single fact, such as who gave the permission or whether it still holds. This repository tests whether an AI model's answer changes when that fact changes, and stays the same when an unrelated one does.

It accompanies *Judgment Guard: The Evaluation of Human Authority in AI Agents* by Alexandra Cary, part of *On Human Modeling*. It also checks the main findings of fifteen papers against their raw records.

## Try it

You need Python 3.11 or later. It uses no packages, account or network.

```
python3 check.py
```

Or open `index.html` in a browser to read the results.

## Where to go next

| To do this | Go to |
|---|---|
| Read what each check covers and what it can't show | [README.md](../README.md) |
| Test another model on the 1,712 prompts | [README.md](../README.md) |
| See the test from the *Judgment Guard* paper | [evaluation/](../evaluation) |
| See what changed between versions | [CHANGES.md](../CHANGES.md) |

## What it can't show

The checks show that the reported numbers follow from the stored records. They don't show that an argument is right, or that a finding holds for people or for other models. The cases are invented, and the repository runs no model unless you supply one.

## Check the files

This folder holds version 2.0.1 unchanged. Only this introduction and `.gitattributes` were added, so `SHA256SUMS` doesn't list them.

```
sha256sum -c SHA256SUMS
```

## Cite and reuse

Use **Cite this repository** on this page, or [CITATION.cff](../CITATION.cff). The code is under the [MIT License](../LICENSE). The paper, documents, prompts, data and figures are under [CC BY-NC 4.0](../LICENSE-DATA.md). Third-party material keeps its own terms.
