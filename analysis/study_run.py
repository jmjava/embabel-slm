"""Plan a sealed study and do not fit an adapter."""

from __future__ import annotations

from pathlib import Path

from analysis.equal_compute import (
    FrozenTrainingRecipe,
    RecipeNotFrozen,
    TrainingNotRun,
    TargetTokenCount,
    plan_equal_compute,
)


class StudyRunPlan:
    """Plan every sealed prefix under a frozen recipe. Do not fit an adapter."""

    def __init__(
        self,
        recipe: FrozenTrainingRecipe,
        seal_dir: Path,
        count_target_tokens: TargetTokenCount,
        sequence_length: int = 8192,
    ) -> None:
        self.recipe = recipe
        self.seal_dir = seal_dir
        self.count_target_tokens = count_target_tokens
        self.sequence_length = sequence_length

    def plan(self) -> dict[str, object]:
        """Raise RecipeNotFrozen before the seal is read, then return the plan."""
        try:
            self.recipe.require_ready()
        except RecipeNotFrozen:
            raise
        return plan_equal_compute(
            self.seal_dir,
            self.count_target_tokens,
            self.sequence_length,
        )

    def train(self) -> None:
        self.plan()
        raise TrainingNotRun("the schedule is planned and no adapter was fit")

    def fit(
        self,
        adapter: object,
        batches: list[tuple[object, object]],
        *,
        learning_rate: float,
        weight_decay: float,
        betas: tuple[float, float],
        eps: float,
        warmup_updates: int,
    ) -> list[float]:
        """Plan the sealed schedule, then fit the supplied query-value adapter."""
        self.plan()
        from analysis.lora_fit import fit_query_value_adapter

        return fit_query_value_adapter(
            adapter,
            batches,
            learning_rate=learning_rate,
            weight_decay=weight_decay,
            betas=betas,
            eps=eps,
            warmup_updates=warmup_updates,
        )
