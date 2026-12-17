# ADR 0002 — Local generation with Qwen3-4B

**Status** — The local GGUF decision of 2026-07-25 remains active. This record
updates the selected model and fallback behavior.

## Decision

Run Qwen3-4B from a local GGUF file through `llama-cpp-python`. A hosted
generator would require connectivity and send retrieved passages outside the
installation. Local inference keeps that context on the machine. Model
provisioning is a separate setup step.

The [research study](../../notebooks/research-v1.md) compares four generators
on development examples and reports the frozen Qwen3-4B evaluation separately.
The [CPU profile](../cpu-profiling.md) shows the latency cost on local hardware.

## Operational consequences

- Set `DOCMIND_LLM_MODEL_PATH` or select a downloaded model through the
  [model API](../../backend/routes/models.py).
- The [generation service](../../backend/services/llm.py) can return an
  extractive answer if weights are missing or generation fails. Check the
  active backend and logs before attributing a result to Qwen3-4B.
- With insufficient evidence, the service declines to answer. Citation
  validation maps labels to retrieved passages. Readers still need to check
  whether each passage supports the associated claim.
