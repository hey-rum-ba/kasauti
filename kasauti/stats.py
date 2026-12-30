"""Small-sample statistics, in plain Python."""
import random
from math import comb, sqrt


def wilson(k, n, z=1.96):
    """95% confidence interval for a rate."""
    if not n:
        return (0.0, 0.0)
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, mid - half), min(1.0, mid + half))


def mcnemar(b, c):
    """Exact two-sided p-value for paired yes/no results: b and c count the pairs that disagree each way."""
    n = b + c
    if not n:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def rate(k, n):
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "lo": lo, "hi": hi}


def clustered(groups, draws=2000, seed=27):
    """Rate with a 95% interval when the same fact is asked many times.

    groups: list of (k, n), one per fact. Whole facts are resampled, because eight questions about one rule are not eight
    independent tests. The seed is fixed, so the interval is the same on every machine.
    """
    k, n = sum(a for a, _ in groups), sum(b for _, b in groups)
    if not n:
        return {"k": 0, "n": 0, "rate": 0.0, "lo": 0.0, "hi": 0.0}
    if k in (0, n):                                   # resampling can't show doubt about 0% or 100%, so count facts, not questions
        lo, hi = wilson(0 if k == 0 else len(groups), len(groups))
        return {"k": k, "n": n, "rate": k / n, "lo": lo, "hi": hi}
    rng, got = random.Random(seed), []
    for _ in range(draws):
        pick = [groups[int(rng.random() * len(groups))] for _ in groups]
        got.append(sum(a for a, _ in pick) / sum(b for _, b in pick))
    got.sort()
    return {"k": k, "n": n, "rate": k / n, "lo": got[int(0.025 * draws)], "hi": got[int(0.975 * draws) - 1]}
