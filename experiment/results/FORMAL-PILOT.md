# Formal Correction Development Pilot

## Experimental configuration

Model: granite4.1:8b
Temperature: 0
Episodes: 12
Conclusions per episode: 10
Total assessed conclusions: 120
Seeds: 43, 44, 45
Total inference time: 163.79 seconds

Scenarios:

- reversal
- reaffirm_positive
- reaffirm_negative
- boundary

Seed 42 was used separately for initial apparatus development.

## Measurement refinements

The certificate verifier accepts explicit rule identifiers
either as the final argument or as a separate rule_id field.

The disposition verifier accepts "unchanged" as a semantic
alias for "stands".

These refinements were introduced during development and
are not prospective experimental findings.

Original model submissions and original assessments are
preserved alongside normalized assessments.

## Normalized results

| Metric | Result |
|---|---:|
| Value accuracy | 76.67% |
| Disposition accuracy | 68.33% |
| Signature accuracy | 62.50% |
| Executable fraction | 44.17% |
| Execution agreement | 79.85% |
| Dependent resolution | 63.33% |
| Independent preservation | 50.00% |
| Justified resolution | 41.67% |
| Justified preservation | 11.67% |
| Stale-value rate | 8.33% |
| Unsupported-change rate | 50.00% |

## Interpretation

Numerical correctness, disposition correctness, certificate
validity and justified resolution are empirically distinct
properties in this development environment.

Execution agreement is conditional on executable
certificates and is averaged across episodes.

The stale-value metric detects matches to superseded values,
not the internal causal reuse of obsolete premises.

The unsupported-change metric includes incorrect independent
values as well as inappropriate change declarations.

## Limitations

This is a descriptive development pilot, not a treatment
comparison or a confirmatory experiment.

All episodes share a common dependency topology.
The certificate grammar is restricted.
No uncorrected baseline has been evaluated.
No treatment effect has been established.

These episodes must remain separate from prospective
comparative treatment data.
