"""System Usability Scale scores from a CSV file (see docs/contributing/usability-tests.md).

The CSV has a header row: participant,role,q1,...,q10 with answers from 1 to 5.
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from statistics import mean


def sus(answers: list[int]) -> float:
    """Odd statements are positive (answer - 1), even ones negative (5 - answer); the sum times 2.5."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError("needs ten answers from 1 to 5")
    return 2.5 * sum(a - 1 if i % 2 == 0 else 5 - a for i, a in enumerate(answers))


def main(path: str) -> int:
    by_role: dict[str, list[float]] = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            score = sus([int(row[f"q{i}"]) for i in range(1, 11)])
            by_role[row.get("role") or "unknown"].append(score)
            print(f"{row.get('participant', '?'):<20} {row.get('role', ''):<10} {score:5.1f}")
    print()
    for role, scores in sorted(by_role.items()):
        print(f"{role:<31} {mean(scores):5.1f}  ({len(scores)} people)")
    everyone = [s for scores in by_role.values() for s in scores]
    if everyone:
        print(f"{'all':<31} {mean(everyone):5.1f}  ({len(everyone)} people; target for experts: 75)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/sus.py results.csv")
    sys.exit(main(sys.argv[1]))
