#!/usr/bin/env python3

import unittest

from analysis.equal_compute import TokenSpan
from analysis.phi4_train import pack_token_spans


class PackTokenSpanTests(unittest.TestCase):
    def test_spans_are_concatenated_without_padding(self):
        rows = [[1, 2, 3, 4], [5, 6]]
        spans = (
            TokenSpan(example_index=0, visit=0, start=1, end=4),
            TokenSpan(example_index=1, visit=0, start=0, end=2),
        )
        self.assertEqual(pack_token_spans(rows, spans), [2, 3, 4, 5, 6])


if __name__ == "__main__":
    unittest.main()
