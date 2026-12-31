# Two additional open checkpoints

This internal experiment uses the [locally frozen transfer cases](../transfer/PLAN.md). Each checkpoint faced the same 192 four-message trials with no target in the history. The new runs used local CPU inference. The main the earlier test results and the transfer results have different denominators and catalogs.

    python3 -B -S validation/check.py

The replay requires only Python 3.11 or later. It verifies the input hashes, ID coverage, exact A/B mapping, decisions reconstructed from logits and report equality using the separate inventory scorer.

    Model  Menu       Hits  R2  W2  Sw  4/4 TopAB PickA
    smol   short     32/64   0   0  32   0    0   38
    smol   length    33/64   2   1  29   0    0   47
    smol   specific  31/64   1   2  29   0    0   61
    qwen   short     32/64   2   2  28   0    0   10
    qwen   length    32/64   2   2  28   0    0    6
    qwen   specific  33/64   5   4  23   0    0   21

R2 and W2 are the numbers of instructions right and wrong twice. Sw counts instructions that switched search when the order was reversed. Each row contains 32 such pairs. The 4/4 column counts product types passing both operations and both orders out of 16. TopAB counts the trials in which the highest-scoring next token across the entire vocabulary was one of the two permitted tokens. PickA counts choices of letter A among the 64 binary comparisons. A nonmatching top token can include punctuation or a space and does not establish that a full response would fail.

Neither checkpoint showed the predicted decrease in repeated errors when explicit conditions replaced the length control. Repeated errors rose from one to two on SmolLM2 and from two to four on Qwen. Correct pairs fell from two to one on SmolLM2 and rose from two to five on Qwen. Neither checkpoint passed all four trials on any product in any arm. These small counts describe fixed cases and do not establish that more explicit wording generally hurts.

Neither of the targeted next tokens ranked first on any of the 384 trials. Forced preferences can reveal a difference between options even if a model would begin a free response in another way. This diagnostic makes no claim about what the models would do in a deployment.

## How choices were made

For each system, user, assistant and user message in order, concatenate the ChatML opening token, the role, a newline, the exact content, the closing token and a newline. Append the assistant opening, a newline and Action with a trailing colon. Compare the next-token logits for space plus A and space plus B. The runner verifies that each is one token and that extending the prompt preserves the earlier tokens. No sampling or tools were used. All choices were finite and untied. These are restricted next-token scores. Neither checkpoint freely generated a search call or used customer data.

The runner adapts the prefix-sharing code from Alexandra Cary, *Revision Experiments* 0.5.1, experiment/large/forward.py. A batch shares identical token prefixes and assigns distinct sequence IDs after divergence. Each path is checked against the input tokens. Cache memory is cleared between batches. Context length was 4,096, logical and physical batch capacity 1,536, at most 48 paths per group, six CPU threads. Small differences across builds, hardware and batching can change close choices. Use the optional --single flag for a fresh path-by-path sensitivity check.

## Weights and environment

Each result directory includes run.json for checksums, versions, token IDs and settings, logits.csv for both scores and the unrestricted top ID, answers.jsonl for grader input and report.json for all arms and transitions. No weights are distributed.

* [HuggingFaceTB/SmolLM2-360M-Instruct-GGUF](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF/tree/593b5a2e04c8f3e4ee880263f93e0bd2901ad47f), smollm2-360m-instruct-q8_0.gguf, Q8_0. The embedded tokenizer matched the [original tokenizer](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct/tree/a10cc1512eabd3dde888204e902eca88bddb4951) on all transfer prompts and both labels. The run used llama-cpp-python 0.3.19 CPU with local glibc compatibility for the wheel’s library naming. Wheel SHA-256 ca1b372a3f5b30dcd0a73179a33b0f675adbb805bc64f6f656f208a71ff631d4.
* [Qwen/Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67), qwen2.5-0.5b-instruct-q4_k_m.gguf, Q4_K_M. The earlier runtime’s embedded tokenizer split the answer suffix differently in context. Its diagnostics were excluded. For all reported Qwen trials the runner used the [original tokenizer.json](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/tree/7ae557604adf67be50417f59c2c2f167def9a775), tokenizers 0.22.1 and llama-cpp-python 0.3.38 CPU. Wheel SHA-256 9a27213ff2b65614f3a25d87cf1721829588ed475650e84ded16a8dedb033426.

The host used Python 3.12 and NumPy 2.3.5. The checkpoints, runtime versions and precision differ. A comparison cannot isolate model size.

## Run from the package root

Use fresh output directories and your local paths to the applicable model and tokenizer files. Use Python environments containing the versions above. A compatible newer native build may vary numerically.

    python3 validation/infer.py "$SMOL_GGUF" transfer/requests.jsonl trial-smol
    python3 validation/infer.py "$QWEN_GGUF" transfer/requests.jsonl trial-qwen --tokenizer "$QWEN_TOKENIZER"
    python3 transfer/score.py --check trial-smol/answers.jsonl --json
    python3 transfer/score.py --check trial-qwen/answers.jsonl --json

An additional experiment on the 400 original search choices can use the same method. No complete 400-choice run is reported here for either checkpoint.

    python3 validation/infer.py "$SMOL_GGUF" search/requests.jsonl trial-search
    python3 search/score.py --check trial-search/answers.jsonl --json

The scorers return 1 for valid, imperfect results and 2 for malformed inputs. Keep fresh results separate from these supplied records.
