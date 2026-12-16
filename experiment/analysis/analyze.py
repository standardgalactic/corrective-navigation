"""Paired analysis for the delayed-correction protocol. Standard library only.

rows: list of dicts with keys question, arm, repeat, value (the primary outcome per episode).
"""
import math
import random


def question_means(rows, arm):
    acc = {}
    for r in rows:
        if r["arm"] == arm:
            acc.setdefault(r["question"], []).append(r["value"])
    return {q: sum(v) / len(v) for q, v in acc.items()}


def paired_diff(rows, a, b):
    ma, mb = question_means(rows, a), question_means(rows, b)
    qs = sorted(set(ma) & set(mb))
    return {q: ma[q] - mb[q] for q in qs}


def boot_ci(rows, a, b, reps=4000, alpha=0.05, seed=0):
    """Clustered bootstrap over questions. Each sampled question keeps all arms and repeats,
    which is why the per-question mean difference is resampled as a unit."""
    d = paired_diff(rows, a, b)
    qs = sorted(d)
    n = len(qs)
    if n < 2:
        return {"n_questions": n, "estimate": sum(d.values()) / max(n, 1), "lo": None, "hi": None}
    rng = random.Random(seed)
    est = sum(d.values()) / n
    draws = sorted(sum(d[rng.choice(qs)] for _ in range(n)) / n for _ in range(reps))
    lo = draws[int(alpha / 2 * reps)]
    hi = draws[int((1 - alpha / 2) * reps) - 1]
    return {"n_questions": n, "estimate": est, "lo": lo, "hi": hi}


def majority_success(values, threshold=1.0):
    """Strict majority of repeats succeed; ties count as failure. A repeat succeeds when its
    value reaches threshold (every true dependent justified, for the narrow binary endpoint)."""
    wins = sum(1 for v in values if v >= threshold)
    return wins * 2 > len(values)


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p from the discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def mcnemar_from_rows(rows, a, b):
    per = {}
    for r in rows:
        if r["arm"] in (a, b):
            per.setdefault((r["question"], r["arm"]), []).append(r["value"])
    qs = sorted({q for q, _ in per})
    bb = cc = 0
    for q in qs:
        if (q, a) in per and (q, b) in per:
            sa, sb = majority_success(per[(q, a)]), majority_success(per[(q, b)])
            bb += sa and not sb
            cc += sb and not sa
    return {"a_only": bb, "b_only": cc, "p": mcnemar_exact(bb, cc)}


def halfwidth_sim(n_q, n_rep, sd_q, sd_rep, reps=500, seed=0):
    """Expected 95 percent interval half-width on a question-averaged difference when the
    between-question sd of the true difference is sd_q and the run-to-run sd of an episode
    difference is sd_rep. Inputs come from the pilot. No effect size is assumed."""
    rng = random.Random(seed)
    hw = []
    for _ in range(reps):
        d = []
        for _q in range(n_q):
            true = rng.gauss(0, sd_q)
            d.append(sum(true + rng.gauss(0, sd_rep) for _ in range(n_rep)) / n_rep)
        m = sum(d) / n_q
        s = math.sqrt(sum((x - m) ** 2 for x in d) / (n_q - 1))
        hw.append(1.96 * s / math.sqrt(n_q))
    return sum(hw) / len(hw)
