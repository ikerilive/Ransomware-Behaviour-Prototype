"""Safe test-file scenarios. NOT malware. Never encrypts data.

A scenario can only create/modify/rename/remove synthetic files that it created
inside a new directory within the fixed project sandbox.
"""
from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from .paths import check_owned_file, safe_experiment_dir, verify_workspace
from .storage import Store


class ScenarioRunner:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()
        self._lock = threading.RLock()
        self._worker: threading.Thread | None = None
        self._message = "Ready."
        self._last_run_id: str | None = None
        self._last_finished_at: float = 0.0

    @property
    def running(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    @property
    def message(self) -> str:
        return self._message

    @property
    def last_run_id(self) -> str | None:
        return self._last_run_id

    def run(self, kind: str, count: int = 36, delay: float = 0.06, async_run: bool = True) -> str:
        if kind not in {"normal", "benign_bulk", "ransomware_like"}:
            raise ValueError("Unsupported scenario type.")
        if not isinstance(count,int) or not 5 <= count <= 80:
            raise ValueError("Sample count must be between 5 and 80.")
        if not 0.005 <= float(delay) <= 1.0:
            raise ValueError("Delay must be between 0.005 and 1 second.")
        with self._lock:
            if self.running:
                raise RuntimeError("A test scenario is already running.")
            # Keep consecutive labelled runs apart so an 8-second detector window
            # cannot accidentally mix the end of one run with the start of another.
            remaining = 8.5 - (time.time() - self._last_finished_at)
            if remaining > 0:
                raise RuntimeError(f"Allow the monitor to settle for {remaining:.1f} more seconds between runs.")
            verify_workspace()
            prefix = "R" if kind == "ransomware_like" else "B"
            run_id = prefix + "_" + uuid.uuid4().hex[:10]
            run_dir = safe_experiment_dir(run_id)
            self._last_run_id = run_id
            label = "ransomware_like" if kind == "ransomware_like" else "normal"
            self.store.begin_experiment(run_id,kind,label,time.time(),f"count={count};delay={delay}")
            self._message = f"Running {kind.replace('_',' ')} ({run_id})..."
            def task():
                status = "complete"
                details = f"count={count};delay={delay}"
                try:
                    if kind == "normal":
                        self._normal(run_dir,min(count,8),max(delay,0.18))
                    elif kind == "benign_bulk":
                        self._benign_bulk(run_dir,count,delay)
                    else:
                        self._ransomware_like(run_dir,count,delay)
                    self._message = f"Finished {kind.replace('_',' ')} ({run_id})."
                except Exception as exc:
                    status = "error"
                    details += f";error={type(exc).__name__}:{exc}"
                    self._message = f"Scenario failed safely: {type(exc).__name__}: {exc}"
                finally:
                    # Allow a short time for the polling observer to record final modifications.
                    time.sleep(0.25)
                    self.store.end_experiment(run_id,time.time(),status,details)
                    self._last_finished_at = time.time()
            if async_run:
                self._worker = threading.Thread(target=task,daemon=True,name=f"test-scenario-{run_id}")
                self._worker.start()
            else:
                task()
            return run_id

    @staticmethod
    def _create(path: Path, run_dir: Path, text: str) -> None:
        check_owned_file(path,run_dir)
        path.write_text(text,encoding="utf-8")

    @staticmethod
    def _append(path: Path, run_dir: Path, text: str) -> None:
        check_owned_file(path,run_dir)
        with path.open("a",encoding="utf-8") as f:
            f.write(text)

    @staticmethod
    def _rename(src: Path, dest: Path, run_dir: Path) -> None:
        check_owned_file(src,run_dir)
        check_owned_file(dest,run_dir)
        if dest.exists():
            raise RuntimeError("Refusing to overwrite a test file.")
        src.rename(dest)

    @staticmethod
    def _delete(path: Path, run_dir: Path) -> None:
        check_owned_file(path,run_dir)
        path.unlink(missing_ok=True)

    def _normal(self, run_dir: Path, count: int, delay: float) -> None:
        for i in range(count):
            doc=run_dir / f"normal_doc_{i:03d}.txt"
            self._create(doc,run_dir,f"Harmless ordinary document {i}\n")
            time.sleep(delay)
            if i % 2 == 0:
                self._append(doc,run_dir,"A normal edit has been made.\n")
                time.sleep(delay)

    def _benign_bulk(self, run_dir: Path, count: int, delay: float) -> None:
        # Bulk creation is legitimate; it should not be classified from rate alone.
        for i in range(count):
            doc=run_dir / f"backup_copy_{i:03d}.txt"
            self._create(doc,run_dir,"Harmless bulk file copy simulation.\n")
            time.sleep(delay)

    def _ransomware_like(self, run_dir: Path, count: int, delay: float) -> None:
        # Deliberately avoids encryption, propagation, persistence or accessing user files.
        documents=[]
        for i in range(count):
            doc=run_dir / f"sample_{i:03d}.txt"
            self._create(doc,run_dir,f"Synthetic test content {i}. Safe demo only.\n")
            documents.append(doc)
            time.sleep(delay)
        for doc in documents:
            self._append(doc,run_dir,"Harmless simulated bulk modification.\n")
            time.sleep(delay)
        new_documents=[]
        for doc in documents:
            dest=doc.with_suffix(".demo")
            self._rename(doc,dest,run_dir)
            new_documents.append(dest)
            time.sleep(delay)
        for doc in new_documents[:max(3,count//4)]:
            self._delete(doc,run_dir)
            time.sleep(delay)
