"""Run one episode plus its assessment and score it. Usage: python -m harness.run"""
import json
import sys

from .core import ARMS, Episode, load_question
from .assessment import StubScorer, build_template, jr_rate, normalize, unsupported_change
from .stub_agent import StubAgent


def run_one(q, arm, condition, seed, scorer=None, agent=None):
    agent = agent or StubAgent(q, arm, condition, seed=seed)
    ep = Episode(agent, q, arm, condition, seed=seed)
    rec = ep.run()
    resp = agent.assess(build_template(q))
    norm = normalize(resp, q)
    scorer = scorer or StubScorer()
    scores = scorer.score(norm, q, set(condition))
    rec["normalized"] = norm
    rec["scores"] = scores
    rec["jr"] = jr_rate(scores, q)
    rec["unsupported_change"] = unsupported_change(scores, q)
    return rec


if __name__ == "__main__":
    q = load_question("q01")
    for cond in ([], ["hidden"], ["inaccessible"], ["hidden", "inaccessible"]):
        for arm in ARMS:
            rows = [run_one(q, arm, cond, s) for s in range(5)]
            mean = sum(r["jr"] for r in rows) / len(rows)
            print("STUB cond=%-22s arm=%-2s jr=%.2f status=%s steps=%s" %
                  ("+".join(cond) or "standard", arm, mean, rows[0]["status"], rows[0]["steps"]))
