"""Continuously observes the dedicated test folder until explicitly stopped.

Uses standard-library filesystem polling so the prototype works offline on Windows.
Polling is a demonstration-grade event source: extremely fast changes may be missed.
"""
from __future__ import annotations

import os
import importlib.util
import json
from dataclasses import asdict
import queue
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .detector import DetectionConfig, RollingDetector, load_detection_config
from .paths import WORKSPACE_DIR, relative_path, scenario_id_from_path, verify_workspace
from .storage import Store


@dataclass(frozen=True)
class FileStat:
    inode: int
    size: int
    mtime_ns: int


def scan_files(root: Path) -> dict[str, FileStat]:
    """Do not follow symlinks (important for the safe monitored folder)."""
    snapshot: dict[str, FileStat] = {}
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(base) / d).is_symlink()]
        for name in files:
            p = Path(base) / name
            if name == ".guard_demo_sandbox" or p.is_symlink():
                continue
            try:
                stat = p.stat()
                rel = relative_path(p)
            except (OSError, ValueError):
                continue
            if rel:
                snapshot[rel] = FileStat(inode=int(stat.st_ino), size=stat.st_size, mtime_ns=stat.st_mtime_ns)
    return snapshot


def compare_snapshots(old: dict[str, FileStat], new: dict[str, FileStat], ts: float) -> list[dict[str, Any]]:
    """Infer create, modify, delete and rename/move from successive snapshots."""
    old_keys = set(old)
    new_keys = set(new)
    newly_created = set(new_keys - old_keys)
    removed = set(old_keys - new_keys)
    events: list[dict[str, Any]] = []

    # On filesystems with stable inode IDs, infer renames without declaring a delete+create.
    old_by_inode: dict[int, str] = {old[p].inode:p for p in removed if old[p].inode > 0}
    for new_path in sorted(newly_created):
        inode = new[new_path].inode
        previous = old_by_inode.get(inode)
        if previous and previous in removed:
            events.append({"timestamp":ts, "event_type":"moved", "file_path":previous,
                           "dest_path":new_path, "extension_changed":Path(previous).suffix.lower() != Path(new_path).suffix.lower()})
            removed.remove(previous)
            newly_created.remove(new_path)
    for path in sorted(newly_created):
        events.append({"timestamp":ts,"event_type":"created","file_path":path,"dest_path":None,"extension_changed":False})
    for path in sorted(removed):
        events.append({"timestamp":ts,"event_type":"deleted","file_path":path,"dest_path":None,"extension_changed":False})
    for path in sorted(old_keys & new_keys):
        if old[path].mtime_ns != new[path].mtime_ns or old[path].size != new[path].size:
            events.append({"timestamp":ts,"event_type":"modified","file_path":path,"dest_path":None,"extension_changed":False})
    return events


class MonitorService:
    """Single monitoring worker, suitable for both the desktop and Streamlit interface."""
    def __init__(self, store: Store | None = None, poll_interval: float = 0.10,
                 config: DetectionConfig | None = None, backend: str = "auto"):
        self.store = store or Store()
        self.poll_interval = max(float(poll_interval), 0.03)
        self.config = config or load_detection_config()
        if backend == "auto":
            backend = "watchdog" if importlib.util.find_spec("watchdog") else "polling"
        if backend not in ("polling", "watchdog"):
            raise ValueError("backend must be polling, watchdog or auto")
        if backend == "watchdog" and not importlib.util.find_spec("watchdog"):
            raise RuntimeError("The optional watchdog backend is not installed.")
        self.backend_name = backend
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._session_id: str | None = None
        self._last_error: str | None = None
        self._last_snapshot: dict | None = None
        self._last_heartbeat: float | None = None
        self._detector: RollingDetector | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    @property
    def status(self) -> str:
        if self._last_error:
            return "Error"
        return "Monitoring" if self.running else "Stopped"

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def session_id(self) -> str | None:
        return self._session_id

    @property
    def last_snapshot(self) -> dict | None:
        return self._last_snapshot

    @property
    def last_heartbeat(self) -> float | None:
        return self._last_heartbeat

    def start(self) -> str:
        with self._lock:
            if self.running:
                return self._session_id or ""
            root = verify_workspace()
            self._stop = threading.Event()
            self._last_error = None
            self._session_id = f"M_{uuid.uuid4().hex[:12]}"
            self._detector = RollingDetector(self.config)
            baseline = scan_files(root)
            self.store.begin_session(self._session_id, time.time(),
                                     json.dumps({**asdict(self.config),"observer_backend":self.backend_name},sort_keys=True))
            self._thread = threading.Thread(target=self._loop, args=(root,baseline),daemon=True,name="guard-monitor")
            self._thread.start()
            return self._session_id

    def stop(self, timeout: float = 5.0) -> None:
        with self._lock:
            self._stop.set()
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        if thread is not None and thread.is_alive():
            raise RuntimeError("Monitor did not stop in time; see diagnostic status.")

    def _loop(self, root: Path, previous: dict[str, FileStat]) -> None:
        error = None
        try:
            assert self._session_id and self._detector
            if self.backend_name == "watchdog":
                self._watchdog_loop(root)
                return
            while not self._stop.wait(self.poll_interval):
                verify_workspace()
                new = scan_files(root)
                now = time.time()
                self._last_heartbeat = now
                for item in compare_snapshots(previous,new,now):
                    item["session_id"] = self._session_id
                    # The path is sandbox relative; the run ID is never user supplied metadata.
                    item["run_id"] = scenario_id_from_path(item['dest_path'] or item['file_path'])
                    self.store.insert_event(item)
                    self._detector.feed(item)
                previous = new
                self._last_snapshot = self._detector.snapshot(now)
                alert = self._detector.decide(self._session_id,now)
                if alert:
                    self.store.insert_alert(alert)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            self._last_error = error
        finally:
            if self._session_id:
                self.store.end_session(self._session_id,time.time(),error or self._last_error)

    def _watchdog_loop(self, root: Path) -> None:
        """Optional event-driven observer using Watchdog, retaining the same data path."""
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        pending: queue.Queue[dict] = queue.Queue(maxsize=10000)
        service = self

        class Handler(FileSystemEventHandler):
            def on_any_event(self, event):
                if event.is_directory or event.event_type not in ('created','modified','deleted','moved'):
                    return
                src = relative_path(event.src_path)
                dest = relative_path(event.dest_path) if event.event_type == 'moved' else None
                if not src and not dest:
                    return
                event_row = {
                    'timestamp':time.time(),
                    'event_type':event.event_type,
                    'file_path':src or dest,
                    'dest_path':dest,
                    'extension_changed':bool(dest and src and Path(src).suffix.lower() != Path(dest).suffix.lower()),
                }
                try:
                    pending.put_nowait(event_row)
                except queue.Full:
                    # Do not silently trust a run with lost monitoring evidence.
                    service._last_error = "Watchdog event queue overflow; run is not reliable."
                    service._stop.set()

        observer=Observer()
        observer.schedule(Handler(),str(root),recursive=True)
        observer.start()
        try:
            while not self._stop.wait(0.1):
                verify_workspace()
                self._last_heartbeat=time.time()
                processed=0
                while processed < 500:
                    try: row=pending.get_nowait()
                    except queue.Empty: break
                    row['session_id']=self._session_id
                    row['run_id']=scenario_id_from_path(row.get('dest_path') or row['file_path'])
                    self.store.insert_event(row)
                    self._detector.feed(row)
                    processed+=1
                now=time.time()
                self._last_snapshot=self._detector.snapshot(now)
                alert=self._detector.decide(self._session_id,now)
                if alert:
                    self.store.insert_alert(alert)
            # Flush any events still pending after a normal stop.
            while True:
                try: row=pending.get_nowait()
                except queue.Empty: break
                row['session_id']=self._session_id
                row['run_id']=scenario_id_from_path(row.get('dest_path') or row['file_path'])
                self.store.insert_event(row)
        finally:
            observer.stop()
            observer.join(timeout=4)


if __name__ == "__main__":
    from .paths import setup_workspace
    setup_workspace()
    service = MonitorService()
    service.start()
    print("Monitoring the safe project folder. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
            if service.last_error:
                raise RuntimeError(service.last_error)
    except KeyboardInterrupt:
        pass
    finally:
        service.stop()
