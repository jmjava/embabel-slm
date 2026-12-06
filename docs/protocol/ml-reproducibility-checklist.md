# ML reproducibility checklist (Paper v1 / holdout track)

Based on best practices for ML reproducibility. TBD items stay open until the first holdout run.

| Item | Status | Record location |
| --- | --- | --- |
| Code repository + commit SHA | Known — `embabel-slm` tag at freeze | `artifact-manifest.md` |
| Embabel dependency pin | Known — `embabel-agent-api:1.5.4` | `runner/config.py`, run `meta.json` |
| Benchmark task specs | Known — E01–E20 frozen | `benchmark/specs/` |
| Holdout manifest hash | Local holdout is 742 lines. `holdout.jsonl` sha256 `1dd1960aad8baee8d9464d7cf3fee8a63a22709139bbf422dc3720c5c0eb4ae1`. Seal holdout manifest sha256 `a74e7cdce5cac27f0212035f511eb5217a30c55252262295fac228d79c79d9cf`. The `experiments/paper-v1/` hash file is not written yet | `experiments/paper-v1/holdout-manifest.sha256` |
| Pre-registration JSON | Known — [preregistration.md](preregistration.md) | Zenodo prereg deposit |
| Model tags (official Ollama library only) | Selected base known — `phi4:14b`, digest `ac896e5b8b34`. M and L digests still null | `preregistration.md` |
| Quantization | Known — Q4_K_M; one Q8_0 sensitivity row | `meta.json` |
| Inference backend | Known — Ollama | `meta.json` |
| Hardware class | Known — `halo-395` | `meta.json` |
| Ollama version | TBD per run | `meta.json` |
| Decoding params | Known — prereg JSON | `meta.json` |
| Retrieval pack version | TBD at M3 | `meta.json` |
| LoRA adapter id | TBD at M5 | `meta.json` |
| Random seeds | Known — 1..5 for holdout samples (pass@5); LoRA training seeds **20260227** (primary confirmatory), **20260228**, **20260229** (mandatory replications) reused across prefix sizes | `meta.json` |
| Training compute budget | Known — 353 updates of 8192 tokens, 2,891,776 non-padding target tokens, same budget at every prefix | `preregistration.md` |
| Training randomness controls | Known in the protocol — seeded shuffle, no padding, loss on packed response tokens, bfloat16 kernels not bitwise deterministic, named library versions | `preregistration.md` |
| Sealed study manifest | Local seal exists — `slm-workspace/seal/2026-11-28-recipe-complete/sealed-study-manifest.json`, sha256 `88a1c195da31f6c36f7483595c8e79523c1bacf6caf40a4e65fbb2b289edbfbf`, prereg page `6284e126…`. Not copied into `experiments/paper-v1/` | `experiments/paper-v1/sealed-manifest.json` |
| Sampled secondary JSONL | Optional — seeds 1..5 per task/prefix/training seed when present; seal-bound; pass@1 k=1 and pass@5 k=5 with bootstrap CIs; never changes primary | samples JSONL + seal hash |
| Confirmatory vs replication inference | Known — primary McNemar/CI at seed 20260227 only; replications separate; pooled task×seed exploratory | `preregistration.md` JSON |
| Analysis script hash | TBD at holdout freeze | `experiments/paper-v1/analysis-script-sha256.txt` |
| Raw completions | Local only; scrub before public artifact | gitignored `raw/` |
| Negative results | Required — all configs reported | tables in `experiments/paper-v1/` |