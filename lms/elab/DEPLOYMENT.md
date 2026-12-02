# Izensphere e-Lab — Architecture & Deployment Guide

## 1. Architecture Overview

Izensphere e-Lab is implemented as a dedicated Frappe module (`ELab`) inside the `lms` app, reusing existing `LMS Course`, `LMS Enrollment`, `LMS Batch`, `LMS Batch Enrollment`, `Course Instructor`, and `User` records without duplicating enrollment tables.

### Backend (`lms/elab/`)
- **DocTypes (`lms/elab/doctype/`)**:
  - `Programming Lab`, `Lab Experiment`, `Lab Test Case`, `Lab Assignment`, `Lab Enrollment`, `Lab Draft`, `Lab Execution`, `Lab Submission`, `Lab Evaluation`, `e-Lab Settings` (Single)
  - Child tables: `Allowed Languages`, `Test Case Results`, `Evaluation Criteria`, `Evaluation Rubric`, `Experiment Attachments`, `Additional Program Files`
- **Permissions (`lms/elab/permissions.py`)**: Enforced at both Frappe DocType (`has_permission` / `permission_query_conditions`) and `@frappe.whitelist()` API levels. `Lab Test Case` denies direct `read` access to `LMS Student`.
- **Execution Engine (`lms/elab/execution/`)**:
  - `language_registry.py`: Supports Python, Java, C, C++, JavaScript, SQL, PHP with starter templates and dynamic Judge0/Piston language mapping.
  - `judge0_adapter.py`: Official Judge0 REST API integration (`/submissions`, `/submissions/batch`, `/languages`, `/about`).
  - `piston_adapter.py`: Piston API v2 integration (`/runtimes`, `/execute`).
  - `sql_execution_adapter.py`: Isolated per-request in-memory SQLite execution (`sqlite3`), blocking `ATTACH`, `DETACH`, `PRAGMA`, `LOAD_EXTENSION`, `VACUUM`, `sqlite_master` and never connecting to MariaDB.
  - `execution_service.py`: Rate limiting (`frappe.cache`), payload size validation, output truncation, explicit fallback control, execution logging, and engine comparison.
- **Evaluation & Grading (`lms/elab/evaluation.py`)**: Automatic test-case grading, hidden test case masking for students, manual & combined evaluation with `Lab Evaluation` audit trail.
- **APIs & Reports (`lms/elab/api.py`, `lms/elab/reports.py`)**: Full type-annotated whitelisted endpoints and CSV report exports.

### Frontend (`frontend/src/`)
- `monaco-editor` integrated via `CodeEditor.vue` (syntax highlighting, line numbers, light/dark themes, format, fullscreen, `Ctrl/Cmd+S`, `Ctrl/Cmd+Enter`).
- Standalone route `/elab` (`LabDashboard.vue`), `/elab/lab/:labName` (`ProgrammingLab.vue`), `/elab/experiment/:experimentName` (`LabExperiment.vue`), sidebar link `e-Lab`, and `e-Lab` tab inside `CourseDetail.vue`.

---

## 2. Installation & Migration on Existing Frappe Site

```bash
# 1. Install frontend dependencies and build
cd /apps/frappe-bench/apps/lms/frontend
yarn install
yarn build

# 2. Run database migrations (installs ELab DocTypes without resetting data)
cd /apps/frappe-bench
bench --site izensphere.lms.com migrate
bench --site izensphere.lms.com clear-cache
```

## 3. Execution Infrastructure Deployment

> **Security Requirement**: Student-submitted code must NEVER execute on the Frappe application server. Deploy Judge0 and/or Piston on isolated sandboxed hosts/containers.

### Judge0 (Self-Hosted Docker)
1. Provision a dedicated Linux VM/host with cgroups v1/v2 support.
2. Deploy Judge0 CE (`judge0/judge0`) with `judge0.conf` (`AUTHN_HEADER=X-Auth-Token`, `AUTHN_TOKEN=<strong-random-secret>`).
3. Restrict outbound network access from Judge0 worker containers (`ENABLE_NETWORK=false`).

### Piston (Self-Hosted Docker)
1. Deploy `ghcr.io/engineer-man/piston` on an isolated container host.
2. Install required language runtimes via Piston CLI (`python`, `gcc`, `java`, `node`, `php`, `sqlite3`).
3. Place behind an internal reverse proxy with bearer token authentication if exposed across hosts.

### Credential Configuration (Never Hardcode Secrets)
Configure either via **e-Lab Settings** in Frappe Desk (encrypted `Password` fields) or in `sites/<site>/site_config.json`:
```json
{
  "elab_judge0_base_url": "https://judge0.internal.example.com",
  "elab_judge0_api_key": "<secret-token>",
  "elab_piston_base_url": "https://piston.internal.example.com/api/v2/piston",
  "elab_piston_api_key": "<secret-token>"
}
```

## 4. Background Workers, Reverse Proxy & Monitoring
- Ensure Frappe `worker` (`bench worker --queue default`) and `schedule` processes are running in `Procfile` / Supervisor for asynchronous `submit_lab_solution(..., run_async=True)` jobs.
- Terminate TLS (HTTPS) at Nginx/Caddy in front of Frappe and execution providers.
- Monitor provider health via **e-Lab -> Engines** (`lms.elab.api.compare_execution_engines`).
- Back up MariaDB (`bench --site izensphere.lms.com backup --with-files`) before upgrades; `Lab Execution` and `Lab Submission` records are stored in MariaDB.
