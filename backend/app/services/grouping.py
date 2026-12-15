"""Group similar questions together (HR inbox + missing-answers report).

Simple "greedy" clustering: walk through the questions oldest first; put each
one into the first group whose average vector is similar enough, otherwise
start a new group. Good enough for tens to hundreds of questions, easy to
explain, and needs no extra library.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .ai import cosine, get_ai
from .retrieval import mean_vector


@dataclass
class Group:
    items: list = field(default_factory=list)
    vectors: list = field(default_factory=list)
    centroid: np.ndarray | None = None

    def add(self, item, vec) -> None:
        self.items.append(item)
        self.vectors.append(vec)
        self.centroid = mean_vector(self.vectors)


def group_questions(questions: list, threshold: float | None = None) -> list[Group]:
    threshold = get_ai().thresholds.group_min if threshold is None else threshold
    groups: list[Group] = []
    for q in sorted(questions, key=lambda q: q.created_at):
        best, best_s = None, 0.0
        for g in groups:
            s = cosine(g.centroid, q.embedding)
            if s > best_s:
                best, best_s = g, s
        if best is not None and best_s >= threshold:
            best.add(q, q.embedding)
        else:
            g = Group()
            g.add(q, q.embedding)
            groups.append(g)
    return groups
