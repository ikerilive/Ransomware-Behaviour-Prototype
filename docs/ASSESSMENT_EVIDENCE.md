# Evidence to support Chapter 3's Excellent-grade implementation criteria

This note connects the working code to the thesis grading rubric. It is not a claim that the prototype is already production reliable.

## Criterion 3.1: Reliability of work

* The monitoring worker is separated from the user interface (`guard/monitor.py` and `app.py`).
* Raw events are stored with timestamps, session IDs and, where appropriate, scenario run IDs (`guard/storage.py`).
* The detector uses a documented rolling window and transparent thresholds (`guard/detector.py`).
* Benign copying and simulated ransomware-like operations are both tested; a high event count alone is insufficient for an alert.
* Tests cover event inference, the detector, storage, safety and the full synthetic scenario (`tests/`).
* `guard/evaluation.py` exports observed results and does not fabricate observations.

**Evidence to capture in the thesis:** the test command output, test environment details, source version, experiment log, exported CSV, screenshots of warnings and false-positive testing.

## Criterion 3.2: Ethicalness

* Only synthetic files under the fixed project sandbox are used by scenarios.
* Every test creates its own new directory; operations on symlinks or paths outside it are rejected.
* The simulator does not encrypt data, access credentials, spread to other systems or install persistence.
* Path strings in the database are relative to the experimental sandbox where possible.
* The user must explicitly start monitoring and can stop it; there is no hidden service installation.
* The interface and reports say **ransomware-like activity**, not a confirmed infection.

**Evidence to capture in the thesis:** screenshots of the sandbox marker, test corpus, safety checks, code excerpts for boundary validation, and a discussion of what the simulator cannot represent.

## Criterion 3.3: Process management and goal orientation

The project is best demonstrated using an evidence-driven sequence: monitor, raw log, benign baseline, safe simulator, feature extraction, detection, interface, evaluation, optional classifier. Each component can be tested independently.

The supervisor asked whether the system is a one-off scan or keeps running. The documented decision is **manual launch followed by continuous background monitoring**. This fits early-warning intent without making the academic prototype into a production Windows Service.

**Evidence to capture in the thesis:** date-stamped progress notes, Git commits, supervisor comments, changed decisions with reasons, tested milestones, and a record of unresolved limitations.

## Practical caveat

No experiment involving real ransomware is included. The software can demonstrate the hypothesis in a controlled environment; it does not establish protection against real malware or organisational-scale deployments.
