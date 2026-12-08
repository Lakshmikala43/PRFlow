# PRFlow — Automated GitHub Pull Request Platform

**PRFlow** is a full-stack developer web application (React + Vite frontend, Python + Flask REST API backend, SQLite database, GitPython, and GitHub REST API integration) that connects to real GitHub repositories, analyzes source files for genuine improvements, requires explicit batch confirmation (default **100** PRs in batches of **10**), creates isolated Git branches, validates and commits real changes, pushes to GitHub, and opens genuine Pull Requests.

---

## Features

- **Real GitHub Integration**: Authenticates with a GitHub Personal Access Token (encrypted at rest using Fernet in SQLite; never exposed to frontend code or logs) and creates genuine branches, commits, pushes, and Pull Requests via the GitHub REST API.
- **Repository Connection & Permission Verification**: Validates GitHub repository URLs, extracts owner/repository, checks push/write permissions, displays default branch, language, stars, and existing open/closed PR counts.
- **Genuine Multi-Category Code Analysis**:
  - **Code Quality** (AST unused import removal, `.editorconfig`, formatting/trailing-newline fixes)
  - **Documentation** (module docstrings, JSDoc comments, `CONTRIBUTING.md`)
  - **Unit Testing** (auto-generated `pytest` tests validated with `pytest` before committing)
  - **Bug Fixes** (bare `except:` narrowing, `== None` / `!= None` identity comparisons)
  - **Refactoring** (redundant boolean `if/else` return simplification)
  - **Security Improvements** (`requests` HTTP timeouts, `yaml.safe_load`, Flask `FLASK_DEBUG` guard, `rel="noopener noreferrer"`, `.gitignore` hardening, `SECURITY.md`)
- **Default 100 PR Batch Workflow**:
  - Default Pull Request target is **100** (editable 1–500).
  - Organizes approved proposals into batches of **10 PRs** (configurable) requiring **explicit user confirmation** before each batch is published.
  - Supports **Pause**, **Resume**, **Skip Batch**, and **Cancel**, plus GitHub API rate-limit detection and error recovery.
  - If fewer than 100 genuine non-duplicate improvements exist in a repository, only valid PRs are created and the exact result is reported.
- **Analytics, PR History & Activity Logs**: Live GitHub status synchronization (`open`, `closed`, `merged`), distinction between pre-existing repository PRs and PRFlow-generated PRs, clickable links to real GitHub PRs, and a full audit log.

---

## Project Structure

```text
PRFlow/
├── frontend/               # React + Vite developer dashboard
├── backend/
│   ├── app/                # Flask app factory and configuration
│   ├── routes/             # REST API endpoints (/api/*)
│   ├── services/           # GitHub REST API, GitPython, analyzer, and workflow orchestration
│   ├── models/             # SQLite schema and CRUD data access layer
│   ├── utils/              # URL validation, secret redaction, token encryption, logging
│   └── run.py              # Flask entrypoint
├── database/               # SQLite database file (created automatically)
├── logs/                   # Rotating application logs (tokens automatically redacted)
├── tests/                  # Pytest unit, Git, API, and optional live GitHub integration tests
├── .env.example            # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Windows Installation & Execution Instructions

### Prerequisites

- **Python 3.10+** (`python --version`)
- **Node.js 18+** & **npm** (`node --version`, `npm.cmd --version`)
- **Git** (`git --version`)

### 1. Configure Environment Variables

Open PowerShell in the `PRFlow` directory:

```powershell
Copy-Item .env.example .env
```

(Optional) Edit `.env` to set a custom `SECRET_KEY` or `GITHUB_TOKEN` (you can also enter your GitHub Personal Access Token directly in the PRFlow UI under **Settings** or **Connect Repository**).

### 2. Install Backend Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Install Frontend Dependencies

*(Note: On Windows systems where PowerShell script execution restricts `npm.ps1`, use `npm.cmd`.)*

```powershell
cd frontend
npm.cmd install
cd ..
```

### 4. Start the Backend Server (Terminal 1)

From the `PRFlow` root directory:

```powershell
.\.venv\Scripts\python.exe -m backend.run
```

The Flask API starts on `http://127.0.0.1:5000`.

### 5. Start the Frontend Dev Server (Terminal 2)

```powershell
cd frontend
npm.cmd run dev
```

Open **`http://localhost:5173`** in your browser.

---

## Running Tests

Run the automated test suite from the `PRFlow` root directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

To run the optional live GitHub integration test against a dedicated test repository you own:

```powershell
$env:PRFLOW_TEST_TOKEN="ghp_your_test_token"
$env:PRFLOW_TEST_REPO="https://github.com/your-username/your-test-repo"
.\.venv\Scripts\python.exe -m pytest tests/test_live_github_integration.py -v
```

---

## Backend API Endpoints

- `POST /api/github/connect` — Authenticate GitHub PAT and store encrypted token
- `GET /api/github/status` — Check active connection metadata (never exposes token)
- `POST /api/repository/validate` — Validate GitHub URL, permissions, and PR counts
- `GET /api/repository/details` — Retrieve repository details
- `POST /api/repository/analyze` — Clone repository and generate genuine proposals
- `POST /api/improvements/preview` — Preview diffs and proposal details
- `POST /api/pull-requests/generate` — Prepare approved proposals into confirmation batches
- `POST /api/pull-requests/batches/<batch_id>/approve` — Approve and publish a batch to GitHub
- `GET /api/pull-requests` — List tracked Pull Requests
- `GET /api/pull-requests/status` — Poll job, batch, and progress status
- `POST /api/pull-requests/sync` — Sync live PR statuses (`open`/`closed`/`merged`) from GitHub
- `GET /api/dashboard/analytics` — Dashboard & analytics metrics
- `GET /api/activity-logs` — Structured audit logs
