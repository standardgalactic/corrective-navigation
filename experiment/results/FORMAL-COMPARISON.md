# Matched-Information Formal Correction Comparison

## Configuration

Model: granite4.1:8b
Temperature: 0
Seeds: 101, 102, 103
Scenarios: reversal, reaffirm_positive,
           reaffirm_negative, boundary

Matched pairs: 12
Total episodes: 24
Total conclusion assessments: 240

Both arms received identical evidence, corrections,
original inventories and discovered dependency lists.

Arm Bp received a review reminder.
Arm C received an obligatory review instruction,
explicit review declarations and a procedural
submission gate.

Seed 100 was excluded as an implementation smoke test.

## Results

| Metric | Bp | C |
|---|---:|---:|
| Dependent resolution | 53.33% | 56.67% |
| Independent preservation | 8.33% | 10.00% |
| Justified resolution | 38.33% | 40.00% |
| Justified preservation | 1.67% | 3.33% |
| Stale-value rate | 10.00% | 10.00% |
| Unsupported-change rate | 91.67% | 90.00% |

Primary endpoint: justified resolution.

Paired outcomes:
C greater than Bp: 1
C equal to Bp: 11
C less than Bp: 0

Descriptive paired sign-test p-value: 1.0

## Procedural compliance

Arm C first-attempt gate acceptance: 100%.
Arm C final gate acceptance: 100%.

Both arms required exactly twelve inference calls.
No gate-triggered retries occurred.

Mean inference time:
Bp: 13.61 seconds
C: 15.08 seconds

## Interpretation

The minimal procedural review intervention produced
little observed improvement over a matched-information
review reminder.

Procedural acceptance did not establish semantic
correctness or justified resolution.

The primary endpoint improved by one conclusion
out of sixty assessed dependent conclusions.

## Limitations

This is a small descriptive paired experiment.
All worlds share a common dependency topology.
Scenario groups reuse numerical seeds.

The gate checks procedural completeness rather than
active-premise admissibility or derivational validity.

Hidden and inaccessible dependency conditions have
not been evaluated.

The results do not establish statistical equivalence
or the general ineffectiveness of obligatory review.

The full Delayed Correction Protocol has not yet
been experimentally evaluated.
