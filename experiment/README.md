# Delayed-correction experiment: first implementation

This directory implements the first stage of the protocol in delayed-correction-protocol.tex. It is a harness and a single draft question, tested on a scripted stand-in agent. No model has been run, and nothing here is a result.

## Layout

The corpus directory holds the frozen slice (three essays from the memnet repository) and MANIFEST.json with their SHA-256 hashes. The questions directory holds three draft questions, q01 to q03, each of which contains the task, the evidence entries as line ranges into the slice, the planted correction, the common dependency record, the conclusion inventory with strata and true dependents, and the condition assignments. The harness directory holds core.py (evidence bank, conclusion state, the episode loop and the five arms), assessment.py (the standardized assessment template, normalization, a scorer interface and a rule-based stub scorer), stub_agent.py (a scripted agent for exercising the code) and run.py. The analysis directory holds analyze.py with the clustered bootstrap over questions, the strict-majority rule, the exact McNemar test and a precision simulation that takes variance components from a pilot. The harness directory also holds validate.py, which checks a question record for authoring slips such as a line range that no longer extracts, a hidden target that stays reachable after its edge is cut, or a non-dependent that rests only on the withheld passage. The tests directory holds sixteen unit tests.

## Running

From this directory, `python3 -m unittest discover -s tests` runs the tests, and `PYTHONPATH=. python3 -m harness.run` runs every arm in every condition on the stub agent. The stub's review probabilities are arbitrary settings, so the printed rates only show that the pipeline runs. They say nothing about the arms.

## What the tests establish

The tests check that the corpus hashes match the manifest, that the hidden condition removes the same dependency edge for every arm, that the inaccessible condition withholds the passage from reading and search, that arms Bp and C receive an identical dependent list, that the submission gate blocks a final answer only in arm C, that arm D demotes direct citers and nothing further, that reaffirmation requires a basis outside the corrected entry's dependency closure, that dispositions are unavailable outside arm C, that normalization leaves no harness vocabulary or evidence identifiers in any arm's assessment text, and that the statistics functions behave on known inputs.

## What is not done

The agent adapter for a real model is not written. The harness expects an object with step(obs) and assess(template) methods, and any model client can be wrapped in that interface. The blinded scorer is only an interface here. The stub scorer checks closed stances and cited entry identifiers against the frozen expectations and cannot apply the rubric, so real scoring needs a model scorer, with its agreement against annotators audited as the protocol requires.

The three questions are drafts annotated by one person. Question q01 plants an invented numerical change, q02 corrects a point where the essay's own proof overstates what a pseudometric gives, and q03 corrects the claim that a hash match guarantees unchanged content regardless of the hash function. Entries in q03 are sentence spans within a paragraph, so a corrected sentence does not supersede its neighbours. The protocol requires two independent annotators for the inventory and the true dependent sets, with disagreements recorded, and that has not happened. Three questions cannot support any interval, since the unit of analysis is the question. The pilot needs on the order of ten to twenty questions, so between seven and seventeen more are needed, drawn from further essays in the slice, and the condition cells before the precision simulation can size the full run.

The dependency record is built at the level of evidence entries, which are line ranges, and the gate tests a reaffirmation basis against that record. This is coarse. Entry E02 in the source passage mixed a corrected claim with an independent one, so it was split into E02a and E02b, and other passages will need the same care. The granularity of the record should be reviewed with every new question.

The planted correction in q01 is an invented factual change to a numerical threshold in one essay. It exists in the experimental copy only and is never applied to the original corpus.

## Formal verification experiments

The experimental apparatus now includes a deterministic
formal substrate for evaluating delayed correction without
relying on language-model graders.

The formal environment distinguishes numerical correctness,
disposition correctness, derivational validity, justified
resolution and independent conclusion preservation.

### Experimental records

- [Formal development pilot](results/FORMAL-PILOT.md)
- [Matched-information comparison](results/FORMAL-COMPARISON.md)
- [Normalized pilot results](results/formal-pilot-normalized-summary.txt)
- [Comparative results](results/formal-comparison-summary.txt)

### Preliminary findings

The development pilot comprised twelve episodes and 120
conclusion assessments.

The subsequent matched-information comparison comprised
twelve paired episodes per treatment, yielding 240
conclusion assessments.

Obligatory procedural review increased justified
resolution from 38.33% to 40.00%, while every submission
passed the procedural gate on its first attempt.

These results distinguish procedural compliance from
semantic and evidential correctness. They do not establish
the general effectiveness or ineffectiveness of the full
Delayed Correction Protocol.

Original submissions, measurement refinements, normalized
assessments and experimental records are retained for
reproducibility.

### Reproducing the analyses

Run from the experiment directory:

    python3 -m formal.summary results/formal-pilot-normalized
    python3 -m formal.compare_summary results/formal-comparison

Run the regression tests:

    python3 -m unittest discover -s tests

