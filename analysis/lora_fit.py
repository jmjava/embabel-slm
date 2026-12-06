"""Fit a query-and-value LoRA on one fused projection.

The key slice of the fused weight is not trained. Matrix A starts as a
Gaussian draw and matrix B starts at zero, so the adapter adds nothing until
an optimizer step runs. PyTorch is imported only when a caller fits.
"""

from __future__ import annotations

import random
from typing import Sequence


def fisher_yates(items: Sequence[object], seed: int) -> list[object]:
    """Return a new order. The same seed always yields the same order."""
    copied = list(items)
    random.Random(seed).shuffle(copied)
    return copied


def linear_warmup_learning_rate(step: int, total_updates: int, warmup_updates: int, base_rate: float) -> float:
    """Rise from zero to ``base_rate`` across warmup, then fall to zero at the last update."""
    if step < 1 or total_updates < 1:
        raise ValueError("step and total_updates must be positive")
    if step > total_updates:
        raise ValueError("step is past the last update")
    if warmup_updates < 0:
        raise ValueError("warmup_updates must be zero or positive")
    if step <= warmup_updates:
        return base_rate * step / warmup_updates
    tail = total_updates - warmup_updates
    if tail <= 0:
        return base_rate
    return base_rate * (total_updates - step) / tail


def fit_query_value_adapter(
    adapter: object,
    batches: Sequence[tuple[object, object]],
    *,
    learning_rate: float,
    weight_decay: float,
    betas: tuple[float, float],
    eps: float,
    warmup_updates: int,
) -> list[float]:
    """Run one AdamW update per batch. Return the loss after each update."""
    import torch
    from torch import nn

    if not batches:
        raise ValueError("batches must contain one pair per optimizer update")
    parameters = [param for param in adapter.parameters() if param.requires_grad]
    if not parameters:
        raise ValueError("adapter has no trainable parameters")
    optimizer = torch.optim.AdamW(
        parameters,
        lr=learning_rate,
        betas=betas,
        eps=eps,
        weight_decay=weight_decay,
    )
    losses: list[float] = []
    total = len(batches)
    for step, (inputs, target) in enumerate(batches, start=1):
        rate = linear_warmup_learning_rate(step, total, warmup_updates, learning_rate)
        for group in optimizer.param_groups:
            group["lr"] = rate
        optimizer.zero_grad(set_to_none=True)
        prediction = adapter(inputs)
        loss = nn.functional.mse_loss(prediction, target)
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
    return losses


def query_value_adapter(
    base: object,
    *,
    rank: int,
    alpha: float,
    dropout: float,
    query_rows: tuple[int, int],
    value_rows: tuple[int, int],
    training_seed: int,
    init_generator: object | None = None,
) -> object:
    """Wrap a frozen linear layer. Only the query and value output rows are adapted."""
    import torch
    from torch import nn

    if not isinstance(base, nn.Linear):
        raise TypeError("base must be a torch.nn.Linear")
    if base.bias is not None:
        raise ValueError("the fused projection has no bias")
    query_start, query_end = query_rows
    value_start, value_end = value_rows
    if not (0 <= query_start < query_end <= value_start < value_end <= base.out_features):
        raise ValueError("query rows must precede value rows inside the fused projection")
    if rank < 1:
        raise ValueError("rank must be positive")

    class _Adapter(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.base = base
            for parameter in self.base.parameters():
                parameter.requires_grad_(False)
            self.query_rows = query_rows
            self.value_rows = value_rows
            self.scale = alpha / rank
            self.dropout = dropout
            if init_generator is None:
                generator = torch.Generator()
                generator.manual_seed(training_seed)
            else:
                generator = init_generator
            self.a_query = nn.Parameter(torch.empty(rank, base.in_features))
            self.b_query = nn.Parameter(torch.zeros(query_end - query_start, rank))
            self.a_value = nn.Parameter(torch.empty(rank, base.in_features))
            self.b_value = nn.Parameter(torch.zeros(value_end - value_start, rank))
            nn.init.normal_(self.a_query, generator=generator)
            nn.init.normal_(self.a_value, generator=generator)

        def forward(self, inputs: torch.Tensor) -> torch.Tensor:
            frozen = self.base(inputs)
            output = frozen.clone()
            lora_inputs = inputs.to(dtype=self.a_query.dtype)
            query_delta = lora_inputs @ self.a_query.transpose(0, 1) @ self.b_query.transpose(0, 1)
            value_delta = lora_inputs @ self.a_value.transpose(0, 1) @ self.b_value.transpose(0, 1)
            if self.training and self.dropout > 0:
                query_delta = nn.functional.dropout(query_delta, p=self.dropout)
                value_delta = nn.functional.dropout(value_delta, p=self.dropout)
            query_delta = query_delta.to(dtype=frozen.dtype)
            value_delta = value_delta.to(dtype=frozen.dtype)
            query_start_row, query_end_row = self.query_rows
            value_start_row, value_end_row = self.value_rows
            output[..., query_start_row:query_end_row] = frozen[..., query_start_row:query_end_row] + query_delta * self.scale
            output[..., value_start_row:value_end_row] = frozen[..., value_start_row:value_end_row] + value_delta * self.scale
            return output

    return _Adapter()
