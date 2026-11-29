"""
Filesystem exploration and validation orchestration service.
Exposes directory browsing and path validation for UI folder pickers and API validation.
"""

from src.config import Settings, setup_logger, browse_directory, validate_project_path
from src.schema import DirectoryBrowseResponse, PathValidationResult

logger = setup_logger(Settings.LOG_DIR / "service.log", name="gitmanager.services.filesystem")


class FilesystemService:
    """Orchestration service for browsing server filesystem directories and validating repository paths."""

    def browse(self, target_path: str = "") -> DirectoryBrowseResponse:
        data = browse_directory(target_path)
        return DirectoryBrowseResponse(**data)

    def validate(self, path: str) -> PathValidationResult:
        result = validate_project_path(path)
        return PathValidationResult(**result)
