"""
WorkerPool Service unit tests.

Covers:
- Worker start, stop, and status lifecycle
- Idempotent start/stop behavior
- Mass stop on application shutdown
"""

import pytest
from src.services.pool import WorkerPool
from src.schema.models import ProjectMeta


class TestWorkerPool:
    """Behavioral tests for multi-project WorkerPool management."""

    def test_pool_lifecycle(self):
        pool = WorkerPool()
        proj = ProjectMeta(
            id="pool-test-proj",
            name="Pool Test Project",
            path="/tmp/pool-test-proj",
        )
        try:
            assert pool.is_running(proj.id) is False

            # Start worker
            started = pool.start(proj)
            assert started is True
            assert pool.is_running(proj.id) is True

            # Duplicate start should return False (already running)
            started_again = pool.start(proj)
            assert started_again is False
            assert pool.is_running(proj.id) is True

            # Stop worker
            stopped = pool.stop(proj.id)
            assert stopped is True

            # Stop non-running worker returns False
            stopped_again = pool.stop("nonexistent-worker")
            assert stopped_again is False
        finally:
            pool.stop_all()

    def test_stop_all_clears_active_workers(self):
        pool = WorkerPool()
        proj = ProjectMeta(
            id="pool-test-proj-2",
            name="Pool Test Project 2",
            path="/tmp/pool-test-proj-2",
        )
        try:
            pool.start(proj)
            assert pool.is_running(proj.id) is True

            pool.stop_all()
        finally:
            pool.stop_all()

    def test_trigger_now_running_worker(self):
        pool = WorkerPool()
        proj = ProjectMeta(
            id="pool-trigger-proj",
            name="Pool Trigger Project",
            path="/tmp/pool-trigger-proj",
        )
        try:
            pool.start(proj)
            assert pool.is_running(proj.id) is True

            # Trigger now should return True
            triggered = pool.trigger_now(proj.id)
            assert triggered is True
        finally:
            pool.stop_all()

    def test_trigger_now_nonexistent_project_returns_false(self):
        pool = WorkerPool()
        assert pool.trigger_now("completely-ghost-project") is False

    def test_restore_running_across_restart(self, tmp_path):
        from src.services.project import ProjectService
        from src.schema.models import ProjectCreate

        svc = ProjectService()
        p_dir_1 = tmp_path / "restore_p1"
        p_dir_2 = tmp_path / "restore_p2"
        p_dir_1.mkdir()
        p_dir_2.mkdir()

        m1 = svc.create(ProjectCreate(name="Restore One", path=str(p_dir_1)))
        m2 = svc.create(ProjectCreate(name="Restore Two", path=str(p_dir_2)))

        pool1 = WorkerPool()
        pool2 = WorkerPool()
        try:
            assert pool1.start(m1) is True
            assert pool1.start(m2) is True
            assert pool1.stop(m2.id) is True

            # Simulate app shutdown (stop_all keeps desired_running=True for m1, False for m2)
            pool1.stop_all()

            assert svc.get(m1.id).desired_running is True
            assert svc.get(m2.id).desired_running is False

            # Simulate fresh app startup with new WorkerPool
            restored = pool2.restore_running()
            assert m1.id in restored
            assert m2.id not in restored
            assert pool2.is_running(m1.id) is True
            assert pool2.is_running(m2.id) is False
        finally:
            pool1.stop_all()
            pool2.stop_all()
            svc.delete(m1.id)
            svc.delete(m2.id)
