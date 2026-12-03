# TaskFlow productivity and Google Calendar design

## Intent

Upgrade TaskFlow from a classroom CRUD example into a polished personal task manager that demonstrates cloud-native design. The user asked for a Todoist-like workflow, Google Calendar integration, Docker, and the already running Docker Desktop Kubernetes cluster.

## Current state

The app is in `outputs/taskflow`. It has a static NGINX frontend, separate FastAPI users and tasks services, PostgreSQL, a Compose stack at `http://localhost:8082`, and Kubernetes manifests. The Docker Desktop Kubernetes context is ready; namespace `taskflow` does not exist. The active Compose database volume is named `taskflow-showcase_pgdata` and must be preserved. The app currently supports only title, completion, and deletion for tasks.

## Goals

- Make a responsive task manager with Inbox, Today, Upcoming, project views, search, and useful empty states.
- Let a user organize tasks by project and multiple labels, set priority, add a description, and schedule a date, start time, and duration.
- Parse common English quick-add tokens for today/tomorrow/weekdays, clock times, morning/afternoon/evening, and `p1`–`p4`; show the parsed date and priority as editable chips before saving.
- Define Upcoming as a rolling 90-day view with date-range navigation; include all future scheduled tasks in the selected range and fetch Google Calendar events for the same range.
- Support create, read, update, complete, and delete for tasks, projects, and labels, with user ownership enforced by the API.
- Add Google OAuth 2.0 so users can connect one Google account, see primary-calendar events in Today/Upcoming, and sync scheduled TaskFlow tasks to Google Calendar after enabling sync.
- Keep calendar access optional. The task app remains usable when Google OAuth is not configured or connected.
- Preserve the existing Docker Compose startup and classroom Kubernetes scenarios, and deploy the upgraded app to the active Docker Desktop cluster.
- Preserve existing PostgreSQL rows through additive, repeatable schema migrations.

## Non-goals

- Exact Todoist feature parity, team workspaces, shared projects, comments, file attachments, AI-powered natural-language parsing, recurring tasks, push notifications, or mobile-native apps.
- Public production deployment, Google OAuth app verification, or creation of Google Cloud credentials on the user's behalf.
- Importing Google Calendar events as editable TaskFlow tasks. Calendar events remain read-only in TaskFlow.

## Design calls

- Keep the current Python/FastAPI, vanilla JavaScript, NGINX, PostgreSQL, Docker Compose, and Kubernetes stack. This avoids a framework migration and keeps the project teachable as a solo cloud-design assignment.
- Follow the user-provided Todoist screenshot as the visual reference: a warm off-white left rail, coral-red primary accent, soft peach selected navigation, generous white workspace, rounded task rows and controls, and an unmistakable task-entry bar near the top of the main view. Keep the TaskFlow name and a small original mark.
- Build a Todoist-like desktop workspace with a compact account header, dismissible “Set up TaskFlow” progress card, prominent Add task action, Search, Inbox, Today, Upcoming, a More section for labels/filters, and a Projects list. The main pane has the selected view title, quick-add composer, and clean list rows; a task form reveals priority, project, labels, due date, time, and duration. At narrow widths the rail becomes a drawer and the task list remains usable.
- Quick-add parses a deliberately small set of English date/time words and `p1`–`p4` priority markers locally in the browser. Parsed values appear as editable chips; unrecognized text remains part of the task title. No external AI service is used.
- Split the existing inline frontend into focused HTML, CSS, and JavaScript files. Use locally defined icons and assets so the design does not depend on third-party font or image hosts.
- Store project, label, priority, description, due timestamp, duration, and Google event linkage in PostgreSQL. Existing task columns are upgraded additively; do not drop or recreate the named volume.
- Interpret timed tasks in the browser's IANA timezone and store instants in UTC. Keep all-day task dates as date-only values so they do not shift across timezones.
- Use the Google web-server OAuth flow with a single-use, expiring state value stored in PostgreSQL. Request `calendar.events.readonly` to show primary-calendar events and `calendar.events.owned` to create/update/delete TaskFlow-owned events on the user's primary calendar. Do not request permission to share calendars or change calendar settings.
- Sync only after the user connects Google and turns on “Sync scheduled tasks.” Timed tasks are mirrored as events on the primary calendar. TaskFlow task edits update the linked event, and edits to that linked event's title/date/time/duration in Google update the TaskFlow task on the next sync. Other Google events are displayed read-only. If both sides changed since the last sync, the side with the later modified timestamp wins; Google Calendar wins an exact timestamp tie.
- Deleting a linked task asks whether to delete its Google event. If a user removes a task's date or time, TaskFlow asks before removing its linked event; canceling keeps the prior schedule. If someone deletes a linked event in Google Calendar, the TaskFlow task remains scheduled but is marked unsynced until the user chooses to sync it again.
- Refresh Google events when Today/Upcoming loads and when the user selects “Sync now.”
- Store refresh tokens encrypted at rest with a dedicated environment-provided encryption key. Keep the Google client secret and encryption key out of source control and container build contexts. Disconnecting removes the local tokens and cached event list; it leaves existing Google Calendar events alone.
- Store Google credentials in a local ignored `.env` for Compose and an operator-created Kubernetes Secret. OAuth must be configured with a redirect URI matching the chosen local URL. Compose uses port 8082; Kubernetes access uses `kubectl port-forward` on port 8083 so both deployments can stay available alongside Jenkins on port 8080.
- Google Calendar OAuth setup is a user-controlled prerequisite. Google requires OAuth client credentials and an exact registered redirect URI; the app will show a clear setup state until those values exist. The implementation will include instructions, but will not read or transmit the user's Google credentials through chat.

## Approaches considered

1. **Full Google Calendar OAuth integration — selected.** Read calendar events in TaskFlow and sync scheduled tasks into Google Calendar with explicit connection and sync controls. This matches the user's request and Todoist-style integration most closely. It adds token handling and requires the user to create an OAuth client in Google Cloud.
2. **Calendar links and `.ics` export.** Easier to configure and useful without OAuth, but imported events do not remain in sync and Google Calendar events cannot appear inside TaskFlow. The user selected the full OAuth approach.
3. **Stop at the current Docker CRUD app.** Smallest change, but it would not deliver the requested productivity workflows or calendar integration.

## Components and behavior

### Frontend

- Authenticated Todoist-inspired workspace with Inbox, Today, Upcoming, search, project navigation, a dismissible setup-progress card, and a keyboard-accessible quick-add composer.
- Upcoming uses a rolling 90-day range and can move forward or backward by 30 days; scheduled tasks and Google events use the same visible range.
- Quick-add recognizes `today`, `tomorrow`, weekday names, `at 3pm`-style times, morning/afternoon/evening, and `p1`–`p4`; it previews parsed fields as editable chips and preserves unrecognized words in the title.
- Task editor with title, description, project, multiple labels, priority, date, time, and duration, using a compact row editor and an expanded details view.
- Task actions for edit, complete, and delete. Preserve the existing user-owned CRUD boundary.
- Today and Upcoming combine editable TaskFlow tasks with read-only Google Calendar events. Include a manual calendar sync action and a visible connected/disconnected state.
- Calendar settings expose Connect, sync toggle, Sync now, and Disconnect. Show an explicit consent explanation before starting OAuth.
- On unsupported or missing OAuth configuration, show setup guidance instead of a broken button.

### APIs and data

- Users service retains registration/login and signed TaskFlow tokens.
- Tasks service owns task/project/label CRUD plus calendar OAuth and API calls. NGINX routes `/api/calendar/*` to the tasks service.
- OAuth start requires the TaskFlow bearer token, records a short-lived single-use state bound to the user, and redirects to Google. The callback verifies and consumes state before exchanging the code.
- Google events use `calendarId=primary`; TaskFlow events carry a private TaskFlow task ID and are also linked by a stored Google event ID. This makes sync idempotent and avoids creating duplicates.
- Persist Google sync tokens for incremental event refresh; if Google rejects a stale token, perform a fresh bounded event fetch and save the new token.
- Migration adds the new task columns and creates project, label, multi-label task-label, calendar-connection, cached-event, and pending-OAuth-state tables without dropping existing data.
- A scheduled task with a time and positive duration creates an event only when sync is enabled. Completion marks the mirrored event complete. Task title/date/time/duration edits sync in both directions; task description, project, labels, and priority stay TaskFlow-only. Task deletion and unscheduling use the confirmation behavior defined above. Removing the Google connection never deletes Google events.

### Docker and Kubernetes

- Compose remains the one-command local stack, uses a named PostgreSQL volume, health checks, loopback-only published ports, and optional Google OAuth environment values.
- Kubernetes continues to use the `taskflow` namespace, PostgreSQL PVC, API Deployments and Services, frontend, Ingress, probes, resource limits, and tasks HPA. Task API images remain locally loadable with `IfNotPresent` for Docker Desktop.
- Add optional OAuth environment variables through a Kubernetes Secret. The app starts normally when they are absent.
- Deploy to the currently active Docker Desktop cluster after image build; expose it with a loopback `kubectl port-forward` on port 8083. Do not delete the Compose volume or Kubernetes PVC during upgrade.

## Constraints and risks

- No Google OAuth client credentials are currently configured. Calendar API sync cannot be completed end-to-end until the user creates a Google Cloud OAuth web client, enables the Calendar API, adds `http://localhost:8082/api/calendar/google/callback` and `http://localhost:8083/api/calendar/google/callback` as authorized redirect URIs, and stores the client ID/secret locally or in Kubernetes Secrets.
- Until a Google account grants consent, TaskFlow features and local Kubernetes deployment must work with Calendar marked “not connected.”
- The current project uses sample classroom secrets. Do not reuse them on an internet-facing cluster.
- OAuth refresh-token encryption requires a stable encryption key across service replicas and restarts; losing it requires reconnecting Google Calendar.
- Google API quota, revocation, expired grants, and user account changes must surface as recoverable reconnect messages, not crash the task service.

## Acceptance outcomes

- Existing Compose stack upgrades without clearing its database volume and reaches healthy state.
- A user can create and manage projects, multiple labels per task, scheduled tasks, priorities, and descriptions; search and the Inbox/Today/Upcoming views return the right user-owned records.
- Quick-add creates the expected title, date/time, and priority for supported English tokens while leaving unknown words in the title.
- Without Google credentials, the app stays healthy and clearly explains Calendar setup.
- With credentials and user consent, TaskFlow lists primary-calendar events, creates one Google event for a scheduled task when sync is enabled, updates the same event after task edits, and asks before deleting the linked event when the task is deleted.
- An edit to a linked event's title/date/time/duration in Google Calendar updates its TaskFlow task on the next sync; a deleted Google event does not delete its TaskFlow task.
- Kubernetes workloads become Ready in the active Docker Desktop cluster, retain existing autoscaling and self-healing behavior, and are reachable using the documented port-forward command.

## Source references

- Todoist's Calendar integration shows Google Calendar events in planning views and can sync time-blocked tasks to a calendar: [Todoist Calendar integration](https://www.todoist.com/help/todoist/integrations/use-the-calendar-integration-rCqwLCt3G).
- Google requires OAuth authorization credentials and exact redirect URIs for web-server authorization: [Google OAuth for web-server apps](https://developers.google.com/identity/protocols/oauth2/web-server?hl=en).
- Google documents separate read-only event and owner-event read/write scopes: [Google Calendar API scopes](https://developers.google.com/workspace/calendar/api/auth).
- Google Calendar event reads support incremental synchronization tokens: [Google Calendar events.list](https://developers.google.com/workspace/calendar/api/v3/reference/events/list?hl=en).
