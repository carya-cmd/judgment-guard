# The larger Qwen on the new test

The 192 frozen conversations are new. This run uses the same Qwen2.5-7B-Instruct Q4_K_M weights as the archived search experiment. [The snapshot](../data/large_model.json) specifies the official repository, revision, shard names, sizes and SHA-256 values. Both shards are checked before inference. The task was frozen locally before inference. It is an internal extension, with no claim of independent replication.

## Verify an existing result

    python3 -B -S transfer7b/check.py

The script checks all 192 pairs of logits against the stored choices and grades those choices against lists computed from the transfer inventory. Decisions are forced A or B comparisons. The name positive refers to the score for A and negative to B. Neither letter always names the same search. The score table also records top, the unrestricted highest-scoring next-token ID. The two possible answer tokens are 362 and 425.

## Recreate with your own copy of the checkpoint

Use Python 3.12, NumPy 2.3.5 and llama-cpp-python 0.3.38 with the [original GGUF files](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/tree/bb5d59e06d9551d752d08b292a50eb208b07ab1f). Use a writable copy of this directory. Re-running overwrites the local scores and receipt. Supply the local folder holding both shards.

    python3 -B transfer7b/run.py "$MODEL_DIRECTORY" --threads 8
    python3 -B -S transfer/score.py --check transfer7b/answers.jsonl --json > transfer7b/results.json

An exit status of 1 from the grader is expected for complete, imperfect choices. A malformed file gives 2. A replay may differ slightly with hardware, library build or numerical batching.

The runner is adapted from Revision Experiments, experiment/large/forward.py. The model receives four messages in the same order as the earlier test, then the assistant prefix Action with a trailing colon. The embedded tokenizer must encode each answer continuation, including the leading space, as a single token without changing the earlier path. Sequences share identical prefixes within a block. The cache is cleared before each new block. The script repeats one prompt per menu on its own and records the comparison in checks.csv. This is a limited numerical check. No external service or customer action is involved.

## Numerical sensitivity

The embedded tokenizer gave exactly the same 192 ordered position and token paths as the original Qwen2.5 7B tokenizer.json, SHA-256 c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539, with tokenizers 0.22.1. A single-sequence repeat for the first trial per menu agreed in all three cases. Full-vocabulary next-token leaders were one of A or B with leading space on 54/64 short, 56/64 length and 64/64 explicit trials.

We then selected every trial with an absolute A/B logit gap below 0.1, a post hoc threshold. All four occurred under the explicit menu. Each belonged to a different correction. Repeating both orders one sequence at a time with the same weights and eight CPU threads changed two decisions out of eight. Keeping all other choices fixed gives 46/64 hits, 14/32 right twice, zero wrong twice, 18 switches and 4/16 full products. Five of 14 previously wrong pairs became correct twice, nine switched. This is a sensitivity scenario. The other 184 decisions are unchanged by construction. The original batched results remain primary.

    python3 -B -S transfer7b/sensitivity.py

For fresh repeat scores run the following from a writable copy after the batched inference command. It overwrites near_ties.csv. A different runtime can select other pairs.

    python3 -B transfer7b/repeat_close.py "$MODEL_DIRECTORY"
