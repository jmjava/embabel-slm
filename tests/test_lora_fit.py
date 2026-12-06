#!/usr/bin/env python3

import unittest

from analysis.lora_fit import fisher_yates, linear_warmup_learning_rate

try:
    import torch
    from torch import nn
except ImportError:  # pragma: no cover - the system test run has no torch
    torch = None
    nn = None


class ShuffleAndScheduleTests(unittest.TestCase):
    def test_one_seed_keeps_one_order(self):
        items = list(range(20))
        first = fisher_yates(items, 20260227)
        second = fisher_yates(items, 20260227)
        self.assertEqual(first, second)
        self.assertEqual(sorted(first), items)
        self.assertNotEqual(first, items)

    def test_linear_schedule_peaks_after_warmup_and_ends_at_zero(self):
        peak = linear_warmup_learning_rate(35, 353, 35, 0.0002)
        self.assertAlmostEqual(peak, 0.0002)
        self.assertAlmostEqual(linear_warmup_learning_rate(353, 353, 35, 0.0002), 0.0)
        self.assertLess(linear_warmup_learning_rate(1, 353, 35, 0.0002), peak)


@unittest.skipUnless(torch is not None, "torch is not installed")
class QueryValueFitTests(unittest.TestCase):
    def test_key_slice_stays_frozen_and_adapter_moves(self):
        from analysis.lora_fit import fit_query_value_adapter, query_value_adapter

        torch.manual_seed(20260227)
        base = nn.Linear(4, 8, bias=False)
        frozen_weight = base.weight.detach().clone()
        adapter = query_value_adapter(
            base,
            rank=2,
            alpha=4.0,
            dropout=0.0,
            query_rows=(0, 3),
            value_rows=(5, 8),
            training_seed=20260227,
        )
        self.assertTrue(torch.all(adapter.b_query == 0))
        self.assertTrue(torch.all(adapter.b_value == 0))
        inputs = torch.randn(6, 4)
        target = torch.randn(6, 8)
        fit_query_value_adapter(
            adapter,
            [(inputs, target)],
            learning_rate=0.01,
            weight_decay=0.01,
            betas=(0.9, 0.999),
            eps=1e-8,
            warmup_updates=1,
        )
        self.assertTrue(torch.equal(base.weight, frozen_weight))
        self.assertGreater(float(adapter.b_query.detach().abs().sum()), 0.0)
        adapter.eval()
        with torch.no_grad():
            produced = adapter(inputs)
            frozen = nn.functional.linear(inputs, frozen_weight)
        self.assertTrue(torch.allclose(produced[:, 3:5], frozen[:, 3:5]))

    def test_bfloat16_input_uses_float32_adapter(self):
        from analysis.lora_fit import query_value_adapter

        base = nn.Linear(4, 8, bias=False).to(dtype=torch.bfloat16)
        adapter = query_value_adapter(
            base,
            rank=2,
            alpha=4.0,
            dropout=0.0,
            query_rows=(0, 3),
            value_rows=(5, 8),
            training_seed=20260227,
        )
        self.assertEqual(adapter.a_query.dtype, torch.float32)
        produced = adapter(torch.randn(2, 4, dtype=torch.bfloat16))
        self.assertEqual(produced.dtype, torch.bfloat16)


if __name__ == "__main__":
    unittest.main()
