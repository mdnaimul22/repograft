# RepoGraft

**Submodule-free multi-repo path sync & AI agent skills orchestrator.**

Pull specific folders or files from multiple upstream Git repositories into your local projects on a schedule or via webhook — with blobless sparse checkouts, per-rule `Prune` / `Safe` mirroring, orphan cleanup, and automatic commit/push.

![RepoGraft Dashboard](docs/img/gitmgr.png)

---

## Why RepoGraft

Git submodules break workflows when all you want is a few directories from five different repositories. Copy-pasting works once and goes stale by next week.

RepoGraft treats **paths** as first-class sync rules:

- **Blobless + Sparse Upstream Sync:** Clones and updates upstreams using `--filter=blob:none` and `git sparse-checkout` so large repositories only check out the subpaths your forward rules actually reference.
- **Per-Rule `Prune` vs `Safe` Mode:**
  - `Prune` mirrors a source directory into a dedicated destination (e.g., `skills/storage/vendor_x`) and deletes removed upstream files.
  - `Safe` copies and updates files additively without touching existing local files in shared directories (e.g., `.agents/`, `src/`, `helpers/`).
- **Orphan & Index Cleanup:** Deleting or renaming a forward rule removes stale destinations from disk and stages `git rm --cached` automatically.
- **Path Safety Guards:** Blocks relative/root-FS project creation, refuses to wipe `.git` or project roots during auto-prune, and disables sparse-checkout on working repositories so parent files are never hidden.
- **Persistent Workers:** Projects marked `running` automatically resume their background sync loops after a server restart.
- **Local-First Web UI + Webhooks:** Interactive directory browser, live path validation, 9 themes, Tailscale Funnel inspection/toggle, and HMAC-signed session auth.

---

## Common Use Cases

1. **AI Agent Skills & Rules Aggregation** — Sync `SKILL.md`, `.agents/`, `.cursorrules`, and prompt libraries from multiple community or internal repos into one unified agent workspace.
2. **Boilerplate & Template Distribution** — Forward shared `backend/`, `frontend/`, or `helpers/` modules from template repos into active product repositories.
3. **Shared Config & Docs Curation** — Keep linters, CI templates, or cross-repo documentation aligned without publishing private packages.

---

## How Each Sync Cycle Runs

1. **Pull Main Repo** — Syncs the target project repository first (`git pull`).
2. **Pull Upstreams** — Clones or fetches/resets each enabled upstream repository (resolving the nearest `.git` root when pointing at a subpath).
3. **Orphan Cleanup** — Compares `memory.json` against active rules and removes orphaned destinations.
4. **Forward Paths** — Copies changed files (`mtime` check) from `from` to `to`, running `prune_extraneous` only when `prune=true`.
5. **Commit & Push** — Groups changes into upstream-attributed commit messages and pushes if `auto_push` is enabled.

---

## Quick Start

```bash
git clone https://github.com/mdnaimul22/repograft.git
cd repograft
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` with your credentials:

```dotenv
GM_USERNAME=admin
GM_PASSWORD=your_secure_password
GM_SECRET_KEY=any_long_random_string
```

Start the server:

```bash
python main.py
```

Open `http://localhost:8000` in your browser.

---

## Workflow in the UI

1. **Add Project (`+`)** — Browse and select an existing local directory (RepoGraft manages existing directories and never creates arbitrary folders).
2. **Add Upstreams** — Set the repository URL, branch, and local path (relative such as `.data/.vendor`, or an existing repo/subpath).
3. **Add Forwards** — Pick `From` and `To` paths with the folder browser, choose `Prune` (mirror) or `Safe` (additive), and save.
4. **Run** — Start the background scheduler or trigger an instant sync via the UI or webhook endpoint.

---

## Architecture

Strict unidirectional dependency flow (`config` / `schema` / `helpers` → `core` / `providers` → `services` → `routers` → `main.py`):

```text
repograft/
├── main.py                      # FastAPI entrypoint + worker state restore
├── src/
│   ├── config/                  # Settings, sandboxed file I/O, path & git root helpers
│   ├── schema/                  # Pydantic v2 models
│   ├── helpers/                 # Rate limiter, timestamps, exceptions
│   ├── core/
│   │   ├── validators/          # Upstream, forward, prune & sparse-checkout rules
│   │   ├── project.py           # Thread-safe project registry & config linking
│   │   ├── forwarder.py         # Incremental copy & protected auto-prune engine
│   │   ├── orphan.py            # Orphan rule detection
│   │   ├── upstream.py          # Sparse subpath planner
│   │   ├── classifier.py        # Change grouping for commit messages
│   │   └── watcher.py           # mtime-based hot-reload watcher
│   ├── providers/               # Git subprocess & Tailscale CLI wrappers
│   ├── services/                # WorkerPool, SyncService, UpstreamService, ForwardService, FilesystemService
│   └── routers/                 # Auth, Projects, Webhooks, System & FS APIs
├── static/                      # AlpineJS single-page UI
├── data/                        # Per-project JSON configs (gitignored)
└── tests/                       # 213 pytest unit & integration tests
```

---

## API Overview

Session-authenticated REST endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/auth/login` | Authenticate and set HMAC session cookie |
| `POST` | `/api/auth/logout` | Clear session |
| `GET` | `/api/auth/check` | Verify active session |
| `GET` | `/api/projects` | List registered projects |
| `POST` | `/api/projects` | Register an existing local project directory |
| `GET` | `/api/projects/{id}` | Fetch project config (`upstreams`, `forwards`, `automation`) |
| `PUT` | `/api/projects/{id}` | Update and validate project configuration |
| `DELETE` | `/api/projects/{id}` | Delete project and stop its worker |
| `POST` | `/api/projects/{id}/run` | Start background worker (`status="running"`) |
| `POST` | `/api/projects/{id}/stop` | Stop background worker (`status="idle"`) |
| `GET` | `/api/system/fs/browse` | Browse server directories for path selection |
| `POST` | `/api/system/fs/validate` | Validate project path & detect `.git` branch |

---

## Testing

```bash
pytest tests/ -v
```

Current suite: **213 passed**.

---

## License

MIT — see [LICENSE](LICENSE).
