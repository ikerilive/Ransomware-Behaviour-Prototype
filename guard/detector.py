"""Interpretable rolling-window detector, intentionally *not* a malware identifier."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass
import json
from pathlib import Path
import time


@dataclass(frozen=True)
class DetectionConfig:
    window_seconds: float = 8.0
    minimum_events: int = 18
    minimum_unique_files: int = 9
    minimum_modifies: int = 4
    minimum_renames: int = 5
    minimum_deletes: int = 5
    cooldown_seconds: float = 15.0


def load_detection_config() -> DetectionConfig:
    """Load documented experiment thresholds from a local JSON file."""
    from .paths import PROJECT_DIR
    filename = PROJECT_DIR / "config" / "detector_config.json"
    if not filename.exists():
        return DetectionConfig()
    raw = json.loads(filename.read_text(encoding="utf-8"))
    defaults = DetectionConfig()
    values = {key:raw.get(key,getattr(defaults,key)) for key in defaults.__dataclass_fields__}
    config = DetectionConfig(**values)
    if not 1 <= config.window_seconds <= 120 or not 0 <= config.cooldown_seconds <= 3600:
        raise ValueError("Invalid window or cooldown in detector_config.json")
    if any(getattr(config,key)<1 for key in ('minimum_events','minimum_unique_files','minimum_modifies','minimum_renames','minimum_deletes')):
        raise ValueError("Detection thresholds must be at least 1")
    return config


class RollingDetector:
    def __init__(self, config: DetectionConfig | None = None):
        self.config = config or DetectionConfig()
        self._events: deque[dict] = deque()
        self._last_alert_by_run: dict[str,float] = {}

    def feed(self, event: dict) -> None:
        self._events.append(event)
        self._prune(event['timestamp'])

    def _prune(self, now: float) -> None:
        while self._events and self._events[0]['timestamp'] < now - self.config.window_seconds:
            self._events.popleft()

    def snapshot(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        self._prune(now)
        records = list(self._events)
        type_counts = Counter(r['event_type'] for r in records)
        paths = {r['file_path'] for r in records}
        run_counts = Counter(r.get('run_id') for r in records if r.get('run_id'))
        common_run = run_counts.most_common(1)[0][0] if run_counts else None
        n = len(records)
        return {
            'timestamp': now,
            'event_count': n,
            'create_count': type_counts['created'],
            'modify_count': type_counts['modified'],
            'rename_count': type_counts['moved'],
            'delete_count': type_counts['deleted'],
            'extension_change_count': sum(int(bool(r.get('extension_changed'))) for r in records),
            'unique_files': len(paths),  # unique observed paths; not guaranteed stable file identities
            'operations_per_second': round(n / self.config.window_seconds, 2),
            'dominant_run_id': common_run,
        }

    def decide(self, session_id: str, now: float | None = None) -> dict | None:
        x = self.snapshot(now)
        c = self.config
        if x['event_count'] < c.minimum_events or x['unique_files'] < c.minimum_unique_files:
            return None
        # Require multiple indicators. A bulk file copy alone must not count as a positive.
        suspicious_mix = (
            x['modify_count'] >= c.minimum_modifies and
            (x['rename_count'] >= c.minimum_renames or x['delete_count'] >= c.minimum_deletes)
        )
        if not suspicious_mix:
            return None
        score = sum((
            x['event_count'] >= c.minimum_events,
            x['unique_files'] >= c.minimum_unique_files,
            x['modify_count'] >= c.minimum_modifies,
            x['rename_count'] >= c.minimum_renames,
            x['delete_count'] >= c.minimum_deletes,
            x['extension_change_count'] >= 4,
        ))
        run_key = x['dominant_run_id'] or '__unlabelled__'
        ts = x['timestamp']
        if ts - self._last_alert_by_run.get(run_key, -1e10) < c.cooldown_seconds:
            return None
        self._last_alert_by_run[run_key] = ts
        return {
            'timestamp':ts,
            'session_id':session_id,
            'run_id':x['dominant_run_id'],
            'level':'SUSPICIOUS ACTIVITY',
            'score':score,
            'reason':'Unusually frequent file modifications together with renaming or deletion across many paths.',
            'summary':x,
        }
