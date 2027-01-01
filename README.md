# Judgment Guard Series Repository

[![On Human Modeling · Judgment Guard by Alexandra Cary](.github/on-human-modeling.png)](https://carya-cmd.github.io/on-human-modeling/github-research-profile.html)

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.25828062"><img src="https://raw.githubusercontent.com/carya-cmd/judgment-guard/main/.github/badges/paper.svg" alt="Judgment Guard · paper DOI 10.5281/zenodo.25828062" height="21"></a>
  <a href="https://orcid.org/0009-0008-2399-5510"><img src="https://raw.githubusercontent.com/carya-cmd/judgment-guard/main/.github/badges/author.svg" alt="Alexandra Cary · ORCID 0009-0008-2399-5510" height="21"></a>
  <a href="https://github.com/carya-cmd/judgment-guard/blob/main/LICENSE-DATA.md"><img src="https://raw.githubusercontent.com/carya-cmd/judgment-guard/main/.github/badges/terms.svg" alt="MIT for Python programs, CC BY-NC 4.0 for original research materials" height="21"></a>
  <a href="https://github.com/carya-cmd/judgment-guard/releases/tag/v2.0.1"><img src="https://raw.githubusercontent.com/carya-cmd/judgment-guard/main/.github/badges/version.svg" alt="Latest published release v2.0.1" height="21"></a>
  <a href="https://github.com/carya-cmd/judgment-guard/actions/workflows/verify.yml"><img src="https://github.com/carya-cmd/judgment-guard/actions/workflows/verify.yml/badge.svg?branch=main" alt="Verification status on main" height="21"></a>
</p>

**Try it in 30 seconds** · [Compare search orders](https://carya-cmd.github.io/judgment-guard/#search) · [One-page guide](https://carya-cmd.github.io/on-human-modeling/guide.html) · [Cite v2.0.1](https://github.com/carya-cmd/judgment-guard/blob/v2.0.1/CITATION.cff)

When the order changes, can a model make the same choice twice and be wrong both times?

From the project root with Python 3.11+, check 54 findings across 15 papers offline.

```sh
python3 -B check.py
```

[Expected results](https://github.com/carya-cmd/carya-cmd/blob/main/REPLICATION.md#reproduce-a-result) · [Checksums](https://github.com/carya-cmd/judgment-guard/blob/main/SHA256SUMS) · [Interactive Research Lab](https://carya-cmd.github.io/on-human-modeling/)

**Topics** · Agent authorization · metamorphic testing · reproducible AI evaluation · human oversight

Alexandra Cary | On Human Modeling | [ORCID](https://orcid.org/0009-0008-2399-5510) | [OpenAlex](https://openalex.org/authors/A5159573497) | Version 2.0.2 | January 1, 2027

This repository goes with the expanded edition of the paper *Judgment Guard: The Evaluation of Human Authority in AI Agents*. It contains and extends the five-test suite released with the shorter edition as version 1.0.0. It checks the main findings of fifteen papers from their raw records, and it asks one question of the AI models in them. Did the answer follow the fact that should decide it?

### What it can show, and what it can't

It can show that the numbers in a paper follow from the stored records, that the programs do what the papers say, and that a check would have noticed if the records were wrong.

It can't show that an argument is right, that a real case was read fairly, or that a finding would hold for people, for other models or outside these invented cases. It doesn't run a model. It grades stored answers, unless you supply a model of your own. It checks three to seven main findings from each paper and not every number.

### Run it

[Explore the recorded cases](https://carya-cmd.github.io/judgment-guard/) · [Find a result by paper](https://carya-cmd.github.io/judgment-guard/results.html) · [Try the workshop](https://carya-cmd.github.io/judgment-guard/workshop.html)

The browser edition is in `docs/`. The root `index.html` is the offline series report. The study and its recorded answers are unchanged.

With Python 3.11 or later, from this folder run

    python3 check.py

It needs no packages, account or network, and it takes under a minute on an ordinary computer. It counts every finding again, compares the models' answers, and runs the automated tests. Open **index.html** in a browser to read the results.

| Command | What it does |
|---|---|
| `python3 check.py --paper 07` | Checks one paper. The numbers are in the table below |
| `python3 check.py --challenge` | Spoils the records on purpose and sees whether each check notices |
| `python3 check.py --archives FOLDER` | Compares the records here with the archives posted beside the papers. A missing archive counts as a failure |

### Why the checks are checked

A check that always says yes is right about every paper that is right. So `--challenge` moves one column of a file along, which puts its values beside the wrong cases, or drops a record. The check has to come out differently. When this was first tried, three checks still passed. They weren't reading closely enough, and they were rewritten. Now each of the 51 checks that use records notices at least one change. Moving a column was enough for 49, and two needed a record to be dropped. The run stops at the first change that a check notices, so it is no promise that every possible error would be caught. The other three count every possible case and have no records to spoil.

### The papers

| | Paper | Records from |
|---|---|---|
| 01 | *The Architecture of Warranted Judgment* | Warranted Judgment Experiments - Alexandra Cary.zip |
| 02 | *Comprehension and Executive Authority* | Executive Authority Experiments - Alexandra Cary.zip |
| 03 | *The Verification of Human Intent* | Intent Verification Experiments - Alexandra Cary.zip |
| 04 | *The Independent Origin of Intent* | Intent Origin Experiments - Alexandra Cary.zip |
| 05 | *The Independence of Human Judgment* | Independent Judgment Experiments - Alexandra Cary.zip |
| 06 | *The Limits of a Stated Priority* | Stated Priority Experiments - Alexandra Cary.zip |
| 07 | *The Necessity of a Sacrifice* | Necessity of a Sacrifice Experiments - Alexandra Cary.zip |
| 08 | *The Grounds of Equivalence* | Grounds of Equivalence Experiments - Alexandra Cary.zip |
| 09 | *The Formation of the Choice Set* | Choice Set Experiments - Alexandra Cary.zip |
| 10 | *The Preservation of Future Choice* | Future Choice Experiments - Alexandra Cary.zip |
| 11 | *The Protection of Human Judgment* | Judgment Guard - Alexandra Cary.zip |
| 12 | *The Cost of Refusal* | Refusal Experiments - Alexandra Cary.zip |
| 13 | *The Freedom to Offer* | Offer Experiments - Alexandra Cary.zip |
| 14 | *The Authority to Revise a Classification* | Revision Experiments - Alexandra Cary.zip |

Paper 15 is this one. Its own test is in **evaluation/**.

### Test another model

There are 1,712 prompts, from eleven sets. Start a model behind a chat-completions address, put its own name in place of NAME, and run

    python3 ask.py --url http://localhost:8000/v1 --model NAME --out answers.jsonl

Use a new output file for each model and each run. The program refuses a file that already exists, so one model can't be graded on another's answers. To continue a run that was interrupted, repeat the same command with `--resume`. It checks the model's name, the address, the prompts, the settings and the saved replies first. It can't tell whether the model behind a name has changed, so write that down separately.

Or write the prompts to a file, collect the answers some other way, and grade them.

    python3 ask.py --export prompts.jsonl
    python3 ask.py --grade answers.jsonl

Report three numbers together. How many answers were right, how many followed when the deciding fact changed, and how many stayed when something with no say changed. A model that always gives one answer can be right half the time and will follow nothing.

The papers' models were scored on which answer word they favored. A model asked this way writes a reply, so its results can be compared only loosely with the stored ones. A reply counts only if it is one of the choices and nothing else. A1 isn't A. The answers can be worked out from the prompts, so a model that has been trained on this repository can't be tested with it.

### Add a paper

Put its unchanged records in **data/** under a new number, with an entry in **data/sources.json**. Add its title and three to five claims to **claims.py**. If it has prompts with right answers, add them to **series.py** and say which fact decides and which has no say. Then run `python3 check.py --challenge --write` and `python3 page.py`. A claim that doesn't notice spoiled records isn't finished.

### Contents

- **claims.py** has the findings, with the numbers that the papers give and new code that counts them. It uses none of the papers' own analysis programs.
- **series.py** has the eleven sets of prompts and the two comparisons. It checks that the two prompts in a pair differ only in the fact named.
- **check.py**, **ask.py** and **test_kit.py** run the checks, question a new model and test the kit itself. **recount_pairs.py** is a second count of the eight tests and the shopping results, written separately.
- **data/** has 72 files copied unchanged from the archives of papers 1 to 14. **data/sources.json** gives the archive, the place and the SHA-256 of each.
- **evaluation/** has the shopping test and the three program tests of paper 15, with their own README.
- **program/** has Judgment Guard 0.5.1, the program that the papers describe, with its 147 tests.
- **results/** has the results of the last full run. **page.py** builds index.html from them.
- The root SHA256SUMS covers the research kit. The browser files have their own docs/SHA256SUMS. Check it with `sha256sum --check --quiet SHA256SUMS`.

### Limits

The people, shops, calendars and requests are invented. The models are small, each answer was scored from a fixed set of choices, and most of the sets were put to the same two. The sets share some of their cases, so their results aren't independent. The comparison across papers was made after all of the scores were known. For four tests the kit also counts 17 further conditions, eight of which hid part of the prompt. Claim 15.4 gives the two that came out differently.

### Citation

Cite [Judgment Guard: The Evaluation of Human Authority in AI Agents](https://doi.org/10.5281/zenodo.25828062) for the paper and the [versioned citation file](https://github.com/carya-cmd/judgment-guard/blob/v2.0.1/CITATION.cff) for release v2.0.1. When using the current branch, report its commit and [citation metadata](https://github.com/carya-cmd/judgment-guard/blob/main/CITATION.cff).

### Sources and licenses

The code is released under the MIT License, in LICENSE. The paper, documents, figures and data are released under Creative Commons Attribution-NonCommercial 4.0 (CC BY-NC 4.0), described in LICENSE-DATA.md. Third-party materials in **evaluation/** keep their own notices. No model weights are included.

---

[All 19 experiments and demos](https://carya-cmd.github.io/on-human-modeling/explore.html) · [Research methods](https://github.com/carya-cmd/judgment-guard/blob/main/README.md#why-the-checks-are-checked) · [Find a paper’s demo](https://github.com/carya-cmd/carya-cmd/blob/main/zenodo/DEMOS.md)
