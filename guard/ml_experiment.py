"""Optional grouped-run model comparison; not part of live protection.

Requires scikit-learn. Uses complete run IDs as groups, never random individual
window splitting. Refuses to train when data are insufficient.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .evaluation import export_evaluation
from .paths import DATA_DIR

FEATURES = ["create_count", "modify_count", "rename_count", "delete_count",
            "extension_changes", "unique_files", "operations_per_second"]


def train_optional_model(feature_csv: Path | None = None) -> dict:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score
    from sklearn.model_selection import GroupShuffleSplit
    from sklearn.preprocessing import LabelEncoder

    path = Path(feature_csv or DATA_DIR/'processed'/'features.csv')
    if not path.exists():
        export_evaluation()
    with path.open(newline='',encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    groups = {label:{r['run_id'] for r in rows if r['label']==label}
              for label in ('normal','ransomware_like')}
    if min(map(len,groups.values())) < 3:
        raise ValueError("Collect at least 3 complete normal and 3 complete ransomware-like runs before comparing models.")
    # Explicit per-class run splitting maintains both labels in the training and test sets.
    seed=42
    train_runs=set(); test_runs=set()
    import random
    rng=random.Random(seed)
    for ids in groups.values():
        ordered=sorted(ids)
        rng.shuffle(ordered)
        n_test=max(1,round(len(ordered)*0.3))
        test_runs.update(ordered[:n_test]); train_runs.update(ordered[n_test:])
    train=[r for r in rows if r['run_id'] in train_runs]
    test=[r for r in rows if r['run_id'] in test_runs]
    X_train=[[float(r[k]) for k in FEATURES] for r in train]
    y_train=[int(r['label']=='ransomware_like') for r in train]
    X_test=[[float(r[k]) for k in FEATURES] for r in test]
    y_test=[int(r['label']=='ransomware_like') for r in test]
    if not X_train or not X_test or len(set(y_train))!=2 or len(set(y_test))!=2:
        raise ValueError("Dataset is not sufficiently varied for a defensible grouped comparison.")
    model=RandomForestClassifier(n_estimators=80,max_depth=5,random_state=seed,class_weight='balanced')
    model.fit(X_train,y_train)
    preds=model.predict(X_test)
    return {
        'training_runs':len(train_runs),'testing_runs':len(test_runs),
        'training_windows':len(train),'testing_windows':len(test),
        'precision':float(precision_score(y_test,preds,zero_division=0)),
        'recall':float(recall_score(y_test,preds,zero_division=0)),
        'f1':float(f1_score(y_test,preds,zero_division=0)),
        'confusion_matrix':confusion_matrix(y_test,preds,labels=[0,1]).tolist(),
        'disclaimer':'Performance on safe, simulated file events only; not validation against real ransomware.',
    }
