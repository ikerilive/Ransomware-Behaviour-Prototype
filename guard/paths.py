"""Safe workspace locations and non-negotiable simulation boundaries."""
from __future__ import annotations

from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
WORKSPACE_DIR = PROJECT_DIR / "test_environment" / "test_files"
DATA_DIR = PROJECT_DIR / "data"
DATABASE = DATA_DIR / "raw" / "events.sqlite3"
MARKER_FILENAME = ".guard_demo_sandbox"
MARKER_TEXT = "RANSOMWARE_GUARD_SAFE_DEMO_V1\n"


class UnsafeWorkspaceError(RuntimeError):
    """A requested simulation location has not passed the safety checks."""


def setup_workspace() -> Path:
    """Create the *fixed project-owned* sandbox, never an arbitrary user path."""
    if (WORKSPACE_DIR.exists() and WORKSPACE_DIR.is_symlink()) or any(
        path.is_symlink() for path in (PROJECT_DIR / "test_environment", WORKSPACE_DIR)
    ):
        raise UnsafeWorkspaceError("The test folder or its parent must not be a symbolic link.")
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    marker = WORKSPACE_DIR / MARKER_FILENAME
    if marker.exists() and marker.read_text(encoding="utf-8") != MARKER_TEXT:
        raise UnsafeWorkspaceError("Unrecognised sandbox marker; refusing to run.")
    if not marker.exists():
        marker.write_text(MARKER_TEXT, encoding="utf-8")
    (WORKSPACE_DIR / "experiments").mkdir(exist_ok=True)
    (DATA_DIR / "raw").mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "processed").mkdir(parents=True, exist_ok=True)
    return WORKSPACE_DIR


def verify_workspace() -> Path:
    """Fail closed if the project sandbox has been moved or tampered with."""
    if (WORKSPACE_DIR.is_symlink() or (PROJECT_DIR / "test_environment").is_symlink()
            or not WORKSPACE_DIR.is_dir()
            or WORKSPACE_DIR.resolve().parent != (PROJECT_DIR / "test_environment").resolve()):
        raise UnsafeWorkspaceError("Project sandbox is missing or linked to another location.")
    if (WORKSPACE_DIR / MARKER_FILENAME).is_symlink():
        raise UnsafeWorkspaceError("Sandbox marker cannot be a symbolic link.")
    try:
        marker = (WORKSPACE_DIR / MARKER_FILENAME).read_text(encoding="utf-8")
    except OSError as exc:
        raise UnsafeWorkspaceError("Missing sandbox marker; run the setup first.") from exc
    if marker != MARKER_TEXT:
        raise UnsafeWorkspaceError("Sandbox marker does not match the expected content.")
    if not (WORKSPACE_DIR / "experiments").is_dir() or (WORKSPACE_DIR / "experiments").is_symlink():
        raise UnsafeWorkspaceError("Experiments subfolder is missing or linked elsewhere.")
    return WORKSPACE_DIR.resolve()


def safe_experiment_dir(run_id: str) -> Path:
    """Only generate disposable files inside a newly created experiment folder."""
    root = verify_workspace()
    if not run_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in run_id):
        raise UnsafeWorkspaceError("Invalid experiment identifier.")
    parent = root / "experiments"
    target = parent / run_id
    if target.is_symlink() or target.exists():
        raise UnsafeWorkspaceError("The experiment directory already exists or is linked.")
    target.mkdir(mode=0o700)
    if target.resolve().parent != parent.resolve():
        raise UnsafeWorkspaceError("Experiment folder is outside the sandbox.")
    return target


def check_owned_file(path: Path, run_dir: Path) -> None:
    """Refuse operations on links or files outside a single disposable run."""
    if path.is_symlink() or run_dir.is_symlink():
        raise UnsafeWorkspaceError("Symbolic links are not permitted in simulations.")
    if path.resolve().parent != run_dir.resolve() or run_dir.resolve().parent != (verify_workspace() / "experiments"):
        raise UnsafeWorkspaceError("File operation would leave the permitted run directory.")


def relative_path(path: str | Path) -> str | None:
    """Use only sandbox-relative paths and exclude symlinked files."""
    root = verify_workspace()
    candidate = Path(path)
    if candidate.is_symlink():
        return None
    try:
        rel = candidate.resolve(strict=False).relative_to(root)
    except (OSError, ValueError):
        return None
    if rel.name == MARKER_FILENAME:
        return None
    return rel.as_posix()


def scenario_id_from_path(relative: str | None) -> str | None:
    if not relative:
        return None
    parts = Path(relative).parts
    return parts[1] if len(parts) >= 3 and parts[0] == "experiments" else None
