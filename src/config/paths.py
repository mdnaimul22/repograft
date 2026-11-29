import sys
from pathlib import Path

_MARKER_FILES = (".env", "main.py", "pyproject.toml", ".git", "cli.py", "app.py")


def find_project_root() -> Path:
    current = Path(__file__).resolve().parent
    for candidate in [current] + list(current.parents):
        if any((candidate / m).exists() for m in _MARKER_FILES):
            return candidate
    return current.parent


PROJECT_ROOT: Path = find_project_root().resolve()

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _get_authorized_roots() -> list[Path]:
    """Return all directories authorized for file access via resolve_sandboxed().

    NOTE: This governs the core file I/O sandbox (read_text, write_text, etc.).
    Project path validation (validate_project_path / browse_directory) uses its
    own logic inside files.py and does NOT go through resolve_sandboxed, so home
    directory access does NOT need to be declared here.
    """
    roots = [PROJECT_ROOT]

    # Allow pytest temporary testing directories
    if "pytest" in sys.modules:
        tmp_base = Path("/tmp").resolve()
        roots.append(tmp_base)

    # Allow registered project repository paths and configured forward/upstream paths
    try:
        data_dir = PROJECT_ROOT / "data"
        reg_file = data_dir / "projects.json"
        proj_path_map: dict[str, Path] = {}
        if reg_file.exists():
            import json
            for item in json.loads(reg_file.read_text()):
                p = item.get("path")
                pid = item.get("id")
                if p:
                    rp = Path(p).expanduser().resolve()
                    roots.append(rp)
                    if pid:
                        proj_path_map[pid] = rp

        for sub in data_dir.iterdir() if data_dir.is_dir() else []:
            if not sub.is_dir():
                continue
            base = proj_path_map.get(sub.name, PROJECT_ROOT)
            for fname, list_key, keys in (
                ("forward.json", "forwards", ("to", "from")),
                ("upstream.json", "upstreams", ("path",)),
            ):
                cfg = sub / fname
                if cfg.exists():
                    import json
                    for entry in json.loads(cfg.read_text()).get(list_key, []):
                        for k in keys:
                            raw = (entry.get(k) or "").strip()
                            if raw:
                                ep = Path(raw).expanduser()
                                resolved = ep.resolve() if ep.is_absolute() else (base / ep).resolve()
                                roots.append(resolved)
    except Exception:
        pass

    return roots


def is_inside_project_root(target: str | Path) -> bool:
    """Check if target path points to or inside PROJECT_ROOT."""
    try:
        p = Path(target).expanduser().resolve()
        return p == PROJECT_ROOT or PROJECT_ROOT in p.parents
    except Exception:
        return False



def resolve_sandboxed(path: str | Path) -> Path:
    """
    Ensure the path is strictly confined to PROJECT_ROOT (or authorized project roots).
    Blocks directory traversal ('..'), symlink escapes, null bytes, and arbitrary file access.
    """
    raw_str = str(path).strip()
    if not raw_str:
        raise ValueError("Path cannot be empty or whitespace")
    if "\0" in raw_str:
        raise ValueError("Null bytes not permitted in path")

    p = Path(raw_str).expanduser()

    # Relative paths resolve strictly against PROJECT_ROOT
    if not p.is_absolute():
        resolved = (PROJECT_ROOT / p).resolve()
        if resolved != PROJECT_ROOT and PROJECT_ROOT not in resolved.parents:
            raise ValueError(f"Access denied: path '{path}' escapes PROJECT_ROOT sandbox ({PROJECT_ROOT})")
        return resolved

    # Absolute path check against authorized roots
    resolved = p.resolve()
    for root in _get_authorized_roots():
        if resolved == root or root in resolved.parents:
            return resolved

    raise ValueError(f"Access denied: path '{path}' escapes PROJECT_ROOT sandbox ({PROJECT_ROOT})")