import os
import json
import shutil
from pathlib import Path
from typing import Any, Union

from .paths import PROJECT_ROOT, resolve_sandboxed, _get_authorized_roots

# Core protected directories that cannot be deleted or overwritten via files.py
_PROTECTED_DIRS = {PROJECT_ROOT, PROJECT_ROOT / "src", PROJECT_ROOT / ".git"}


def _abs(relative_path: str) -> Path:
    return resolve_sandboxed(relative_path)


def read_text(relative_path: str, encoding: str = "utf-8") -> str:
    return _abs(relative_path).read_text(encoding=encoding)


def write_text(relative_path: str, content: str, encoding: str = "utf-8") -> None:
    path = _abs(relative_path)
    # Prevent modifying application source code
    if path == PROJECT_ROOT or (PROJECT_ROOT / "src") in path.parents or path == (PROJECT_ROOT / "src"):
        raise ValueError(f"Access denied: modifying source directory is forbidden: {relative_path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding=encoding)


def read_json(relative_path: str) -> Any:
    return json.loads(read_text(relative_path))


def write_json(relative_path: str, data: Any, indent: int = 2) -> None:
    write_text(relative_path, json.dumps(data, indent=indent, ensure_ascii=False))


def exists(relative_path: str) -> bool:
    try:
        return _abs(relative_path).exists()
    except (ValueError, OSError):
        return False


def is_file(relative_path: str) -> bool:
    try:
        return _abs(relative_path).is_file()
    except (ValueError, OSError):
        return False


def is_dir(relative_path: str) -> bool:
    try:
        return _abs(relative_path).is_dir()
    except (ValueError, OSError):
        return False


def ensure_dir(relative_path: str) -> Path:
    path = _abs(relative_path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def delete(relative_path: str) -> None:
    path = _abs(relative_path)
    # Self-destruction and critical directory guard
    if path in _PROTECTED_DIRS or (PROJECT_ROOT / "src") in path.parents or (PROJECT_ROOT / ".git") in path.parents:
        raise ValueError(f"Security violation: Cannot delete protected path: {relative_path}")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def list_files(relative_path: str, pattern: str = "*") -> list[Path]:
    return list(_abs(relative_path).glob(pattern))


def get_size(relative_path: str) -> int:
    return os.path.getsize(_abs(relative_path))


def get_mtime(relative_path: str) -> float:
    return os.path.getmtime(_abs(relative_path))


def read_from_pos(relative_path: str, pos: int, encoding: str = "utf-8") -> str:
    with open(_abs(relative_path), "r", encoding=encoding, errors="ignore") as f:
        f.seek(pos)
        return f.read()


def get_abs_path(*parts: str) -> str:
    if not parts:
        return str(PROJECT_ROOT)
    first = Path(parts[0]).expanduser()
    if first.is_absolute():
        p = Path(*parts).expanduser()
        return str(resolve_sandboxed(p))
    target = PROJECT_ROOT.joinpath(*parts)
    return str(resolve_sandboxed(target))


def get_rel_path(path: Union[str, Path], base: Union[str, Path, None] = None) -> str:
    """
    Return path relative to base directory (defaults to PROJECT_ROOT).
    If path is already relative or outside base, returns clean path string.
    """
    if not path:
        return ""
    p_str = str(path).strip()
    base_dir = Path(base).resolve() if base else PROJECT_ROOT
    try:
        p = Path(p_str).expanduser()
        if p.is_absolute():
            return str(p.resolve().relative_to(base_dir))
    except (ValueError, OSError):
        pass

    clean_base = str(base_dir).rstrip("/")
    if p_str.startswith(clean_base + "/"):
        return p_str[len(clean_base) + 1:].lstrip("/")
    return p_str


def get_home_dir() -> str:
    """Return user home directory as a string."""
    return str(Path.home().resolve())


def validate_project_path(raw_path: str) -> dict:
    """
    Validate and inspect a proposed project path.
    Enforces absolute paths outside PROJECT_ROOT that already exist as directories on disk.
    GitManager manages existing directories and never creates new project folders.
    """
    if not raw_path or not raw_path.strip():
        return {
            "valid": False,
            "resolved_path": "",
            "exists": False,
            "is_dir": False,
            "is_git": False,
            "git_branch": "",
            "error": "Path cannot be empty",
        }

    stripped = raw_path.strip()

    # Reject relative paths that do not start with / or ~
    if not stripped.startswith(("/", "~")):
        return {
            "valid": False,
            "resolved_path": "",
            "exists": False,
            "is_dir": False,
            "is_git": False,
            "git_branch": "",
            "error": "Relative paths are not allowed. Please select an absolute path or use ~/",
        }

    try:
        p = Path(stripped).expanduser().resolve()
    except Exception as e:
        return {
            "valid": False,
            "resolved_path": "",
            "exists": False,
            "is_dir": False,
            "is_git": False,
            "git_branch": "",
            "error": f"Invalid path syntax: {e}",
        }

    # Guard against GitManager self-contamination
    if p == PROJECT_ROOT or PROJECT_ROOT in p.parents:
        return {
            "valid": False,
            "resolved_path": str(p),
            "exists": p.exists(),
            "is_dir": p.is_dir(),
            "is_git": False,
            "git_branch": "",
            "error": f"Path cannot be inside GitManager application root ({PROJECT_ROOT})",
        }

    # Guard against root filesystem escape like '/human-scaffold'
    if p.parent == Path("/"):
        return {
            "valid": False,
            "resolved_path": str(p),
            "exists": p.exists(),
            "is_dir": p.is_dir(),
            "is_git": False,
            "git_branch": "",
            "error": f"Cannot create project directly at filesystem root ('{p}'). Did you mean '{Path.home() / p.name}'?",
        }

    if not p.exists():
        return {
            "valid": False,
            "resolved_path": str(p),
            "exists": False,
            "is_dir": False,
            "is_git": False,
            "git_branch": "",
            "error": f"Directory does not exist on this machine: {p}",
        }

    if not p.is_dir():
        return {
            "valid": False,
            "resolved_path": str(p),
            "exists": True,
            "is_dir": False,
            "is_git": False,
            "git_branch": "",
            "error": f"Path is a file, not a directory: {p}",
        }

    git_dir = p / ".git"
    is_git = git_dir.exists()
    branch = ""
    if is_git:
        head_file = git_dir / "HEAD"
        if head_file.exists():
            try:
                head_content = head_file.read_text().strip()
                if head_content.startswith("ref: refs/heads/"):
                    branch = head_content.replace("ref: refs/heads/", "")
                else:
                    branch = head_content[:7]
            except Exception:
                pass

    return {
        "valid": True,
        "resolved_path": str(p),
        "exists": True,
        "is_dir": True,
        "is_git": is_git,
        "git_branch": branch,
        "error": None,
    }



def browse_directory(target_path: str = "") -> dict:
    """
    Safely list child directories of target_path for directory picker UI.
    Defaults to user's home directory.
    """
    if not target_path or not target_path.strip():
        p = Path.home().resolve()
    else:
        try:
            p = Path(target_path.strip()).expanduser().resolve()
        except Exception:
            p = Path.home().resolve()

    if not p.exists() or not p.is_dir():
        p = Path.home().resolve()

    parent = str(p.parent) if p.parent != p else None
    directories = []

    try:
        entries = sorted(list(p.iterdir()), key=lambda e: (e.name.startswith("."), e.name.lower()))
        for entry in entries:
            try:
                if entry.is_dir():
                    # Omit GitManager itself from selectable directories
                    if entry.resolve() == PROJECT_ROOT:
                        continue
                    is_git = (entry / ".git").exists()
                    directories.append({
                        "name": entry.name,
                        "path": str(entry.resolve()),
                        "is_git": is_git,
                    })
            except (PermissionError, OSError):
                continue
    except (PermissionError, OSError):
        pass

    return {
        "current_path": str(p),
        "parent_path": parent,
        "directories": directories,
    }


def normalize_user_path(raw_path: str, repo_root: str = "") -> str:
    """Resolve raw path (relative, ~, or absolute) to a clean absolute path without trailing slash."""
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("~"):
        return str(Path(cleaned).expanduser().resolve())
    p = Path(cleaned)
    if p.is_absolute():
        return str(p.resolve())
    if repo_root:
        return str((Path(repo_root).expanduser().resolve() / p).resolve())
    return str((PROJECT_ROOT / p).resolve())


def is_git_repo_root(abs_path: str) -> bool:
    """Return True if abs_path is an existing directory containing .git directly."""
    if not abs_path:
        return False
    p = Path(abs_path)
    return p.is_dir() and (p / ".git").exists()


def find_git_root(abs_path: str) -> str:
    """Walk up from abs_path to find the nearest ancestor directory containing .git."""
    if not abs_path:
        return ""
    p = Path(abs_path).resolve()
    for candidate in [p] + list(p.parents):
        if candidate == Path("/"):
            break
        if (candidate / ".git").exists():
            return str(candidate)
    return ""


def path_exists_on_disk(abs_path: str) -> bool:
    """Return True if abs_path exists on the local filesystem."""
    if not abs_path:
        return False
    return Path(abs_path).exists()


def is_inside_authorized_root(abs_path: str) -> bool:
    """Return True if abs_path is equal to or inside any sandbox-authorized root."""
    if not abs_path:
        return False
    try:
        resolved = Path(abs_path).resolve()
        for root in _get_authorized_roots():
            if resolved == root or root in resolved.parents:
                return True
    except Exception:
        return False
    return False


_SENSITIVE_HOME_PARTS = {".ssh", ".gnupg", ".aws", ".kube", ".docker", ".bashrc", ".profile", ".zshrc"}


def is_safe_workspace_path(abs_path: str) -> tuple[bool, str]:
    """Return (True, '') if abs_path is under user home, PROJECT_ROOT, or /tmp (tests) and not sensitive."""
    if not abs_path:
        return False, "Path cannot be empty"
    try:
        p = Path(abs_path).expanduser().resolve()
    except Exception as exc:
        return False, f"Invalid path: {exc}"

    home = Path.home().resolve()
    try:
        rel_home = p.relative_to(home)
        if rel_home.parts and rel_home.parts[0] in _SENSITIVE_HOME_PARTS:
            return False, f"Sensitive home directory/file is forbidden: {p}"
        return True, ""
    except ValueError:
        pass

    if p == PROJECT_ROOT or PROJECT_ROOT in p.parents:
        return True, ""

    import sys
    if "pytest" in sys.modules:
        tmp_root = Path("/tmp").resolve()
        if p == tmp_root or tmp_root in p.parents:
            return True, ""

    return False, f"Path '{p}' must be inside your home directory ({home}) or a registered project root"


def is_protected_destination(
    abs_path: str,
    project_roots: list[str] | None = None,
    allow_git_dir: bool = False,
) -> tuple[bool, str]:
    """Return (True, reason) if abs_path must NEVER be wiped/auto-pruned as a mirror target."""
    if not abs_path:
        return True, "Destination path cannot be empty"
    p = Path(abs_path).resolve()
    if p == Path("/") or p.parent == Path("/"):
        return True, f"Filesystem root path is protected: {p}"
    if p == Path.home().resolve():
        return True, f"User home directory is protected: {p}"
    protected_gm = {
        PROJECT_ROOT,
        PROJECT_ROOT / "src",
        PROJECT_ROOT / "data",
        PROJECT_ROOT / "tests",
        PROJECT_ROOT / "static",
        PROJECT_ROOT / "logs",
    }
    if p in protected_gm or (PROJECT_ROOT / "src") in p.parents:
        return True, f"GitManager core directory is protected: {p}"
    if not allow_git_dir and (p / ".git").exists():
        return True, f"Git repository root (.git) cannot be a mirror destination: {p}"
    for root_str in (project_roots or []):
        if root_str and p == Path(root_str).expanduser().resolve():
            return True, f"Registered project root cannot be a mirror destination: {p}"
    return False, ""



