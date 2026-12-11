"""Inference for the numeric regression trees exported by deployment/prepare.py."""
from math import isnan


class Forest:
    def __init__(self, trees):
        self.trees = trees

    def predict(self, rows, *, num_threads=1):
        return [sum(self.leaf(tree, row) for tree in self.trees) for row in rows]

    @staticmethod
    def leaf(node, row):
        while isinstance(node, list):
            feature, threshold, default_left, left, right = node
            value = row[feature]
            go_left = default_left if isnan(value) else value <= threshold
            node = left if go_left else right
        return node
