"""
Tests for validate_project_path() and browse_directory() in src/config/files.py.

These functions operate on the real filesystem (they deliberately bypass
resolve_sandboxed) so we use tmp_path for isolation.
"""
import subprocess
from pathlib import Path

import pytest

from src.config import validate_project_path, browse_directory
from src.config.paths import PROJECT_ROOT


# ---------------------------------------------------------------------------
# validate_project_path
# ---------------------------------------------------------------------------


class TestValidateProjectPath:
    def test_empty_path_is_invalid(self):
        result = validate_project_path("")
        assert result["valid"] is False
        assert "empty" in result["error"].lower()

    def test_whitespace_only_path_is_invalid(self):
        result = validate_project_path("   ")
        assert result["valid"] is False

    def test_relative_path_rejected(self):
        result = validate_project_path("some/relative/path")
        assert result["valid"] is False
        assert "relative" in result["error"].lower() or "absolute" in result["error"].lower()

    def test_bare_name_rejected(self):
        result = validate_project_path("myproject")
        assert result["valid"] is False

    def test_root_filesystem_path_rejected(self):
        """Paths directly under / (e.g. /myproject) must be blocked."""
        result = validate_project_path("/myproject")
        assert result["valid"] is False
        assert "root" in result["error"].lower()

    def test_gitmanager_internal_path_rejected(self):
        """Any path inside PROJECT_ROOT must be blocked."""
        internal = str(PROJECT_ROOT / "data" / "some_project")
        result = validate_project_path(internal)
        assert result["valid"] is False
        assert "GitManager" in result["error"] or "gitmanager" in result["error"].lower()

    def test_gitmanager_root_itself_rejected(self):
        result = validate_project_path(str(PROJECT_ROOT))
        assert result["valid"] is False

    def test_valid_existing_dir_accepted(self, tmp_path: Path):
        result = validate_project_path(str(tmp_path))
        assert result["valid"] is True
        assert result["exists"] is True
        assert result["is_dir"] is True
        assert result["error"] is None

    def test_valid_nonexistent_dir_accepted_without_create(self, tmp_path: Path):
        new_dir = str(tmp_path / "new_project")
        result = validate_project_path(new_dir)
        assert result["valid"] is True
        assert result["exists"] is False
        assert result["error"] is None

    def test_allow_create_makes_missing_dir(self, tmp_path: Path):
        new_dir = tmp_path / "created_on_validate"
        result = validate_project_path(str(new_dir), allow_create=True)
        assert result["valid"] is True
        assert result["exists"] is True
        assert new_dir.is_dir()

    def test_tilde_expansion_works(self, tmp_path: Path):
        """~ must resolve to home — not be treated as a relative path."""
        result = validate_project_path("~/")
        # Home dir itself is fine structurally; it's not root-fs level
        # (it may or may not be "valid" depending on git status,
        #  but it must NOT raise and must not say "relative paths not allowed")
        assert "relative" not in (result.get("error") or "").lower()

    def test_git_repo_detected(self, tmp_path: Path):
        """If the directory is a git repo, is_git and git_branch must be set."""
        subprocess.run(["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True)
        result = validate_project_path(str(tmp_path))
        assert result["valid"] is True
        assert result["is_git"] is True
        assert result["git_branch"] == "main"

    def test_non_git_dir_is_git_false(self, tmp_path: Path):
        result = validate_project_path(str(tmp_path))
        assert result["is_git"] is False
        assert result["git_branch"] == ""

    def test_resolved_path_is_absolute(self, tmp_path: Path):
        result = validate_project_path(str(tmp_path))
        assert result["resolved_path"].startswith("/")

    def test_path_that_is_a_file_rejected(self, tmp_path: Path):
        f = tmp_path / "file.txt"
        f.write_text("hello")
        result = validate_project_path(str(f))
        assert result["valid"] is False
        assert "file" in result["error"].lower()


# ---------------------------------------------------------------------------
# browse_directory
# ---------------------------------------------------------------------------


class TestBrowseDirectory:
    def test_empty_path_returns_home(self):
        result = browse_directory("")
        home = str(Path.home().resolve())
        assert result["current_path"] == home

    def test_returns_required_keys(self, tmp_path: Path):
        result = browse_directory(str(tmp_path))
        assert "current_path" in result
        assert "parent_path" in result
        assert "directories" in result

    def test_lists_subdirectories(self, tmp_path: Path):
        (tmp_path / "alpha").mkdir()
        (tmp_path / "beta").mkdir()
        (tmp_path / "file.txt").write_text("x")
        result = browse_directory(str(tmp_path))
        names = {d["name"] for d in result["directories"]}
        assert "alpha" in names
        assert "beta" in names
        assert "file.txt" not in names  # files must not appear

    def test_git_badge_detected(self, tmp_path: Path):
        sub = tmp_path / "my_repo"
        sub.mkdir()
        subprocess.run(["git", "init", str(sub)], check=True, capture_output=True)
        result = browse_directory(str(tmp_path))
        repo_entry = next((d for d in result["directories"] if d["name"] == "my_repo"), None)
        assert repo_entry is not None
        assert repo_entry["is_git"] is True

    def test_non_git_dir_badge_false(self, tmp_path: Path):
        (tmp_path / "plain").mkdir()
        result = browse_directory(str(tmp_path))
        plain = next((d for d in result["directories"] if d["name"] == "plain"), None)
        assert plain is not None
        assert plain["is_git"] is False

    def test_gitmanager_itself_excluded(self):
        """PROJECT_ROOT must never appear in browse results, even from its parent."""
        parent = str(PROJECT_ROOT.parent)
        result = browse_directory(parent)
        paths = {d["path"] for d in result["directories"]}
        assert str(PROJECT_ROOT) not in paths

    def test_parent_path_is_set(self, tmp_path: Path):
        result = browse_directory(str(tmp_path))
        assert result["parent_path"] == str(tmp_path.parent)

    def test_nonexistent_path_falls_back_to_home(self, tmp_path: Path):
        result = browse_directory(str(tmp_path / "does_not_exist"))
        home = str(Path.home().resolve())
        assert result["current_path"] == home

    def test_directory_entries_have_required_fields(self, tmp_path: Path):
        (tmp_path / "sub").mkdir()
        result = browse_directory(str(tmp_path))
        for entry in result["directories"]:
            assert "name" in entry
            assert "path" in entry
            assert "is_git" in entry
