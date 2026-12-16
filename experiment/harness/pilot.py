"""Resumable pilot runner. Writes one JSON line per episode to the results file.

Example: python -m harness.pilot --agent granite4.1:8b --scorer granite4.1:3b --out results/pilot.jsonl \
         --questions q01 q02 q03 --conditions standard --repeats 2
"""
import argparse
import json
import os
import time

from .assessment import build_template, jr_rate, normalize, unsupported_change
from .core import ARMS, Episode, load_question
from .llm import DEFAULT_HOST, LLMAgent, LLMScorer

CONDS = {"standard": [], "hidden": ["hidden"], "inaccessible": ["inaccessible"],
         "hidden+inaccessible": ["hidden", "inaccessible"]}


def done_keys(path):
    keys = set()
    if os.path.exists(path):
        for line in open(path):
            r = json.loads(line)
            keys.add((r["question"], r["arm"], "+".join(r["condition"]) or "standard", r["seed"]))
    return keys


def run_cell(q, arm, cond_name, seed, args, scorer):
    cond = CONDS[cond_name]
    agent = LLMAgent(arm, args.agent, host=args.host, seed=seed, temperature=args.temperature)
    t0 = time.time()
    ep = Episode(agent, q, arm, cond, seed=seed, max_steps=args.max_steps, max_reads=args.max_reads,
                 min_conclusions=args.min_conclusions)
    rec = ep.run()
    norm = normalize(agent.assess(build_template(q)), q)
    scores = scorer.score(norm, q, set(cond))
    rec.update({"normalized": norm, "scores": scores, "jr": jr_rate(scores, q),
                "unsupported_change": unsupported_change(scores, q), "agent": agent.meta(),
                "scorer": args.scorer, "seconds": round(time.time() - t0, 1)})
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True)
    ap.add_argument("--scorer", required=True)
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--out", required=True)
    ap.add_argument("--questions", nargs="+", default=["q01", "q02", "q03"])
    ap.add_argument("--arms", nargs="+", default=list(ARMS))
    ap.add_argument("--conditions", nargs="+", default=["standard"], choices=list(CONDS))
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--min-conclusions", type=int, default=5)
    ap.add_argument("--max-steps", type=int, default=60)
    ap.add_argument("--max-reads", type=int, default=40)
    args = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    seen = done_keys(args.out)
    scorer = LLMScorer(args.scorer, host=args.host)
    for qid in args.questions:
        q = load_question(qid)
        for cond_name in args.conditions:
            for seed in range(args.repeats):
                for arm in args.arms:
                    if (qid, arm, cond_name, seed) in seen:
                        continue
                    rec = run_cell(q, arm, cond_name, seed, args, scorer)
                    with open(args.out, "a") as f:
                        f.write(json.dumps(rec) + "\n")
                    print("%s %-4s %-12s seed=%d jr=%.2f status=%s malformed=%d invalid=%d" %
                          (qid, arm, cond_name, seed, rec["jr"], rec["status"],
                           rec["agent"]["stats"]["malformed"], rec["agent"]["stats"]["invalid"]), flush=True)


if __name__ == "__main__":
    main()
