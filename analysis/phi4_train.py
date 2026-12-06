"""Fit the sealed Phi-4 query-value adapters.

Torch and the tokenizer are imported only when a run starts. Importing this
module does not load the model.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Mapping, Sequence

from analysis.equal_compute import (
    EqualComputeBudget,
    EqualTokenSchedule,
    SealedPrefix,
    TokenSpan,
    plan_equal_compute,
)
from analysis.lora_fit import fisher_yates, linear_warmup_learning_rate, query_value_adapter
from analysis.practices import load_prereg

SEAL_NAME = "2026-11-28-recipe-complete"
TOKENIZER_SHA256 = "9f38d05d9d25756bb2f181ab5a0cebcd59e638df10336fc7ed1010f7296d0298"
MODEL_ID = "microsoft/phi-4"
QUERY_ROWS = (0, 5120)
VALUE_ROWS = (6400, 7680)


def workspace_root() -> Path:
    """Return the study workspace, before or after the folder rename."""
    for candidate in (
        Path("/home/ubuntu/github/slm-jasper/slm-workspace"),
        Path("/home/ubuntu/github/slm-jasper/local-work"),
    ):
        seal = candidate / "seal" / SEAL_NAME / "sealed-study-manifest.json"
        if seal.is_file():
            return candidate
    raise FileNotFoundError("sealed study workspace was not found")


def pack_token_spans(capped_rows: Sequence[Sequence[int]], spans: Sequence[TokenSpan]) -> list[int]:
    """Concatenate the scheduled slices. No padding is added."""
    packed: list[int] = []
    for span in spans:
        packed.extend(capped_rows[span.example_index][span.start : span.end])
    return packed


def _tokenizer(path: Path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != TOKENIZER_SHA256:
        raise ValueError("Phi-4 tokenizer.json does not match the sealed digest")
    from tokenizers import Tokenizer

    return Tokenizer.from_file(str(path))


def _response_counter(tokenizer, cache: dict[str, list[int]]):
    def count(row: Mapping[str, object]) -> int:
        example_id = row.get("example_id")
        if not isinstance(example_id, str) or not example_id:
            raise ValueError("sealed row is missing example_id")
        cached = cache.get(example_id)
        if cached is None:
            response = row.get("response")
            if not isinstance(response, str) or response == "":
                raise ValueError(f"{example_id} has no response")
            cached = list(tokenizer.encode(response, add_special_tokens=False).ids)
            if not cached:
                raise ValueError(f"{example_id} tokenized to nothing")
            cache[example_id] = cached
        return len(cached)

    return count


def _budget_from_prereg(prereg: Mapping[str, object]) -> EqualComputeBudget:
    stats = prereg["statistics"]
    if not isinstance(stats, Mapping):
        raise ValueError("prereg statistics are missing")
    return EqualComputeBudget(
        int(stats["non_padding_target_token_budget"]),
        int(stats["effective_batch_token_budget"]),
        int(stats["optimizer_update_count"]),
    )


def _require_matching_budget(seal_dir: Path, count, sequence_length: int, budget: EqualComputeBudget, truncated_14000: int) -> None:
    planned = plan_equal_compute(seal_dir, count, sequence_length)
    got = planned["budget"]
    if not isinstance(got, Mapping):
        raise ValueError("equal-compute plan has no budget")
    if int(got["non_padding_target_tokens"]) != budget.non_padding_target_tokens:
        raise ValueError("tokenizer budget does not match the sealed token count")
    if int(got["optimizer_updates"]) != budget.optimizer_updates:
        raise ValueError("tokenizer budget does not match the sealed update count")
    prefixes = planned["prefixes"]
    if not isinstance(prefixes, Mapping):
        raise ValueError("equal-compute plan has no prefixes")
    largest = prefixes["14000"]
    if not isinstance(largest, Mapping) or int(largest["truncated_examples"]) != truncated_14000:
        raise ValueError("prefix 14000 truncation count does not match the sealed page")


def _shuffled(prefix: SealedPrefix, seed: int) -> SealedPrefix:
    ordered = fisher_yates(list(prefix.records), seed)
    return SealedPrefix(
        size=prefix.size,
        records=tuple(ordered),  # type: ignore[arg-type]
        sha256=prefix.sha256,
        prereg_sha256=prefix.prereg_sha256,
    )


def _capped_rows(prefix: SealedPrefix, cache: dict[str, list[int]], sequence_length: int) -> list[list[int]]:
    rows: list[list[int]] = []
    for record in prefix.records:
        ids = cache[str(record["example_id"])]
        rows.append(ids[:sequence_length])
    return rows


def _attach(model, training_seed: int, rank: int, alpha: float, dropout: float):
    import torch

    generator = torch.Generator()
    generator.manual_seed(training_seed)
    attached = []
    for layer in model.model.layers:
        attention = layer.self_attn
        original = attention.qkv_proj
        adapter = query_value_adapter(
            original,
            rank=rank,
            alpha=alpha,
            dropout=dropout,
            query_rows=QUERY_ROWS,
            value_rows=VALUE_ROWS,
            training_seed=training_seed,
            init_generator=generator,
        )
        adapter.to(device=original.weight.device)
        attention.qkv_proj = adapter
        attached.append((attention, original))
    return attached


def _restore(attached) -> None:
    for attention, original in attached:
        attention.qkv_proj = original


def _seed_generators(training_seed: int) -> None:
    import torch

    random.seed(training_seed)
    torch.manual_seed(training_seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(training_seed)
    try:
        import numpy
    except ImportError:
        return
    numpy.random.seed(training_seed)


def _load_model():
    import torch
    from transformers import AutoModelForCausalLM

    if not torch.cuda.is_available():
        raise RuntimeError("the AMD GPU is not visible to PyTorch")
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
        device_map="cuda",
    )
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    return model


def _fit_one(
    model,
    schedule: EqualTokenSchedule,
    capped_rows: Sequence[Sequence[int]],
    *,
    training_seed: int,
    rank: int,
    alpha: float,
    dropout: float,
    learning_rate: float,
    weight_decay: float,
    betas: tuple[float, float],
    eps: float,
    warmup_updates: int,
    limit_updates: int | None,
    log_path: Path,
) -> tuple[list[float], dict[str, dict[str, object]] | None]:
    import torch

    _seed_generators(training_seed)
    attached = _attach(model, training_seed, rank, alpha, dropout)
    model.train()
    trainable = [param for param in model.parameters() if param.requires_grad]
    if not trainable:
        _restore(attached)
        raise RuntimeError("query-value adapters added no trainable parameters")
    optimizer = torch.optim.AdamW(
        trainable,
        lr=learning_rate,
        betas=betas,
        eps=eps,
        weight_decay=weight_decay,
    )
    total = schedule.optimizer_updates if limit_updates is None else min(limit_updates, schedule.optimizer_updates)
    losses: list[float] = []
    state = None
    log_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with log_path.open("w", encoding="utf-8") as log:
            for step, spans in enumerate(schedule.updates[:total], start=1):
                packed = pack_token_spans(capped_rows, spans)
                if len(packed) != schedule.budget.effective_batch_tokens:
                    raise ValueError(f"update {step} packed {len(packed)} tokens")
                rate = linear_warmup_learning_rate(step, schedule.optimizer_updates, warmup_updates, learning_rate)
                for group in optimizer.param_groups:
                    group["lr"] = rate
                optimizer.zero_grad(set_to_none=True)
                tokens = torch.tensor(packed, dtype=torch.long, device="cuda").unsqueeze(0)
                outputs = model(input_ids=tokens, labels=tokens, use_cache=False)
                loss = outputs.loss
                if loss is None or not torch.isfinite(loss):
                    raise RuntimeError(f"update {step} loss is not finite")
                loss.backward()
                optimizer.step()
                value = float(loss.detach())
                losses.append(value)
                log.write(json.dumps({"update": step, "loss": value, "learning_rate": rate}) + "\n")
                log.flush()
                print(f"update {step}/{schedule.optimizer_updates} loss {value:.4f} lr {rate:.8f}", flush=True)
                del tokens, outputs, loss
            if limit_updates is None and total == schedule.optimizer_updates:
                state = _adapter_state(model)
    finally:
        _restore(attached)
    return losses, state


def _adapter_state(model) -> dict[str, dict[str, object]]:
    import torch

    state: dict[str, dict[str, object]] = {}
    for name, module in model.named_modules():
        if hasattr(module, "a_query"):
            state[name] = {
                "a_query": module.a_query.detach().to("cpu"),
                "b_query": module.b_query.detach().to("cpu"),
                "a_value": module.a_value.detach().to("cpu"),
                "b_value": module.b_value.detach().to("cpu"),
            }
    if not state:
        raise RuntimeError("no query-value adapters were attached")
    # Touch torch so a CPU-only save still has the tensor type loaded.
    if not isinstance(next(iter(state.values()))["b_query"], torch.Tensor):
        raise RuntimeError("adapter state is not a tensor")
    return state


def run_sealed_training(output_dir: Path, *, limit_updates: int | None = None) -> None:
    """Train every sealed prefix at every frozen training seed."""
    import torch

    root = workspace_root()
    seal_dir = root / "seal" / SEAL_NAME
    tokenizer_path = root / "tokenizers" / "phi4" / "tokenizer.json"
    prereg = load_prereg()
    lora = prereg["lora_training"]
    stats = prereg["statistics"]
    if not isinstance(lora, Mapping) or not isinstance(stats, Mapping):
        raise ValueError("prereg training block is missing")
    sequence_length = int(stats["sequence_length_tokens"])
    budget = _budget_from_prereg(prereg)
    tokenizer = _tokenizer(tokenizer_path)
    cache: dict[str, list[int]] = {}
    counter = _response_counter(tokenizer, cache)
    _require_matching_budget(
        seal_dir,
        counter,
        sequence_length,
        budget,
        int(stats["prefix_14000_truncated_examples"]),
    )
    prefixes = tuple(int(size) for size in stats["example_doses"]["prefixes"])
    seeds = tuple(int(seed) for seed in stats["training_seed_identities"])
    rank = int(lora["rank"])
    alpha = float(lora["alpha"])
    dropout = float(lora["dropout"])
    learning_rate = float(lora["learning_rate"])
    weight_decay = float(lora["weight_decay"])
    warmup = int(lora["warmup_optimizer_updates"])
    betas = tuple(float(value) for value in lora["adamw_betas"])
    if len(betas) != 2:
        raise ValueError("adamw betas must be a pair")
    eps = float(lora["adamw_eps"])
    model = _load_model()
    output_dir = Path(output_dir)
    for seed in seeds:
        for size in prefixes:
            run_dir = output_dir / f"prefix-{size}-seed-{seed}"
            meta_path = run_dir / "meta.json"
            adapter_path = run_dir / "adapter.pt"
            if limit_updates is None and meta_path.is_file() and adapter_path.is_file():
                saved = json.loads(meta_path.read_text(encoding="utf-8"))
                if int(saved.get("updates_completed", 0)) == budget.optimizer_updates:
                    print(f"skip prefix {size} seed {seed}", flush=True)
                    continue
            seal_dir = workspace_root() / "seal" / SEAL_NAME
            prefix = _shuffled(SealedPrefix.load(seal_dir, size), seed)
            schedule = EqualTokenSchedule.build(prefix, budget, counter, sequence_length)
            if schedule.optimizer_updates != budget.optimizer_updates:
                raise ValueError(f"prefix {size} did not plan {budget.optimizer_updates} updates")
            if schedule.target_tokens != budget.non_padding_target_tokens:
                raise ValueError(f"prefix {size} did not plan the sealed token budget")
            capped = _capped_rows(prefix, cache, sequence_length)
            print(f"start prefix {size} seed {seed}", flush=True)
            losses, state = _fit_one(
                model,
                schedule,
                capped,
                training_seed=seed,
                rank=rank,
                alpha=alpha,
                dropout=dropout,
                learning_rate=learning_rate,
                weight_decay=weight_decay,
                betas=(betas[0], betas[1]),
                eps=eps,
                warmup_updates=warmup,
                limit_updates=limit_updates,
                log_path=run_dir / "losses.jsonl",
            )
            completed = len(losses)
            meta = {
                "prefix_size": size,
                "training_seed": seed,
                "updates_completed": completed,
                "updates_required": budget.optimizer_updates,
                "final_loss": losses[-1] if losses else None,
                "limit_updates": limit_updates,
                "model_id": MODEL_ID,
                "learning_rate": learning_rate,
                "lora_parameter_dtype": "float32",
                "torch": torch.__version__,
                "sealed_run": completed == budget.optimizer_updates and limit_updates is None,
            }
            run_dir.mkdir(parents=True, exist_ok=True)
            if state is not None:
                torch.save(state, adapter_path)
            meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            if not meta["sealed_run"]:
                print(f"stopped prefix {size} seed {seed} after {completed} updates", flush=True)
                return
    print("sealed training finished", flush=True)


def main(argv: list[str]) -> int:
    limit: int | None = None
    output = Path("/home/ubuntu/github/jmjava/embabel-slm/experiments/runs/phi4-lora")
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--limit-updates":
            index += 1
            if index >= len(argv):
                print("usage: python -m analysis.phi4_train [--limit-updates N] [--output DIR]")
                return 2
            limit = int(argv[index])
        elif arg == "--output":
            index += 1
            if index >= len(argv):
                print("usage: python -m analysis.phi4_train [--limit-updates N] [--output DIR]")
                return 2
            output = Path(argv[index])
        else:
            print("usage: python -m analysis.phi4_train [--limit-updates N] [--output DIR]")
            return 2
        index += 1
    run_sealed_training(output, limit_updates=limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
