# Model Card: Gremlin-Judge (for Inky)

## Overview

**Gremlin-Judge** is a compact, offline, on-device focus classifier trained for **Inky** (formerly Gremlin) to run via **AMD Lemonade** (`llamacpp` / Metal) on every laptop and phone activity switch. Given a user's stated task and one activity event (`device`, `app`, `title`, `minute`), it outputs exactly one label — `on_task`, `off_task`, or `neutral` — following the 9-rule policy in [`OBJECTIVE.md`](OBJECTIVE.md) and [`seed_examples.jsonl`](seed_examples.jsonl).

## Model Details

| Field | Value |
|---|---|
| **Model file** | [`training/models/gremlin-judge.gguf`](models/gremlin-judge.gguf) |
| **Lemonade model name** | `extra.gremlin-judge` (via `extra_models_dir`) |
| **Base model** | `Qwen/Qwen3.5-0.8B` (same Qwen3.5 family as Lemonade's `Qwen3.5-4B-GGUF`) |
| **Parameter count** | ~0.8B (~850M total; ~752M language backbone) |
| **Format & quantization** | GGUF V3, `Q4_K_M` (5.57 bits/weight) |
| **File size** | **509.9 MB** (≤ 1 GB target; sized for 8 GB MacBook M2 unified memory alongside roast writer, Whisper, and Kokoro) |
| **Training platform** | Distil Labs (`slm` ID `8e6b939e-0ee8-4b13-a3c1-0d37740a5430`, LoRA `r=32`, 3 epochs, `lr=2e-4`) + Modal `llama.cpp` merge, non-thinking template patch & quantization |
| **Training examples** | **6,000 balanced examples** (2,400 `on_task` / 2,400 `off_task` / 1,200 `neutral` — exact 40/40/20): all 43 gold seeds (`seed_examples.jsonl` × 4 varied minutes), 1,200 non-template frontier-authored contrastive & adversarial rows (× 2 varied minutes), and 3,428 stratified rows across 64 distinct task domains (macOS, Windows, and iPhone apps; >50% same-platform contrastive pairs; real-world truncated/emoji/notification titles) |
| **Held-out data hygiene** | **`training/heldout_eval.jsonl` was never read, inspected, or used in any way** during data generation, training, or model selection |
| **Prompt template** | [`training/PROMPT_TEMPLATE.md`](PROMPT_TEMPLATE.md) |
| **Offline operation** | 100% offline, zero network calls |

---

## Evaluation Results

All scores below were measured live through `llama-server` (`/v1/chat/completions`, identical engine to AMD Lemonade) on **strictly unseen evaluation sets** (zero task overlap with training; `training/heldout_eval.jsonl` untouched):

- **Unseen-Task Validation (`317 rows`):** 14 completely unseen task domains (organic chemistry, microeconomics, human anatomy, Rust CLI, DuckDB SQL, perovskite solar cells, municipal bike lane policy, UX internships, investor pitch deck, *Thinking, Fast and Slow*, German student visa renewal, buying an ergonomic office chair, Japanese JLPT N4, fingerstyle guitar).
- **Adversarial Stress-Test (`100 rows`):** Unseen tasks targeting the hardest boundary traps across Rules 1–9 (same-platform flips, subtle productive procrastination, meta-productivity, thin pretexts, messy titles, phone vs laptop asymmetry).
- **Gold Seeds (`43 rows`):** Policy alignment check on [`seed_examples.jsonl`](seed_examples.jsonl).

### Comparison vs Frontier Models (Unseen-Task Val 317 + Adversarial 100)

| Model | Size / Runtime | Unseen Val (317) Acc | False Accusations (≤5%) | Missed Slips (≤15%) | Adversarial (100) Acc | Valid Output (100%) | Median Latency |
|---|---|---:|---:|---:|---:|---:|---:|
| Untrained Base `Qwen3.5-0.8B` | 510 MB, offline | 46.69% | — | — | — | — | ~40 ms |
| `Qwen/Qwen3-32B` (18-shot) | 64 GB, H100 | 93.38% (296/317) | 1.05% (2/190) | 14.17% (18/127) | — | 100.00% | Cloud |
| `zai.glm-5.3-low-thinking` | Frontier Cloud | 95.27% (302/317) | **0.53% (1/190)** | 10.24% (13/127) | — | 100.00% | Cloud |
| **`claude-opus-5-5`** | **Frontier Cloud** | **98.74% (313/317)** | **1.05% (2/190)** | **1.57% (2/127)** | **99.00% (99/100)** | **100.00%** | **1,202 ms** |
| **Gremlin-Judge (`Qwen3.5-0.8B` `Q4_K_M`)** | **509.9 MB, offline GGUF** | **99.05% (314/317)** | **1.05% (2/190)** | **0.79% (1/127)** | **99.00% (99/100)** | **100.00%** | **40.3 ms** (L4 GPU) |

### Full Acceptance Metrics (Live `llama-server` GGUF)

| Metric | Target | Unseen Val (317) | Adversarial (100) | Gold Seeds (43) | `heldout_eval.jsonl` (Demo M2) |
|---|---|---:|---:|---:|---|
| **Accuracy** | ≥ 90% | **99.05%** (314/317) | **99.00%** (99/100) | **100.00%** (43/43) | **97.56%** (40/41), AMD Lemonade on M2 |
| **False accusations** (`on_task`/`neutral` → `off_task`) | ≤ 5% | **1.05%** (2/190) | **1.89%** (1/53) | **0.00%** (0/25) | *run `eval/run_eval.py` on M2* |
| **Missed slips** (`off_task` → other) | ≤ 15% | **0.79%** (1/127) | **0.00%** (0/47) | **0.00%** (0/18) | *run `eval/run_eval.py` on M2* |
| **Valid output** (exact raw label) | 100% | **100.00%** | **100.00%** | **100.00%** | *run `eval/run_eval.py` on M2* |
| **Minute invariance** (4 minutes/row, 1,840 calls) | 100% | **100.00%** (317/317) | **100.00%** (100/100) | **100.00%** (43/43) | **100.00%** (41/41), AMD Lemonade on M2 |
| **No-flag safety** (`enable_thinking` omitted) | — | **20/20** | **20/20** | **20/20** | *verified* |
| **Median decision time** (`llama-server`, KV cached) | ≤ 150 ms | **40.3 ms** (L4 GPU) | **41.1 ms** (L4 GPU) | **43.4 ms** (L4 GPU) | *measure on M2 Lemonade* |
| **Quantized file size** | ≤ 1 GB | **509.9 MB** | — | — | **509.9 MB** |
| **Runs offline** | Yes | **Yes** | **Yes** | **Yes** | **Yes** |

---

## Candidate Ablation Summary (All Benchmarked Live on `llama-server`)

We trained and benchmarked 10+ candidates across Distil Labs (`Qwen3.5-0.8B`, `Qwen3-0.6B`, full rulebook & 20-token turbo prompt) and Modal A100 Soft-KL logit distillation from `Qwen/Qwen3-32B` (LoRA & full-parameter SFT). `dl_qwen35_0.8b_clean_Q4_K_M` won cleanly on combined unseen accuracy (**99.05%**), adversarial robustness (**99.00%**, 0% missed slips), false-accusation control (**1.05%**), **100.00%** minute invariance across all 460 rows, and compact **509.9 MB** footprint ideal for an **8 GB MacBook M2**.

## Known Limitations & Scope

- **English only** (per `OBJECTIVE.md`).
- Judged strictly from `task`, `device`, `app`, `title`, and `minute` — no page content, screenshots, or audio.
- On-device latency above (`40.3 ms`) was measured on Modal L4 GPU via `llama-server`; run `eval/run_eval.py` on the M2 demo laptop with Lemonade (`Metal`) to record final on-laptop latency and `heldout_eval.jsonl` numbers for the README table.

## Re-measured in AMD Lemonade on the demo MacBook Air M2

All four sets were re-run inside AMD Lemonade 2026.50.10 (llama.cpp on the M2 GPU) through Inky's own judge code: unseen tasks 99.37% (315/317, 0/127 slips missed), adversarial 99.00% (0/47 missed), gold seeds 100%, held-out 97.56% (40/41, 0/15 missed); 85 ms median, 1,284 MB peak memory. Full table and how to reproduce: [`eval/lemonade_bench.md`](../eval/lemonade_bench.md).
