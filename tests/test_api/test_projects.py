"""
Project CRUD and worker control endpoint tests.

Covers:
- GET /api/projects (list)
- GET /api/projects/{id} (detail)
- POST /api/projects (create)
- PUT /api/projects/{id} (update)
- DELETE /api/projects/{id} (delete)
- POST /api/projects/{id}/run (start worker)
- POST /api/projects/{id}/stop (stop worker)
- Live status consistency & atomic update checks
"""

import pytest


class TestListProjects:
    """GET /api/projects"""

    def test_list_returns_array(self, auth_client):
        resp = auth_client.get("/api/projects")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_list_contains_test_project(self, auth_client):
        resp = auth_client.get("/api/projects")
        names = [p["name"] for p in resp.json()]
        assert "Test Project" in names

    def test_list_project_has_required_fields(self, auth_client):
        resp = auth_client.get("/api/projects")
        project = resp.json()[0]
        required = {"id", "name", "path", "status"}
        assert required.issubset(project.keys())


class TestGetProject:
    """GET /api/projects/{id}"""

    def test_get_existing_project(self, auth_client):
        resp = auth_client.get("/api/projects/test-project")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == "test-project"
        assert data["name"] == "Test Project"

    def test_get_includes_upstreams(self, auth_client):
        resp = auth_client.get("/api/projects/test-project")
        data = resp.json()
        assert "upstreams" in data
        assert len(data["upstreams"]) == 1
        assert data["upstreams"][0]["project_name"] == "upstream-a"

    def test_get_includes_forwards(self, auth_client):
        resp = auth_client.get("/api/projects/test-project")
        data = resp.json()
        assert "forwards" in data
        assert len(data["forwards"]) == 2

    def test_get_includes_git_config(self, auth_client):
        resp = auth_client.get("/api/projects/test-project")
        data = resp.json()
        assert data["git"]["branch"] == "dev"
        assert data["git"]["auto_push"] is False

    def test_get_includes_schedule(self, auth_client):
        resp = auth_client.get("/api/projects/test-project")
        data = resp.json()
        assert data["schedule"]["interval_minutes"] == 5

    def test_get_nonexistent_returns_404(self, auth_client):
        resp = auth_client.get("/api/projects/nonexistent-id")
        assert resp.status_code == 404


class TestCreateProject:
    """POST /api/projects"""

    def test_create_new_project(self, auth_client):
        resp = auth_client.post("/api/projects", json={
            "name": "New Temp",
            "path": "/tmp/new-temp-project",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "New Temp"
        assert data["path"] == "/tmp/new-temp-project"
        assert data["status"] == "idle"
        assert "id" in data

    def test_create_missing_name_fails(self, auth_client):
        resp = auth_client.post("/api/projects", json={"path": "/tmp/x"})
        assert resp.status_code == 422

    def test_create_missing_path_fails(self, auth_client):
        resp = auth_client.post("/api/projects", json={"name": "X"})
        assert resp.status_code == 422


class TestUpdateProject:
    """PUT /api/projects/{id}"""

    def test_update_git_config(self, auth_client):
        resp = auth_client.put("/api/projects/test-project", json={
            "git": {
                "auto_push": True,
                "branch": "staging",
                "commit_messages": {
                    "manual": "test commit",
                    "upstreams": {},
                },
            },
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["git"]["branch"] == "staging"
        assert data["git"]["auto_push"] is True

    def test_update_schedule(self, auth_client):
        resp = auth_client.put("/api/projects/test-project", json={
            "schedule": {"interval_minutes": 30, "poll_interval_seconds": 120},
        })
        assert resp.status_code == 200
        assert resp.json()["schedule"]["interval_minutes"] == 30

    def test_update_upstreams(self, auth_client):
        resp = auth_client.put("/api/projects/test-project", json={
            "upstreams": [
                {"name": "new-up", "path": "/tmp/.new-up", "url": "https://example.com/repo.git", "pull": False},
            ],
        })
        assert resp.status_code == 200
        assert len(resp.json()["upstreams"]) == 1
        assert resp.json()["upstreams"][0]["project_name"] == "new-up"

    def test_update_forwards_count(self, auth_client, tmp_path):
        src_paths = []
        for i in range(5):
            p = tmp_path / f"skill-{i}"
            p.mkdir()
            src_paths.append(str(p))
        forwards = [
            {"from": src_paths[i], "to": f"skills/skill-{i}", "enabled": True}
            for i in range(5)
        ]
        resp = auth_client.put("/api/projects/test-project", json={
            "forwards": forwards,
        })
        assert resp.status_code == 200
        assert len(resp.json()["forwards"]) == 5

    def test_update_then_get_consistency(self, auth_client, tmp_path):
        a = tmp_path / "a"
        b = tmp_path / "b"
        a.mkdir()
        b.mkdir()
        forwards = [
            {"from": str(a), "to": "skills/a", "enabled": True},
            {"from": str(b), "to": "skills/b", "enabled": False},
        ]
        put_resp = auth_client.put("/api/projects/test-project", json={
            "forwards": forwards,
        })
        get_resp = auth_client.get("/api/projects/test-project")

        assert put_resp.status_code == 200
        assert get_resp.status_code == 200
        assert len(put_resp.json()["forwards"]) == len(get_resp.json()["forwards"])

    def test_update_upstream_name_syncs_forwards_in_api_response(self, auth_client, tmp_path):
        proj_dir = tmp_path / "api-sync-proj"
        proj_dir.mkdir()
        c_resp = auth_client.post("/api/projects", json={"name": "API Sync Proj", "path": str(proj_dir)})
        pid = c_resp.json()["id"]
        try:
            put_resp = auth_client.put(f"/api/projects/{pid}", json={
                "upstreams": [
                    {"project_name": "old-name", "path": ".data/.up", "url": "https://example.com/repo.git"}
                ]
            })
            up_id = put_resp.json()["upstreams"][0]["upstream_id"]

            auth_client.put(f"/api/projects/{pid}", json={
                "forwards": [
                    {"from": ".data/.up/a", "to": "skills/a", "upstream_id": up_id, "project_name": "old-name", "enabled": True}
                ]
            })

            renamed_resp = auth_client.put(f"/api/projects/{pid}", json={
                "upstreams": [
                    {"project_name": "renamed-upstream", "upstream_id": up_id, "path": ".data/.up", "url": "https://example.com/repo.git"}
                ]
            })
            assert renamed_resp.status_code == 200
            data = renamed_resp.json()
            assert data["upstreams"][0]["project_name"] == "renamed-upstream"
            assert data["forwards"][0]["project_name"] == "renamed-upstream"
            assert data["forwards"][0]["upstream_id"] == up_id
        finally:
            auth_client.delete(f"/api/projects/{pid}")

    def test_delete_upstream_via_api_unlinks_forwards(self, auth_client, tmp_path):
        proj_dir = tmp_path / "api-del-up-proj"
        proj_dir.mkdir()
        src_dir = tmp_path / "del_src"
        src_dir.mkdir()
        c_resp = auth_client.post("/api/projects", json={"name": "API Del Up Proj", "path": str(proj_dir)})
        pid = c_resp.json()["id"]
        try:
            put_resp = auth_client.put(f"/api/projects/{pid}", json={
                "upstreams": [
                    {"project_name": "to-delete", "path": ".data/.del", "url": "https://example.com/del.git"}
                ],
                "forwards": [
                    {"from": str(src_dir), "to": "skills/del_dst", "enabled": True}
                ]
            })
            assert put_resp.status_code == 200

            del_resp = auth_client.put(f"/api/projects/{pid}", json={"upstreams": []})
            assert del_resp.status_code == 200
            assert len(del_resp.json()["upstreams"]) == 0
            assert del_resp.json()["forwards"][0]["upstream_id"] == ""
            assert del_resp.json()["forwards"][0]["project_name"] == ""
        finally:
            auth_client.delete(f"/api/projects/{pid}")

    def test_delete_forward_via_api(self, auth_client, tmp_path):
        proj_dir = tmp_path / "api-del-fwd-proj"
        proj_dir.mkdir()
        f1 = tmp_path / "f1"
        f2 = tmp_path / "f2"
        f1.mkdir()
        f2.mkdir()
        c_resp = auth_client.post("/api/projects", json={"name": "API Del Fwd Proj", "path": str(proj_dir)})
        pid = c_resp.json()["id"]
        try:
            auth_client.put(f"/api/projects/{pid}", json={
                "forwards": [
                    {"from": str(f1), "to": "skills/t1", "enabled": True},
                    {"from": str(f2), "to": "skills/t2", "enabled": True},
                ]
            })

            resp = auth_client.put(f"/api/projects/{pid}", json={
                "forwards": [
                    {"from": str(f1), "to": "skills/t1", "enabled": True}
                ]
            })
            assert resp.status_code == 200
            assert len(resp.json()["forwards"]) == 1
            assert resp.json()["forwards"][0]["from"] == str(f1)
        finally:
            auth_client.delete(f"/api/projects/{pid}")

    def test_update_nonexistent_returns_404(self, auth_client):
        resp = auth_client.put("/api/projects/nonexistent-id", json={
            "git": {
                "auto_push": True,
                "branch": "x",
                "commit_messages": {"manual": "x", "upstreams": {}},
            },
        })
        assert resp.status_code == 404


class TestDeleteProject:
    """DELETE /api/projects/{id}"""

    def test_delete_existing(self, auth_client):
        resp = auth_client.post("/api/projects", json={
            "name": "Disposable",
            "path": "/tmp/disposable",
        })
        pid = resp.json()["id"]

        resp = auth_client.delete(f"/api/projects/{pid}")
        assert resp.status_code == 204

        resp = auth_client.get(f"/api/projects/{pid}")
        assert resp.status_code == 404

    def test_delete_nonexistent_returns_404(self, auth_client):
        resp = auth_client.delete("/api/projects/ghost-project")
        assert resp.status_code == 404


class TestWorkerControl:
    """POST /api/projects/{id}/run and /stop"""

    def test_run_project(self, auth_client):
        resp = auth_client.post("/api/projects/test-project/run")
        assert resp.status_code == 200
        assert resp.json()["status"] in ("started", "already_running")

    def test_stop_project(self, auth_client):
        resp = auth_client.post("/api/projects/test-project/stop")
        assert resp.status_code == 200
        assert resp.json()["status"] in ("stopped", "not_running")

    def test_run_nonexistent_returns_404(self, auth_client):
        resp = auth_client.post("/api/projects/ghost-id/run")
        assert resp.status_code == 404

    def test_run_then_stop_lifecycle(self, auth_client):
        auth_client.post("/api/projects/test-project/run")
        resp = auth_client.post("/api/projects/test-project/stop")
        assert resp.status_code == 200
        assert resp.json()["status"] in ("stopped", "not_running")

    def test_update_while_running_shows_running_status(self, auth_client):
        auth_client.post("/api/projects/test-project/run")

        resp = auth_client.put("/api/projects/test-project", json={
            "schedule": {"interval_minutes": 15, "poll_interval_seconds": 60},
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "running"

        auth_client.post("/api/projects/test-project/stop")

    def test_update_while_idle_shows_idle_status(self, auth_client):
        auth_client.post("/api/projects/test-project/stop")

        resp = auth_client.put("/api/projects/test-project", json={
            "schedule": {"interval_minutes": 10, "poll_interval_seconds": 60},
        })
        assert resp.status_code == 200
        assert resp.json()["status"] == "idle"

        # Restore default schedule
        auth_client.put("/api/projects/test-project", json={
            "schedule": {"interval_minutes": 5, "poll_interval_seconds": 30},
        })
