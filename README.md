<div align="center">

# RepoGraft

**Submodule-free multi-repo path sync and AI agent skills orchestrator.**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Tests](https://img.shields.io/badge/tests-213%20passed-2ea44f?style=flat-square)](#testing)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)

[Why RepoGraft](#why-repograft) · [How It Works](#how-it-works) · [Quick Start](#quick-start) · [Configuration](#configuration) · [Architecture](#architecture) · [API](#api-reference)

<br>

![RepoGraft Dashboard](docs/img/gitmgr.png)

</div>

---

## Why RepoGraft

Teams building AI agents, shared boilerplates, or multi-repo tooling often need **specific subdirectories** from multiple upstream repositories—not whole-repo forks and not brittle `git submodule` pointers.

| Approach | Partial Folder Sync | Auto-Updates | Safe for Local Files | Zero Submodule Friction |
|---|---|---|---|---|
| `git submodule` | No (whole repo) | Manual `submodule update` | — | No |
| Manual copy-paste | Yes | None | Manual | Yes |
| **RepoGraft** | **Yes (sparse + subpath)** | **Scheduled / Webhook** | **Yes (`Safe` / `Prune`)** | **Yes** |

RepoGraft runs locally as a lightweight FastAPI service + web dashboard. You define upstream sources and `from → to` path rules once; background workers pull updates, forward only changed files, clean up orphaned targets, and commit/push on schedule.

---

## How It Works

```mermaid
flowchart LR
    U["Upstream Repos\n(GitHub / Local)"] -->|1. Blobless + Sparse Pull| C[".data/ Cache\nor Nearest .git Root"]
    C -->|2. Orphan Check| O["memory.json Diff\n(git rm stale targets)"]
    O -->|3. Path Forward| F{"Mode?"}
    F -->|Prune| P["Exact Mirror\n(delete extra files)"]
    F -->|Safe| S["Additive Copy\n(preserve local files)"]
    P & S -->|4. Group by Upstream| G["git commit + push"]
```

### Key Capabilities

- **Blobless & Sparse Checkouts:** Clones and fetches with `--filter=blob:none` and `git sparse-checkout` so large upstream repositories only materialize the subpaths referenced by your forward rules.
- **Per-Rule `Prune` vs `Safe` Mode:**
  - **`Prune`** treats the destination as a strict mirror (ideal for vendor directories like `skills/storage/anthropics_skills`), removing files deleted upstream.
  - **`Safe`** copies and updates matching files without deleting existing local files in shared directories (ideal for `.agents/`, `src/`, or `helpers/`).
- **Path & Repository Safety Guards:**
  - Enforces existing absolute directories on project creation (never creates orphan folders).
  - Resolves the nearest `.git` root when an upstream points to a repository subfolder, and automatically disables `sparse-checkout` on working repositories so local files are never hidden.
  - Aborts auto-prune if a destination targets `.git`, a project root, or system/core directories.
- **Orphan & Git Index Cleanup:** Removing or renaming a forward rule deletes stale files from disk and unstages them via `git rm --cached`.
- **Persistent Workers Across Restarts:** Projects with `status: "running"` automatically resume their background sync loops on server startup.
- **Interactive Folder Browser & Live Validation:** Browse local directories directly from the UI with `.git` branch detection and live path validation.
- **Webhook & Tailscale Funnel Support:** Trigger instant syncs via HTTP webhooks or inspect/toggle Tailscale Funnel exposure from the dashboard.

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/mdnaimul22/repograft.git
cd repograft
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Update `.env` with your local credentials:

```dotenv
APP_ENV=development
API_HOST=127.0.0.1
API_PORT=8000
GM_USERNAME=admin
GM_PASSWORD=change_this_password
```

### 3. Start the server

```bash
python main.py
```

Open **`http://127.0.0.1:8000`** (or the configured `API_HOST:API_PORT`) in your browser.

---

## Configuration

### Environment Variables (`.env`)

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | Runtime environment (`development` / `production`) |
| `LOG_DIR` | `logs` | Directory for rotating layer logs (`core.log`, `service.log`, `router.log`, `main.log`) |
| `DATA_DIR` | `data` | Directory storing `projects.json` and per-project configs |
| `API_HOST` | `127.0.0.1` | Server bind host |
| `API_PORT` | `8000` | Server bind port |
| `GIT_AUTO_PUSH` | `true` | Default auto-push setting for new projects |
| `GIT_BRANCH` | `main` | Default target branch |
| `SYNC_INTERVAL_MINUTES` | `10` | Default background sync interval |
| `SYNC_POLL_SECONDS` | `60` | Config hot-reload poll interval |
| `GM_USERNAME` | `admin` | Dashboard login username |
| `GM_PASSWORD` | — | Dashboard login password |

### Example Project Rules

Each registered project stores `upstream.json`, `forward.json`, `automation.json`, and `memory.json` under `DATA_DIR/<project-id>/`:

**`upstream.json`**
```json
{
  "upstreams": [
    {
      "project_name": "anthropics-skills",
      "upstream_id": "6a944736",
      "pull": true,
      "sparse": true,
      "blobless": true,
      "branch": "main",
      "path": ".data/.anthropics-skills",
      "url": "https://github.com/anthropics/skills.git"
    }
  ]
}
```

**`forward.json`**
```json
{
  "forwards": [
    {
      "enabled": true,
      "prune": true,
      "project_name": "anthropics-skills",
      "upstream_id": "6a944736",
      "forward_id": "5990b0bd",
      "from": ".data/.anthropics-skills/skills",
      "to": "skills/storage/anthropics_skills"
    }
  ]
}
```

---

## Architecture

RepoGraft follows a strict unidirectional dependency model (`config` / `schema` / `helpers` → `core` / `providers` → `services` → `routers` → `main.py`):

```text
repograft/
├── main.py                      # FastAPI entrypoint, static mount, worker restore on startup
├── src/
│   ├── config/                  # Settings, sandboxed file I/O, path & .git root utilities
│   ├── schema/                  # Pydantic v2 data contracts
│   ├── helpers/                 # Rate limiter, scanner ban, timestamps, typed exceptions
│   ├── core/
│   │   ├── validators/          # Upstream, forward, prune & sparse-checkout path rules
│   │   ├── project.py           # Thread-safe project registry & config linking
│   │   ├── forwarder.py         # Incremental mtime copy & protected auto-prune engine
│   │   ├── orphan.py            # Orphan rule detection against memory.json
│   │   ├── upstream.py          # Sparse subpath extraction
│   │   ├── classifier.py        # Upstream-grouped commit message classification
│   │   └── watcher.py           # Hot-reload config watcher
│   ├── providers/               # Git subprocess & Tailscale CLI wrappers
│   ├── services/                # WorkerPool, SyncService, UpstreamService, ForwardService, FilesystemService
│   └── routers/                 # Auth, Projects, Webhooks, System & FS endpoints
├── static/                      # AlpineJS single-page dashboard (9 themes)
├── data/                        # Per-project JSON state (gitignored)
└── tests/                       # Unit & integration test suite
```

---

## API Reference

All endpoints (except `/api/auth/login` and authenticated webhook triggers) require an active HMAC-signed session cookie.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/login` | Authenticate and issue session cookie |
| `POST` | `/api/auth/logout` | Clear session cookie |
| `GET` | `/api/auth/check` | Check current authentication status |
| `GET` | `/api/projects` | List all registered projects |
| `POST` | `/api/projects` | Register an existing local directory as a project |
| `GET` | `/api/projects/{id}` | Get full project configuration |
| `PUT` | `/api/projects/{id}` | Validate and update upstreams, forwards, git, or schedule |
| `DELETE` | `/api/projects/{id}` | Stop worker and delete project registration |
| `POST` | `/api/projects/{id}/run` | Start background sync worker (`status="running"`) |
| `POST` | `/api/projects/{id}/stop` | Stop background sync worker (`status="idle"`) |
| `GET` | `/api/system/fs/browse` | Browse server directories for interactive path selection |
| `POST` | `/api/system/fs/validate` | Validate path existence and inspect `.git` branch |

---

## Security

- **Stateless HMAC-SHA256 Sessions:** Signed HTTP cookies survive server restarts.
- **Rate Limiting & Scanner Ban:** 60 req/min per IP; automatic 1-hour ban after repeated probes to `.env`, `.git`, or admin paths (with localhost/private subnet allowlist).
- **Sandboxed File Operations:** All runtime file I/O is confined to `PROJECT_ROOT` and registered project directories.

---

## Testing

```bash
pytest tests/ -v
```

```text
213 passed
```

---

## License

MIT — see [LICENSE](LICENSE).
