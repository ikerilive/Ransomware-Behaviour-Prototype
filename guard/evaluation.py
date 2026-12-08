"""Reproducible experiment exports: observed outcomes, never invented results."""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from .paths import DATA_DIR
from .storage import Store, iso_utc

FEATURE_COLUMNS = [
    "run_id","scenario","label","window_start_utc","window_end_utc",
    "create_count","modify_count","rename_count","delete_count",
    "extension_changes","unique_files","total_events","operations_per_second",
]
RESULT_COLUMNS = [
    "run_id","scenario","actual_label","predicted_label","outcome",
    "event_count","first_alert_utc","detection_seconds","files_affected_before_alert",
]


def _write_csv(path: Path, columns: list[str], rows: list[dict[str,Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f,fieldnames=columns,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _file_identity(path: str) -> str:
    # A stable stem is an approximation, not a true filesystem identity.
    return Path(path).stem


def export_evaluation(store: Store | None = None, window_seconds: int = 5,
                      output_dir: Path | None = None) -> dict[str,Any]:
    if window_seconds not in (2,5,8,10):
        raise ValueError("Choose a window of 2, 5, 8 or 10 seconds.")
    store = store or Store()
    output_dir = Path(output_dir or DATA_DIR / "processed")
    feature_rows=[]
    result_rows=[]

    for experiment in store.all_experiments():
        if experiment['status'] != 'complete' or experiment['ended_at'] is None:
            continue
        run_id = experiment['run_id']
        events = [e for e in store.all_experiment_events(run_id)
                  if experiment['started_at'] <= e['timestamp'] <= experiment['ended_at']+1.0]
        bucketed: dict[int,list[dict]] = defaultdict(list)
        for e in events:
            ix = max(0,int((e['timestamp']-experiment['started_at'])//window_seconds))
            bucketed[ix].append(e)
        for ix, window_events in sorted(bucketed.items()):
            counts = Counter(e['event_type'] for e in window_events)
            unique = {_file_identity(e['file_path']) for e in window_events}
            t0 = experiment['started_at'] + ix*window_seconds
            feature_rows.append({
                'run_id':run_id,'scenario':experiment['scenario'],'label':experiment['label'],
                'window_start_utc':iso_utc(t0),'window_end_utc':iso_utc(t0+window_seconds),
                'create_count':counts['created'],'modify_count':counts['modified'],
                'rename_count':counts['moved'],'delete_count':counts['deleted'],
                'extension_changes':sum(int(e['extension_changed']) for e in window_events),
                'unique_files':len(unique),'total_events':len(window_events),
                'operations_per_second':round(len(window_events)/window_seconds,3),
            })

        alerts = [a for a in store.all_alerts_for_run(run_id)
                  if experiment['started_at'] <= a['timestamp'] <= experiment['ended_at']+2.0]
        alert = alerts[0] if alerts else None
        expected_positive = experiment['label'] == 'ransomware_like'
        predicted_positive = alert is not None
        outcome = ('TP' if expected_positive else 'FP') if predicted_positive else ('FN' if expected_positive else 'TN')
        damaged = None
        if alert:
            changed = {_file_identity(e['file_path']) for e in events
                       if e['timestamp'] <= alert['timestamp'] and e['event_type'] in ('modified','moved','deleted')}
            damaged = len(changed)
        result_rows.append({
            'run_id':run_id,'scenario':experiment['scenario'],'actual_label':experiment['label'],
            'predicted_label':'suspicious' if predicted_positive else 'normal',
            'outcome':outcome,'event_count':len(events),
            'first_alert_utc':iso_utc(alert['timestamp']) if alert else '',
            'detection_seconds':round(alert['timestamp']-experiment['started_at'],3) if alert else '',
            'files_affected_before_alert':damaged if damaged is not None else '',
        })

    _write_csv(output_dir/'features.csv',FEATURE_COLUMNS,feature_rows)
    _write_csv(output_dir/'scenario_results.csv',RESULT_COLUMNS,result_rows)
    tally=Counter(r['outcome'] for r in result_rows)
    total_positive=tally['TP']+tally['FN']
    total_negative=tally['TN']+tally['FP']
    detection_rate = tally['TP']/total_positive if total_positive else None
    false_positive_rate = tally['FP']/total_negative if total_negative else None
    times=[r['detection_seconds'] for r in result_rows if r['outcome']=='TP']
    return {
        'completed_experiments':len(result_rows),
        'feature_windows':len(feature_rows),
        'true_positives':tally['TP'],'false_positives':tally['FP'],
        'true_negatives':tally['TN'],'false_negatives':tally['FN'],
        'detection_rate':detection_rate,'false_positive_rate':false_positive_rate,
        'median_detection_seconds':median(times) if times else None,
        'features_path':str(output_dir/'features.csv'),
        'results_path':str(output_dir/'scenario_results.csv'),
    }
