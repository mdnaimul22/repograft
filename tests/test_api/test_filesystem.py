"""
Filesystem API endpoint tests.

Covers:
- GET /api/system/fs/browse   (directory browser)
- POST /api/system/fs/validate (path validation)
- POST /api/projects           (create project path enforcement)
"""

import subprocess
from pathlib import Path

import pytest

from src.config.paths import PROJECT_ROOT


class TestFsBrowseEndpoint:
    """GET /api/system/fs/browse"""

    def test_browse_no_param_returns_home(self, auth_client):
        resp = auth_client.get("/api/system/fs/browse")
        assert resp.status_code == 200
        data = resp.json()
        home = str(Path.home().resolve())
        assert data["current_path"] == home

    def test_browse_returns_required_keys(self, auth_client, tmp_path):
        resp = auth_client.get("/api/system/fs/browse", params={"path": str(tmp_path)})
        assert resp.status_code == 200
        data = resp.json()
        assert "current_path" in data
        assert "parent_path" in data
        assert "directories" in data

    def test_browse_lists_subdirectories(self, auth_client, tmp_path):
        (tmp_path / "alpha").mkdir()
        (tmp_path / "beta").mkdir()
        (tmp_path / "file.txt").write_text("x")
        resp = auth_client.get("/api/system/fs/browse", params={"path": str(tmp_path)})
        assert resp.status_code == 200
        names = {d["name"] for d in resp.json()["directories"]}
        assert "alpha" in names
        assert "beta" in names
        assert "file.txt" not in names

    def test_browse_excludes_gitmanager_root(self, auth_client):
        parent = str(PROJECT_ROOT.parent)
        resp = auth_client.get("/api/system/fs/browse", params={"path": parent})
        assert resp.status_code == 200
        paths = {d["path"] for d in resp.json()["directories"]}
        assert str(PROJECT_ROOT) not in paths

    def test_browse_git_badge_set(self, auth_client, tmp_path):
        sub = tmp_path / "my_repo"
        sub.mkdir()
        subprocess.run(["git", "init", str(sub)], check=True, capture_output=True)
        resp = auth_client.get("/api/system/fs/browse", params={"path": str(tmp_path)})
        assert resp.status_code == 200
        repo = next((d for d in resp.json()["directories"] if d["name"] == "my_repo"), None)
        assert repo is not None
        assert repo["is_git"] is True

    def test_browse_requires_auth(self, client):
        resp = client.get("/api/system/fs/browse")
        assert resp.status_code == 401


class TestFsValidateEndpoint:
    """POST /api/system/fs/validate"""

    def test_validate_valid_existing_path(self, auth_client, tmp_path):
        resp = auth_client.post("/api/system/fs/validate", json={"path": str(tmp_path)})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["exists"] is True
        assert data["error"] is None

    def test_validate_relative_path_returns_error(self, auth_client):
        resp = auth_client.post("/api/system/fs/validate", json={"path": "relative/path"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert data["error"] is not None

    def test_validate_root_filesystem_path_blocked(self, auth_client):
        resp = auth_client.post("/api/system/fs/validate", json={"path": "/no_project"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert "root" in data["error"].lower()

    def test_validate_gitmanager_root_blocked(self, auth_client):
        resp = auth_client.post("/api/system/fs/validate", json={"path": str(PROJECT_ROOT)})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False

    def test_validate_gitmanager_subpath_blocked(self, auth_client):
        subpath = str(PROJECT_ROOT / "data" / "some_project")
        resp = auth_client.post("/api/system/fs/validate", json={"path": subpath})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False

    def test_validate_nonexistent_valid_path(self, auth_client, tmp_path):
        new_dir = str(tmp_path / "new_project")
        resp = auth_client.post("/api/system/fs/validate", json={"path": new_dir})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["exists"] is False

    def test_validate_git_repo_detected(self, auth_client, tmp_path):
        subprocess.run(["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True)
        resp = auth_client.post("/api/system/fs/validate", json={"path": str(tmp_path)})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is True
        assert data["is_git"] is True
        assert data["git_branch"] == "main"

    def test_validate_requires_auth(self, client, tmp_path):
        resp = client.post("/api/system/fs/validate", json={"path": str(tmp_path)})
        assert resp.status_code == 401


class TestCreateProjectPathEnforcement:
    """POST /api/projects — path validation at the HTTP layer."""

    def test_create_with_relative_path_returns_400(self, auth_client):
        resp = auth_client.post("/api/projects", json={
            "name": "bad-project",
            "path": "relative/path",
        })
        assert resp.status_code == 400

    def test_create_with_root_filesystem_path_returns_400(self, auth_client):
        resp = auth_client.post("/api/projects", json={
            "name": "bad-project",
            "path": "/bad_project",
        })
        assert resp.status_code == 400

    def test_create_with_gitmanager_internal_path_returns_400(self, auth_client):
        internal = str(PROJECT_ROOT / "data" / "my_project")
        resp = auth_client.post("/api/projects", json={
            "name": "bad-project",
            "path": internal,
        })
        assert resp.status_code == 400

    def test_create_with_valid_path_returns_201(self, auth_client, tmp_path):
        new_proj = tmp_path / "valid_project"
        resp = auth_client.post("/api/projects", json={
            "name": "valid-project",
            "path": str(new_proj),
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "valid-project"
        # Stored path must be the resolved absolute path
        assert data["path"] == str(new_proj.resolve())
