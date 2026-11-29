from src.config import (
    normalize_user_path,
    is_git_repo_root,
    path_exists_on_disk,
    is_inside_project_root,
    is_inside_authorized_root,
    is_protected_destination,
)
from src.schema import UpstreamEntry, ForwardRule


class PathRulesValidator:
    @staticmethod
    def _is_git_segment(abs_path: str) -> bool:
        parts = [p for p in abs_path.split("/") if p]
        return ".git" in parts

    @staticmethod
    def validate_upstreams(
        upstreams: list[UpstreamEntry],
        project_path: str,
        registered_roots: list[str],
    ) -> list[str]:
        errors: list[str] = []
        norm_roots = {normalize_user_path(r) for r in registered_roots if r}

        for u in upstreams:
            label = u.project_name or u.upstream_id or "unnamed"
            if not (u.path or "").strip():
                errors.append(f"Upstream [{label}]: path cannot be empty")
                continue

            abs_up = normalize_user_path(u.path, project_path)

            if is_inside_project_root(abs_up):
                errors.append(f"Upstream [{label}]: path cannot be inside GitManager root ({abs_up})")
                continue

            if not is_inside_authorized_root(abs_up):
                errors.append(
                    f"Upstream [{label}]: path is outside authorized project roots ({abs_up}). "
                    "Use a relative path inside the project (e.g. .data/.repo) or a registered project path."
                )
                continue

            if path_exists_on_disk(abs_up):
                if u.pull and not is_git_repo_root(abs_up):
                    errors.append(
                        f"Upstream [{label}]: existing path has no .git repository ({abs_up}). "
                        "Disable Pull (pull=false) for local subfolders, or point to a .git root."
                    )
            elif u.pull and not (u.url or "").strip():
                errors.append(f"Upstream [{label}]: path does not exist ({abs_up}) and no clone URL is provided")

            if u.pull and abs_up in norm_roots and u.sparse:
                errors.append(
                    f"Upstream [{label}]: sparse=true is forbidden on a registered project's working repository ({abs_up})"
                )

        return errors

    @classmethod
    def validate_forwards(
        cls,
        forwards: list[ForwardRule],
        project_path: str,
        upstreams: list[UpstreamEntry],
        registered_roots: list[str],
    ) -> list[str]:
        errors: list[str] = []
        up_by_id = {u.upstream_id: u for u in upstreams if u.upstream_id}
        seen_destinations: list[str] = []

        for idx, rule in enumerate(forwards, start=1):
            raw_from = (rule.from_path or "").strip()
            raw_to = (rule.to_path or "").strip()
            if not raw_from or not raw_to:
                errors.append(f"Forward #{idx}: both 'from' and 'to' paths are required")
                continue

            abs_from = normalize_user_path(raw_from, project_path)
            abs_to = normalize_user_path(raw_to, project_path)

            if cls._is_git_segment(abs_from) or cls._is_git_segment(abs_to):
                errors.append(f"Forward #{idx}: paths inside .git are forbidden")
                continue

            if rule.upstream_id and rule.upstream_id in up_by_id:
                abs_up = normalize_user_path(up_by_id[rule.upstream_id].path, project_path)
                if abs_from != abs_up and not abs_from.startswith(abs_up + "/"):
                    errors.append(
                        f"Forward #{idx}: 'from' ({abs_from}) must be inside linked upstream ({abs_up})"
                    )
            elif not path_exists_on_disk(abs_from):
                errors.append(f"Forward #{idx}: standalone 'from' path does not exist ({abs_from})")

            if not is_inside_authorized_root(abs_to):
                errors.append(
                    f"Forward #{idx}: 'to' ({abs_to}) is outside authorized project roots"
                )
                continue

            protected, reason = is_protected_destination(abs_to, registered_roots)
            if protected:
                errors.append(f"Forward #{idx}: {reason}")
                continue

            if abs_from == abs_to or abs_from.startswith(abs_to + "/"):
                errors.append(
                    f"Forward #{idx}: 'to' ({abs_to}) cannot be equal to or an ancestor of 'from' ({abs_from})"
                )
                continue

            if rule.enabled:
                for prev_to in seen_destinations:
                    if abs_to == prev_to or abs_to.startswith(prev_to + "/") or prev_to.startswith(abs_to + "/"):
                        errors.append(
                            f"Forward #{idx}: destination '{abs_to}' collides with another enabled rule ('{prev_to}')"
                        )
                        break
                seen_destinations.append(abs_to)

        return errors
