"""Isolated CPU microbenchmark of prefill and decoding, independent of retrieval."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

PROMPT = (
    "<|im_start|>system\nAnswer only from the source. Cite [S1]. /no_think<|im_end|>\n"
    "<|im_start|>user\n[S1] The east workshop inspects conveyor CV-81 on 18 June 2026. "
    "The inspection record is kept in cabinet C2. When is the inspection and where is "
    "the record kept?<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gguf", type=Path)
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("Provide at least one repetition")
    started = perf_counter()
    from llama_cpp import Llama

    imported = perf_counter()
    model = Llama(
        model_path=str(args.gguf),
        n_threads=4,
        n_threads_batch=4,
        n_ctx=4096,
        n_gpu_layers=0,
        seed=42,
        verbose=False,
    )
    loaded = perf_counter()
    rows = []
    for _ in range(args.repetitions):
        model.reset()
        start = perf_counter()
        tokens = model.tokenize(PROMPT.encode(), special=True, add_bos=False)
        tokenized = perf_counter()
        model.eval(tokens)
        evaluated = perf_counter()
        token = model.sample(temp=0)
        first = perf_counter()
        count = 0
        for _ in range(15):
            if token == model.token_eos():
                break
            model.eval([token])
            token = model.sample(temp=0)
            count += 1
        end = perf_counter()
        rows.append(
            dict(
                prompt_tokens=len(tokens),
                decode_tokens=count,
                prefill_ms=(evaluated - tokenized) * 1000,
                ttft_ms=(first - start) * 1000,
                tokens_per_second=count / (end - first),
            )
        )
    from scripts.profile_metrics import _rss_mb, _summarize

    peak = _rss_mb()
    model.close()

    with args.gguf.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    print(
        json.dumps(
            dict(
                experiment="decode-v1",
                cpu=platform.processor(),
                llama_cpp=version("llama-cpp-python"),
                model=args.gguf.name,
                sha256=digest,
                import_ms=(imported - started) * 1000,
                load_ms=(loaded - imported) * 1000,
                peak_process_mib=peak,
                samples=rows,
                ttft=_summarize(r["ttft_ms"] for r in rows),
                prefill=_summarize(r["prefill_ms"] for r in rows),
                median_tokens_per_second=statistics.median(r["tokens_per_second"] for r in rows),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
