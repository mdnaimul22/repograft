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

    def test_validate_nonexistent_path_rejected(self, auth_client, tmp_path):
        new_dir = tmp_path / "new_project"
        resp = auth_client.post("/api/system/fs/validate", json={"path": str(new_dir)})
        assert resp.status_code == 200
        data = resp.json()
        assert data["valid"] is False
        assert data["exists"] is False
        assert not new_dir.exists()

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

    def test_create_with_nonexistent_path_returns_400_and_does_not_create(self, auth_client, tmp_path):
        missing_proj = tmp_path / "does_not_exist"
        resp = auth_client.post("/api/projects", json={
            "name": "missing-project",
            "path": str(missing_proj),
        })
        assert resp.status_code == 400
        assert not missing_proj.exists()

    def test_create_with_valid_existing_path_returns_201(self, auth_client, tmp_path):
        existing_proj = tmp_path / "valid_project"
        existing_proj.mkdir()
        resp = auth_client.post("/api/projects", json={
            "name": "valid-project",
            "path": str(existing_proj),
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "valid-project"
        assert data["path"] == str(existing_proj.resolve())

    def test_multiple_projects_can_share_same_existing_path(self, auth_client, tmp_path):
        shared_dir = tmp_path / "shared_repo"
        shared_dir.mkdir()
        r1 = auth_client.post("/api/projects", json={"name": "alias-one", "path": str(shared_dir)})
        r2 = auth_client.post("/api/projects", json={"name": "alias-two", "path": str(shared_dir)})
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r1.json()["path"] == r2.json()["path"]
