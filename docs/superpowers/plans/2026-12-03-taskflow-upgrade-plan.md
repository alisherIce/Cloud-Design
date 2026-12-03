# TaskFlow Todoist and Google Calendar Upgrade Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn TaskFlow into a polished, Todoist-inspired task manager with optional two-way Google Calendar sync and a working Docker Desktop Kubernetes deployment.

**Architecture:** Keep the current NGINX frontend, vanilla JavaScript, FastAPI users/tasks services, and PostgreSQL. Expand the tasks service for projects, labels, scheduling, and Google OAuth; rebuild the frontend as static local assets; preserve the existing Compose database volume and Kubernetes PVC.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, PostgreSQL, vanilla JavaScript/CSS, NGINX, Docker Compose, Kubernetes, Google Calendar API OAuth 2.0.

**Spec:** `docs/superpowers/specs/2026-12-03-taskflow-todoist-calendar-design.md`

## Global Constraints

- Keep Compose host publishing bound to `127.0.0.1` and preserve the named `taskflow-showcase_pgdata` volume.
- Use browser-local IANA timezone for task input/display; store timed instants in UTC and preserve all-day values as date-only.
- Keep Google Calendar optional; absent credentials must not stop startup or non-calendar task features.
- Request only `calendar.events.readonly` and `calendar.events.owned`; target the user's `primary` calendar.
- Encrypt Google refresh tokens with a stable key from environment configuration; never commit secrets or include them in Docker build context.
- Sync Google events only after the user connects and explicitly enables task sync. Calendar events not owned by TaskFlow remain read-only.
- Preserve existing PostgreSQL rows; use additive idempotent migrations and do not remove volumes/PVCs.
- Follow the supplied Todoist screenshot's warm off-white sidebar, coral-red accent, peach selected state, prominent quick-add composer, and spacious white task list while retaining TaskFlow branding.
- Do not add or run automated tests for this task. Verify through Compose configuration, HTTP/manual app workflows, and Kubernetes rollout/readiness checks.

## Review Focus

- Existing rows in the current Compose database must remain readable after new columns and tables are added; verify by querying the old task endpoint before and after migration.
- Date-only tasks must not shift to the previous or next day when browser timezone differs from server UTC; verify with an all-day task in a non-UTC browser timezone.
- Quick-add parsing must preserve unrecognized words in the task title and present parsed date/priority chips for editing; verify with recognized and mixed-phrase entries.
- Duplicate sync requests and Google event edits must update the stored event mapping instead of creating duplicate TaskFlow events; verify by syncing the same scheduled task twice and checking its single event ID.
- Missing OAuth configuration, revoked consent, and stale sync tokens must produce clear recoverable UI states while the task app remains usable.

---

### Task 1: Extend the task data model and API

**Files:**
- Create: `tasks/app/database.py`
- Create: `tasks/app/models.py`
- Create: `tasks/app/schemas.py`
- Modify: `tasks/app/main.py`
- Modify: `tasks/requirements.txt`
- Modify: `tasks/Dockerfile`

**Interfaces:**
- `Task`: `id`, `owner_id`, `title`, `description`, `done`, `priority` (1 highest through 4 lowest), nullable `project_id`, `due_at_utc`, nullable `local_due_date`, `is_all_day`, nullable `duration_minutes`, `updated_at_utc`, `google_event_id`, and `google_sync_suppressed`.
- `Project`: `id`, `owner_id`, `name`, `color`, `created_at_utc`.
- `Label`: `id`, `owner_id`, `name`, `color`; many-to-many task membership through `task_labels`.
- API: preserve `GET /tasks`, `POST /tasks`, `PATCH /tasks/{id}`, and `DELETE /tasks/{id}`. Add `GET/POST /projects`, `PATCH/DELETE /projects/{id}`, `GET/POST /labels`, `PATCH/DELETE /labels/{id}`. Extend `GET /tasks` with `view`, `project_id`, `label_id`, `priority`, `completed`, `q`, `from`, and `to` query parameters.
- Every task/project/label query is restricted to the authenticated `owner_id`; preserve `/healthz` and `/info`.

- [ ] Create SQLAlchemy models and a database initializer that first runs `create_all`, inspects the existing `tasks` table, and adds missing nullable/defaulted columns without dropping rows.
- [ ] Implement project/label CRUD and scoped task list filters with response shapes documented in OpenAPI.
- [ ] Implement task create/update/complete/delete; validate priority 1–4, labels belong to the current owner, duration is positive, and timed instants are offset-aware.
- [ ] Keep the legacy empty-body `PATCH /tasks/{id}` completion toggle working for the current interface; use explicit completion fields for the new interface.
- [ ] Manually verify Compose schema migration preserves the current `taskflow-showcase_pgdata` volume, then inspect API health and scoped project/task responses.

### Task 2: Implement secure Google OAuth and calendar sync

**Files:**
- Create: `tasks/app/google_calendar.py`
- Modify: `tasks/app/models.py`
- Modify: `tasks/app/schemas.py`
- Modify: `tasks/app/main.py`
- Modify: `tasks/requirements.txt`
- Modify: `compose.yaml`
- Modify: `.env.example`
- Modify: `.gitignore`
- Modify: `.dockerignore`
- Modify: `frontend/default.conf.template`
- Modify: `k8s/00-namespace-config.yaml`
- Modify: `k8s/30-tasks.yaml`

**Interfaces:**
- `GET /calendar/google/status`: returns configured, connected, sync-enabled, and connected-account status.
- `GET /calendar/google/connect`: requires a TaskFlow bearer token and returns an OAuth authorization URL after recording single-use, 10-minute state in PostgreSQL.
- `GET /calendar/google/callback`: validates/consumes state, exchanges the code, encrypts and stores the refresh token, then redirects to the frontend.
- `POST /calendar/google/sync`: refreshes primary-calendar events for the requested date window and synchronizes opted-in TaskFlow tasks.
- `PATCH /calendar/google/settings`: updates the user's task-sync toggle.
- `POST /calendar/google/disconnect`: clears local tokens, cached events, and sync tokens without deleting Google Calendar events.
- `GET /calendar/events?from=...&to=...`: returns cached Google events and TaskFlow events for Today/Upcoming.
- `google_calendar.py` exposes `build_authorization_url(user_id)`, `exchange_code(code)`, `list_events(connection, start, end)`, and `upsert_task_event(connection, task)`; map a TaskFlow task to one Google event by stored event ID and private `taskflowTaskId` property.

- [ ] Add Google OAuth/API client libraries and Fernet encryption support with pinned versions compatible with Python 3.12.
- [ ] Add `CalendarConnection`, `CalendarEventCache`, and `OAuthState` models; implement single-use state verification and refresh-token encryption/decryption.
- [ ] Add OAuth and event routes with clear missing-configuration/revoked-grant errors; use exact redirect URI from `GOOGLE_REDIRECT_URI`.
- [ ] Implement incremental event refresh using Google `syncToken`; on invalid/expired token, clear it and fetch the visible range again.
- [ ] Sync scheduled tasks only when enabled. TaskFlow updates synchronize title/time/duration; linked Google edits synchronize those fields back on the next refresh. Resolve simultaneous edits by later modified timestamp, with Google winning exact ties.
- [ ] Confirm before deleting a Google event when a task is deleted or unscheduled. A Google-side event deletion leaves the task and date in TaskFlow but marks it unsynced until the user chooses to sync it again.
- [ ] Route `/api/calendar/*` through NGINX to the tasks service. Add optional OAuth variables and a generated encryption-key placeholder to `.env.example`; exclude local secret files from Git/Docker contexts.
- [ ] Add optional Kubernetes Secret references for Google client ID, client secret, redirect URI, and token encryption key; startup remains healthy when these values are absent.
- [ ] Manually verify missing-config state, OAuth URL/state generation, idempotent event mapping, and database migration behavior. Do not use a real Google account until credentials are supplied through local configuration.

### Task 3: Build the Todoist-inspired workspace and quick-add flow

**Files:**
- Modify: `frontend/index.html`
- Create: `frontend/styles.css`
- Create: `frontend/app.js`
- Modify: `frontend/Dockerfile`
- Modify: `frontend/default.conf.template`

**Interfaces:**
- Keep same-origin `/api/users/*`, `/api/tasks/*`, and `/api/calendar/*` requests with the existing bearer token.
- Views: Inbox (unscheduled), Today, Upcoming (rolling 90 days, navigation in 30-day windows), project, label, search, and completed tasks.
- Task editor fields: title, description, project, multiple labels, priority, all-day or timed date, duration, and completion state.
- Quick-add recognizes English `today`, `tomorrow`, weekday names, `at 3pm`/`15:00`, `morning`/`afternoon`/`evening`, and `p1`–`p4`; unmatched text remains in the title. Parsed details appear as editable chips before save.

- [ ] Split the current inline HTML/CSS/JavaScript; implement responsive sidebar, TaskFlow setup-progress card, add-task action, search, Inbox/Today/Upcoming/More, Projects, account controls, and the screenshot-matched visual system.
- [ ] Implement quick-add parser with browser-local timezone conversion, editable parsed-value chips, keyboard submit, and accessible labels/status messages.
- [ ] Implement task editor/list rendering using DOM text nodes; add project/label management, priority and date chips, filters, and confirmation for deleting synced tasks/events.
- [ ] Implement Today/Upcoming mixed lists with read-only Google event cards, sync status, Connect, Sync now, Sync scheduled tasks, and Disconnect controls.
- [ ] Add setup card progress from real workspace state (first project, first task, first scheduled task, calendar connected); allow dismissal without losing data.
- [ ] Manually inspect the desktop layout against the supplied screenshot and check the narrow layout, quick-add parsing, CRUD flows, empty/error states, and OAuth-unconfigured state in the browser.

### Task 4: Upgrade Docker/Kubernetes rollout and user documentation

**Files:**
- Modify: `compose.yaml`
- Modify: `k8s/20-users.yaml`
- Modify: `k8s/30-tasks.yaml`
- Modify: `k8s/40-frontend.yaml`
- Modify: `k8s/50-hpa.yaml`
- Modify: `README.md`
- Modify: `PRESENTATION_GUIDE.md`

**Interfaces:**
- Compose application URL remains `http://localhost:8082`; Kubernetes uses `kubectl port-forward -n taskflow service/frontend 8083:80` and `http://localhost:8083`.
- Kubernetes image policy remains `IfNotPresent` for locally built Docker Desktop images. Keep existing namespace, PostgreSQL PVC, probes, requests/limits, three task replicas, and HPA behavior.
- Google setup documentation names the required Calendar API scopes and exact local redirect URIs; credentials are supplied using an ignored local env file and an operator-created Kubernetes Secret.

- [ ] Add OAuth/public URL configuration to Compose with local-only defaults, keep port publishing bound to loopback, and keep database volume name unchanged.
- [ ] Update Kubernetes environment variables and probes; preserve the PVC and update only application images/manifests.
- [ ] Rewrite README setup steps for local OAuth credentials, Compose, Docker Desktop Kubernetes, sync controls, task features, rollback, and troubleshooting; update the presentation guide to match the new UI and honest demo scope.
- [ ] Run `docker compose config --quiet`, rebuild/restart Compose, inspect all service health, and manually check the web/API flows without removing `taskflow-showcase_pgdata`.
- [ ] Build local images and apply manifests to the active `docker-desktop` context; check `kubectl rollout status`, pod readiness, service/Ingress, HPA, and PVC without deleting existing resources.
- [ ] Start a loopback port-forward on 8083, inspect the Kubernetes-hosted page, package the final source folder into `outputs/TaskFlow-Cloud-Microservices.zip`, and verify the archive contents.


## Implementation status

- The TaskFlow workspace, task API, OAuth backend, Docker Compose image set, and Docker Desktop Kubernetes manifests are implemented and deployed.
- The existing Compose database volume remains in place; manual query after both deployments returned one account and two task rows.
- OAuth is wired but not connected to a Google account because no client ID/secret were supplied. The local OAuth URI is `http://localhost:8082/api/tasks/calendar/google/callback`; the Kubernetes port-forward URI is `http://localhost:8083/api/tasks/calendar/google/callback`.
- Manual checks were used; the automated tests were not run.
