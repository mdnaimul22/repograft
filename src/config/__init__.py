"""
Config module entry point.
Auto-loads environment variables and exports all configuration utilities.

NOTE: PROJECT_ROOT is an internal path constant. Import it directly from
src.config.paths when needed inside tests or infrastructure code.
It is intentionally excluded from __all__ to signal it is not part of the
public config API consumed by services/routers/providers.
"""

from .paths import PROJECT_ROOT  # noqa: F401 — available but not in __all__
from .files import (
    read_text, write_text, read_json, write_json,
    exists, is_file, is_dir, ensure_dir, delete, list_files,
    get_abs_path, get_rel_path, get_mtime,
    get_home_dir, validate_project_path, browse_directory,
)
from .dotenv import load_dotenv, set_value, get_value, remove_value
from .settings import Settings
from .logger import setup_logger, shutdown

# Auto-load environment variables on import
load_dotenv()

__all__ = [
    "read_text",
    "write_text",
    "read_json",
    "write_json",
    "exists",
    "is_file",
    "is_dir",
    "ensure_dir",
    "delete",
    "list_files",
    "get_abs_path",
    "get_rel_path",
    "get_mtime",
    "get_home_dir",
    "validate_project_path",
    "browse_directory",
    "load_dotenv",
    "set_value",
    "get_value",
    "remove_value",
    "Settings",
    "setup_logger",
    "shutdown",
]
