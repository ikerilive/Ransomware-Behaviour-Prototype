# File Behaviour Guard

**Runnable final-year cybersecurity prototype:** Ransomware Detection Using File Behaviour Analysis.

This application **does not run ransomware**. It continuously monitors a designated test folder, records file activity, groups recent events into a rolling time window and raises a **suspicious ransomware-like behaviour** alert when several indicators appear together. It includes harmless synthetic test scenarios and exports the results for a thesis.

> **This is an educational proof of concept, not antivirus or ransomware protection.** The tests use simulated file operations rather than real malware. Do not deploy the prototype as a security product.

## Quick start on Windows — no pip installation required

1. Extract the ZIP file to a normal folder, for example `Documents\Ransomware_Behaviour_Prototype`.
2. Install **Python 3.10 or later** from [python.org](https://www.python.org/downloads/), making sure Python and Tkinter are available. On most standard Windows installations, Tkinter is included.
3. Double-click **`run_windows.bat`**. Alternatively, open the project folder in VS Code and run `python app.py`.
4. Click **Start monitoring**. The observer will keep running while the application is open, without repeatedly clicking Scan.
5. Click **Normal editing** or **Benign bulk file activity** to check that ordinary file operations are recorded without automatically producing a warning.
6. Click **Simulate ransomware-like behaviour (safe)**. The simulator will create, modify and rename only its own synthetic files inside the test folder. The observer should show the activity and, if the event pattern passes the rule, raise a warning.
7. Click **Export thesis results (CSV)** to create two files under `data\processed\`.
8. Click **Stop monitoring** when finished.

The monitor starts when you click Start and continues in its own worker thread until you click Stop or close the desktop application. **It is not an automatically-starting Windows Service.** This is the explicit design choice for a controlled final-year experiment.

## Optional Streamlit dashboard

The included `streamlit_dashboard.py` is a web-based interface to the **same** monitoring and evaluation modules. It needs extra packages and an internet connection for installation (unless they are already installed).

1. Run `install_optional_dashboard.bat` to install Watchdog, Streamlit and scikit-learn.
2. Run `run_streamlit.bat` to launch the Streamlit dashboard.
3. Click Start monitoring in the browser. Keep the Streamlit server process running while you expect monitoring to continue.

If the optional `watchdog` package is installed, the monitor uses its event-driven file observer. Otherwise, it uses a standard-library polling observer. This fallback is a practical way to keep the desktop version runnable even without third-party packages. **Polling can miss very rapid changes between scans**, and neither mode is production-ready endpoint monitoring.

The Streamlit interface has been syntax checked but the Streamlit server could not be started in the build environment because that third-party package was not available. The desktop interface and core simulation were tested separately.

## What gets monitored and where?

The **only watched folder** is:

`test_environment/test_files/`

Its marker file is `.guard_demo_sandbox`. The application refuses to run test scenarios if the marker or test boundary is missing or changed. Every experimental scenario creates its own fresh directory under:

`test_environment/test_files/experiments/<run_id>/`

The simulator never accesses personal documents, encrypts files, calls remote services, installs persistence mechanisms or modifies files outside its own new test-run directory. Do not place important files inside the test folder; it is an experimental workspace.

## System overview

```mermaid
flowchart LR
  A[Start monitoring] --> B[Continuous test-folder observer]
  B --> C[SQLite event log]
  C --> D[Rolling 8-second behavioural features]
  D --> E{Multiple suspicious indicators?}
  E -- Yes --> F[Store alert and display warning]
  E -- No --> G[Continue watching]
  F --> G
  H[Normal synthetic tests] --> B
  I[Safe ransomware-like simulator] --> B
  C --> J[Thesis evaluation export]
  F --> J
```

The core detector intentionally requires **multiple indicators**: at least 18 recent events, at least 9 distinct observed file paths, at least 4 modification events, and at least 5 rename events **or** 5 deletion events in an 8-second rolling window. These default thresholds are read from `config/detector_config.json` at the start of each monitoring session. They support demonstration; they are **not scientifically validated cutoffs**, and should be evaluated against more varied benign activity before making broader claims. The exact settings are stored in the monitor session record for traceability.

## Output files

- `data/raw/events.sqlite3`: SQLite database storing sessions, raw file events, run metadata, and alerts.
- `data/processed/features.csv`: one row per observed time window within a completed experiment, using a 5-second analysis window by default.
- `data/processed/scenario_results.csv`: each completed benign or synthetic ransomware-like run, with its observed outcome, first warning time, and approximate files affected before the alert.

Do not interpret `detection_rate` or `false_positive_rate` as real-world ransomware detection capability. They measure the supplied safe experiments only; results with only one or two runs are preliminary and have very high uncertainty.

## Command-line usage (headless)

From inside the project folder:

```shell
python -m guard.cli init
python -m guard.cli demo --scenario normal
python -m guard.cli demo --scenario benign_bulk
python -m guard.cli demo --scenario ransomware_like
python -m guard.cli evaluate
python -m unittest discover -s tests -v
```

To leave the monitor watching your test directory without launching the dashboard:

```shell
python -m guard.cli monitor
```

Press `Ctrl+C` to stop. You can add or edit harmless files in the test folder while the monitor is running.

An **optional** machine-learning comparison is available after collecting **at least three completed normal and three completed ransomware-like runs** and installing scikit-learn:

```shell
python -m guard.cli evaluate
python -m guard.cli ml
```

The model uses a **grouped train/test split by experimental run**, not random individual time windows, to reduce leakage. This experiment is not part of the live detection path. It is a small comparison, and not a validated real-malware detector.

## Tests and limitations

The core implementation has automated tests for file-event inference, the rolling detector, the benign bulk-copy rule, SQLite storage, experiment path validation and an end-to-end safe simulation. Run the full suite:

```shell
python -m unittest discover -s tests -v
```

Known limitations are important for the thesis:

* The polling observer may miss file changes that occur entirely between scans. Watchdog, when installed, provides event-driven monitoring but can still produce duplicate or platform-specific events.
* The `unique_files` detector variable counts observed file paths; a rename can change the path of the same physical file. The evaluation script uses filename stems as a limited approximation for files affected before detection.
* A synthetic simulator cannot reproduce every ransomware family's behaviour or evasion logic.
* A benign bulk-rename operation or other unusual legitimate workload may still trigger an alert. False positives must be measured, not ignored.
* The application is only active while its desktop process (or optional Streamlit server process) continues running.
* This implementation does **not** isolate processes, kill suspected malware, quarantine files or restore encrypted data.
* The core monitor records only the marked test folder, not the entire computer.

## Suggested thesis evidence to collect

Include screenshots of the interface before and after monitoring starts; screenshots of the event and alert tables; the exported `features.csv` and `scenario_results.csv`; results from repeated benign and suspicious experiments; and the exact Python/version and configuration used. Chapter 4 should describe the implementation **actually completed**. Chapter 5 should report results generated by your own test runs, not expected values.

See `docs/ASSESSMENT_EVIDENCE.md` for a mapping to the reliability, ethics and process rubric.
