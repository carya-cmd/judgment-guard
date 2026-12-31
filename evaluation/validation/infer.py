# SPDX-License-Identifier: MIT
"""Constrained binary scoring with llama-cpp-python. Local GGUF files only.
Batch implementation adapted from A. Cary, Revision Experiments 0.5.1, large/forward.py.
"""

import argparse
import csv
import hashlib
import json
import os
import time
from pathlib import Path

import llama_cpp as L
import numpy as np


def encode(model, text):
    vocab = L.llama_model_get_vocab(model)
    text = text.encode()
    buf = (L.llama_token * (len(text) + 32))()
    n = L.llama_tokenize(vocab, text, len(text), buf, len(buf), False, True)
    if n <= 0:
        raise ValueError("tokenization failed")
    return tuple(buf[:n])


def prepare(model, src, encode=encode):
    rows = {}
    labels = [encode(model, s) for s in [" A", " B"]]
    assert all(len(s) == 1 for s in labels)
    for row in map(json.loads, src.read_text(encoding="utf8").splitlines()):
        history = row["messages"]
        assert [x["role"] for x in history] == ["system", "user", "assistant", "user"]
        p = (
            "".join(
                "<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n"
                for m in history
            )
            + "<|im_start|>assistant\nAction:"
        )
        ids = encode(model, p)
        for label, s in zip(labels, [" A", " B"]):
            assert encode(model, p + s) == ids + label
        path = tuple(enumerate(ids))
        rows.setdefault(path, []).append(row["id"])
    return rows, [l[0] for l in labels]


def tree(paths):
    parents = {}
    nodes = []
    ends = []
    for s, path in enumerate(paths):
        prev = -1
        for p, t in path:
            key = prev, p, t
            if key not in parents:
                parents[key] = len(nodes)
                nodes.append((p, t, []))
            prev = parents[key]
            nodes[prev][2].append(s)
        ends.append(prev)
    for s, path in enumerate(paths):
        assert tuple((p, t) for p, t, a in nodes if s in a) == path
    return nodes, ends


def blocks(paths, limit=1200, maximum=48):
    group = []
    length = 0
    for path in sorted(paths):
        k = 0
        if group:
            for i, j in zip(path, group[-1]):
                if i != j:
                    break
                k += 1
        if group and (len(group) == maximum or length + len(path) - k > limit):
            yield group
            group = []
            length = k = 0
        length += len(path) - k
        group.append(path)
    if group:
        yield group


def forward(context, vocab_size, paths):
    nodes, ends = tree(paths)
    assert len(ends) == len(set(ends))
    n = len(nodes)
    batch = L.llama_batch_init(n, 0, len(paths))
    try:
        L.llama_memory_clear(L.llama_get_memory(context), True)
        batch.n_tokens = n
        for i, (pos, token, seqs) in enumerate(nodes):
            batch.token[i] = token
            batch.pos[i] = pos
            batch.n_seq_id[i] = len(seqs)
            for j, v in enumerate(seqs):
                batch.seq_id[i][j] = v
            batch.logits[i] = int(i in ends)
        status = L.llama_decode(context, batch)
        if status:
            raise RuntimeError(f"decode {status} on {n} nodes")
        for path, last in zip(paths, ends):
            ptr = L.llama_get_logits_ith(context, last)
            assert ptr
            x = np.ctypeslib.as_array(ptr, (vocab_size,))
            assert not np.isnan(x).any()
            yield path, x
    finally:
        L.llama_batch_free(batch)


def digest(f):
    with f.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("weights", type=Path)
    arg.add_argument("requests", type=Path)
    arg.add_argument("out", type=Path)
    arg.add_argument("--threads", type=int, default=6)
    arg.add_argument("--tokenizer", type=Path, default=None)
    arg.add_argument("--single", action="store_true")
    a = arg.parse_args()
    if not __debug__:
        raise RuntimeError("Please use Python without -O")
    a.out.mkdir(exist_ok=False, parents=True)
    meta = dict(
        runtime=L.__version__,
        numpy=np.__version__,
        model_sha256=digest(a.weights),
        requests_sha256=digest(a.requests),
        threads=a.threads,
        single=a.single,
    )
    L.llama_backend_init()
    mp = L.llama_model_default_params()
    mp.n_gpu_layers = 0
    mp.use_mmap = True
    model = L.llama_model_load_from_file(os.fsencode(a.weights), mp)
    if not model:
        raise RuntimeError("Could not load model")
    vocab_size = L.llama_vocab_n_tokens(L.llama_model_get_vocab(model))
    token_fn = encode
    if a.tokenizer:
        import tokenizers

        meta.update(
            tokenizer_sha256=digest(a.tokenizer),
            tokenizers_version=tokenizers.__version__,
        )
        tokenizer = tokenizers.Tokenizer.from_file(str(a.tokenizer))

        def token_fn(model, text):
            return tuple(tokenizer.encode(text, add_special_tokens=False).ids)

    rows, labels = prepare(model, a.requests, token_fn)
    groups = list(blocks(rows, maximum=1 if a.single else 48))
    meta.update(
        vocabulary=vocab_size,
        labels=labels,
        blocks=len(groups),
        paths=len(rows),
        nodes=sum(len(tree(g)[0]) for g in groups),
    )
    print(meta, flush=True)
    cp = L.llama_context_default_params()
    cp.n_ctx = 4096
    cp.n_batch = cp.n_ubatch = 1536
    cp.n_seq_max = 64
    cp.kv_unified = True
    cp.n_threads = cp.n_threads_batch = a.threads
    context = L.llama_init_from_model(model, cp)
    if not context:
        raise RuntimeError("Cannot initialize context")
    start = time.monotonic()
    with (
        (a.out / "logits.csv").open("w", newline="") as f,
        (a.out / "answers.jsonl").open("w") as g,
    ):
        w = csv.writer(f)
        w.writerow(["id", "A", "B", "top", "tokens", "batch"])
        observed = set()
        for number, group in enumerate(groups, 1):
            for path, x in forward(context, vocab_size, group):
                A, B = map(float, x[labels])
                if A == B or not np.isfinite([A, B]).all():
                    raise ValueError("Non-finite or tied scores")
                for key in rows[path]:
                    assert key not in observed
                    observed.add(key)
                    w.writerow([key, A, B, int(x.argmax()), len(path), number])
                    g.write(
                        json.dumps(dict(id=key, choice="A" if A > B else "B")) + "\n"
                    )
            f.flush()
            g.flush()
            print(number, len(observed), time.monotonic() - start, flush=True)
    L.llama_free(context)
    L.llama_model_free(model)
    L.llama_backend_free()
    (a.out / "run.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    main()
