"""
Tests for PathRulesValidator, prune safety guards, and sparse-checkout safety.
"""

import subprocess
import pytest

from src.config.paths import PROJECT_ROOT
from src.core.validators import PathRulesValidator
from src.core.forwarder import ForwardEngine
from src.services.forward import ForwardService
from src.schema import UpstreamEntry, ForwardRule


class TestUpstreamValidation:
    def test_allows_subfolder_inside_git_repo_with_pull_enabled(self, tmp_path):
        proj = tmp_path / "human-skills"
        proj.mkdir()
        subprocess.run(["git", "init", str(proj)], check=True, capture_output=True)
        sub = proj / ".agents"
        sub.mkdir()

        up = UpstreamEntry(project_name="sub", path=str(sub), url="https://example.com/a.git", pull=True)
        errors = PathRulesValidator.validate_upstreams([up], str(proj), [str(proj)])
        assert errors == []

    def test_rejects_existing_dir_without_any_git_root_when_pull_enabled(self, tmp_path):
        proj = tmp_path / "plain_proj"
        proj.mkdir()
        sub = proj / "subfolder"
        sub.mkdir()

        up = UpstreamEntry(project_name="nogit", path=str(sub), url="https://example.com/a.git", pull=True)
        errors = PathRulesValidator.validate_upstreams([up], str(proj), [str(proj)])
        assert len(errors) == 1
        assert ".git" in errors[0]

    def test_allows_subfolder_without_git_when_pull_disabled(self, tmp_path):
        proj = tmp_path / "human-skills"
        proj.mkdir()
        sub = proj / ".agents"
        sub.mkdir()

        up = UpstreamEntry(project_name="local", path=str(sub), pull=False)
        errors = PathRulesValidator.validate_upstreams([up], str(proj), [str(proj)])
        assert errors == []

    def test_rejects_gitmanager_internal_upstream(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        up = UpstreamEntry(project_name="gm", path=str(PROJECT_ROOT / "data"), url="https://example.com/a.git")
        errors = PathRulesValidator.validate_upstreams([up], str(proj), [str(proj)])
        assert len(errors) == 1

    def test_allows_relative_nonexistent_upstream_with_url(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        up = UpstreamEntry(project_name="vendor", path=".data/.vendor", url="https://example.com/v.git")
        errors = PathRulesValidator.validate_upstreams([up], str(proj), [str(proj)])
        assert errors == []


class TestForwardValidation:
    def test_rejects_gitmanager_root_as_destination(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        src = tmp_path / "src_dir"
        src.mkdir()
        rule = ForwardRule(from_path=str(src), to_path=str(PROJECT_ROOT))
        errors = PathRulesValidator.validate_forwards([rule], str(proj), [], [str(proj)])
        assert len(errors) == 1
        assert "protected" in errors[0].lower()

    def test_rejects_git_repo_root_as_destination(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        other_repo = tmp_path / "other_repo"
        other_repo.mkdir()
        subprocess.run(["git", "init", str(other_repo)], check=True, capture_output=True)
        src = tmp_path / "src_dir"
        src.mkdir()

        rule = ForwardRule(from_path=str(src), to_path=str(other_repo))
        errors = PathRulesValidator.validate_forwards([rule], str(proj), [], [str(proj), str(other_repo)])
        assert len(errors) == 1
        assert ".git" in errors[0]

    def test_rejects_destination_collision(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        s1 = tmp_path / "s1"
        s2 = tmp_path / "s2"
        s1.mkdir()
        s2.mkdir()
        r1 = ForwardRule(from_path=str(s1), to_path="skills/shared", enabled=True)
        r2 = ForwardRule(from_path=str(s2), to_path="skills/shared/sub", enabled=True)
        errors = PathRulesValidator.validate_forwards([r1, r2], str(proj), [], [str(proj)])
        assert len(errors) == 1
        assert "collides" in errors[0].lower()

    def test_rejects_from_outside_linked_upstream(self, tmp_path):
        proj = tmp_path / "proj"
        proj.mkdir()
        up = UpstreamEntry(project_name="u1", upstream_id="u1id", path=".data/.u1", url="https://example.com/u.git")
        rule = ForwardRule(upstream_id="u1id", from_path=".data/.other/skills", to_path="skills/out")
        errors = PathRulesValidator.validate_forwards([rule], str(proj), [up], [str(proj)])
        assert len(errors) == 1
        assert "inside linked upstream" in errors[0]

    def test_allows_unregistered_home_project_subfolder_destination(self, tmp_path):
        from pathlib import Path
        proj = tmp_path / "proj"
        proj.mkdir()
        src = tmp_path / "src_dir"
        src.mkdir()
        ext_dst = str(Path.home() / "github" / "CogniSync" / ".agents")
        rule = ForwardRule(from_path=str(src), to_path=ext_dst)
        errors = PathRulesValidator.validate_forwards([rule], str(proj), [], [str(proj)])
        assert errors == []

    def test_rejects_sensitive_home_destination(self, tmp_path):
        from pathlib import Path
        proj = tmp_path / "proj"
        proj.mkdir()
        src = tmp_path / "src_dir"
        src.mkdir()
        ssh_dst = str(Path.home() / ".ssh" / "authorized_keys")
        rule = ForwardRule(from_path=str(src), to_path=ssh_dst)
        errors = PathRulesValidator.validate_forwards([rule], str(proj), [], [str(proj)])
        assert len(errors) == 1
        assert "sensitive" in errors[0].lower()


class TestPruneSafetyAndToggle:
    def test_prune_false_preserves_extra_destination_files(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "a.txt").write_text("from src")

        dst = tmp_path / "dst"
        dst.mkdir()
        (dst / "local_custom.txt").write_text("keep me")

        rule = ForwardRule(from_path=str(src), to_path=str(dst), enabled=True, prune=False)
        copied, _ = ForwardService().forward([rule])
        assert len(copied) == 1
        assert (dst / "a.txt").exists()
        assert (dst / "local_custom.txt").exists()

    def test_prune_extraneous_aborts_on_repo_root(self, tmp_path):
        src = tmp_path / "src"
        src.mkdir()
        repo = tmp_path / "repo"
        repo.mkdir()
        engine = ForwardEngine(repo_root=str(repo))
        with pytest.raises(ValueError, match="Auto-prune aborted"):
            engine.prune_extraneous(str(src), str(repo))
