# Gremlin-Judge in AMD Lemonade on our demo laptop

Measured 2026-12-11 16:38 CET with `python eval/lemonade_bench.py`. Every call went through Inky's own judge code to AMD Lemonade's OpenAI-compatible API on this machine; nothing left the laptop.

| Setup | |
|---|---|
| Machine | Apple M2, 8 GB unified memory, macOS 27.2.1 Darwin Kernel Version 27.2.0 |
| AMD Lemonade | 2026.50.10, `http://127.0.0.1:13305/api/v1` |
| Backend Lemonade chose | `llamacpp` on `gpu` |
| Model | `gremlin-judge`, 509.9 MB GGUF, SHA-256 `5ee1004c31ff91bc…` |
| Peak memory of the model server | 1284 MB |
| Pre-filter | off: these are the model's own answers |

| Set | Rows | Accuracy | False accusations | Missed slips | Valid output | Minute invariance | Median time | Keyword rules, same rows |
|---|---|---|---|---|---|---|---|---|
| Unseen tasks (`eval/sets/unseen_tasks_317.jsonl`) | 317 | **99.37%** (315/317) | 1.05% (2/190) | 0.00% (0/127) | 100.00% | 100.00% | 85 ms | 61.83%, misses 55.12% of slips |
| Adversarial (`eval/sets/adversarial_100.jsonl`) | 100 | **99.00%** (99/100) | 1.89% (1/53) | 0.00% (0/47) | 100.00% | 100.00% | 93 ms | 55.00%, misses 51.06% of slips |
| Gold seeds (`training/seed_examples.jsonl`) | 43 | **100.00%** (43/43) | 0.00% (0/25) | 0.00% (0/18) | 100.00% | 100.00% | 90 ms | 67.44%, misses 44.44% of slips |
| Held-out (`training/heldout_eval.jsonl`) | 41 | **97.56%** (40/41) | 3.85% (1/26) | 0.00% (0/15) | 100.00% | 100.00% | 82 ms | 65.85%, misses 53.33% of slips |

Per-row answers: `eval/lemonade_runs/<set>.jsonl`. The seeds were part of training, so that row is a policy check, not a test. The held-out set was never used in training (see the overlap check in [AGENTS.md](../AGENTS.md)).

