# Evaluation against the golden set

Run `20261209T191258Z_replay`, mode `replay`, golden set `v0`, 3 documents.
Three documents make this a smoke test, not an accuracy estimate.

## Field accuracy per reading

| Reading | Trade name | Revision date | Hazard code sets | Code recall | Code precision | All fields correct |
| --- | --- | --- | --- | --- | --- | --- |
| final | 3/3 | 3/3 | 3/3 | 1.0 | 1.0 | 3/3 |
| rules | 3/3 | 3/3 | 3/3 | 1.0 | 1.0 | 3/3 |
| llm | 3/3 | 3/3 | 3/3 | 1.0 | 1.0 | 3/3 |

## Routing (final values)

| Field | Correct, auto-accepted | Correct, sent to review | Wrong, sent to review | **Wrong, auto-accepted** |
| --- | --- | --- | --- | --- |
| trade_name | 1 | 2 | 0 | **0** |
| revision_date | 1 | 2 | 0 | **0** |
| hazard_statements | 1 | 2 | 0 | **0** |

Wrong values accepted automatically: **0** (must be 0).

## Review decisions

| Document | needs_review | reasons |
| --- | --- | --- |
| assSDS-120636860.pdf | True | trade_name: text_layer_mismatch |
| assSDS-123006278.pdf | False | - |
| assSDS-128374293.pdf | True | trade_name: text_layer_mismatch |

## Errors

None.
