# Data dictionary and evaluation definitions

## SQLite `events`

| Field | Meaning |
| --- | --- |
| `timestamp` | UNIX time (UTC) when a monitored file change was observed |
| `event_type` | `created`, `modified`, `moved` (rename), or `deleted` |
| `file_path` | Sandbox-relative source file path |
| `dest_path` | Sandbox-relative new path for a move/rename, if available |
| `run_id` | `R_*` for a safe suspicious scenario or `B_*` for a benign scenario, otherwise null |
| `session_id` | The running monitor session identifier |
| `extension_changed` | Boolean indicating that a detected rename changed the file suffix |

## `features.csv`

Time windows are 5 seconds by default and are calculated independently within each experimental run. Features include event type counts, extension changes, unique filename stems, total events and events per second. The detector itself uses an overlapping **8-second rolling window**, so evaluation features and live alert timing are deliberately distinct.

## `scenario_results.csv`

Each row represents one **completed** scenario run. A warning associated with that run is a positive prediction. The test scenario's declared label is the ground truth. TP = suspicious labelled run with alert; FP = benign labelled run with alert; TN = benign labelled run without alert; FN = suspicious labelled run without alert.

`Detection rate = TP / (TP + FN)`.

`False-positive rate = FP / (FP + TN)`.

`Detection time` is measured from the scenario's recorded start to its first warning, **not** from the beginning of real malware encryption.

`Files affected before detection` is estimated from distinct file stems in observed modify, move and delete events that occurred by the time of the warning. Renames complicate file identity, so this should be described as an approximation.

## Reliability issues

Avoid reporting percentages without their numerators and denominators. A 100% detection rate based on one scenario run is not persuasive evidence. Repeat scenarios, include difficult benign workloads, and report missed detections and false alarms.
