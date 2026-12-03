# TaskFlow presentation guide

Use this as a short speaking outline alongside the project slides. The live commands are intentionally separate so you can rehearse without reading from the screen.

## Opening, about 30 seconds

“My project is TaskFlow, a small task manager designed to demonstrate cloud-native application design. I split it into a frontend, a user and authentication service, and a task service. Docker packages each service, PostgreSQL stores the data, and Kubernetes manages the running containers.”

## Architecture, about 1 minute

“The browser talks to the NGINX frontend. NGINX routes user requests to the users API and task requests to the tasks API. Kubernetes Services give each API a stable network address, even when individual pods are replaced. The tasks API has three replicas so requests can be distributed across copies. PostgreSQL stores both users and tasks, and a PersistentVolumeClaim keeps the database files when the database pod restarts.”

Point to the architecture diagram in the README. Explain that the setup card and the Google Calendar controls belong to the product workspace, while Kubernetes services, health checks, replicas, and storage support it underneath.

## Local app walkthrough, about 1 minute

1. Open **http://localhost:8082** for Compose or **http://localhost:8083** for Kubernetes.
2. Sign in or create a classroom demo account.
3. Add a task such as “Read chapter tomorrow at 7pm p2” and show its parsed date and priority.
4. Switch among Inbox, Today and Upcoming, then edit the task to set a project or label.
5. Point out the Google Calendar card; OAuth connects after Google Cloud credentials are configured.

Say: “The same TaskFlow UI works in Compose and Kubernetes. Kubernetes adds a separate deployment, three task replicas and a persistent PostgreSQL volume.”

## Kubernetes scenarios, about 2 minutes

### Self-healing

Delete one task pod and watch Kubernetes create a replacement. Explain that the Deployment keeps the requested number of replicas available.

### Scaling

Scale the tasks Deployment from three replicas to five. Show the pod list and explain that the Service routes requests to ready replicas.

### Rolling update and rollback

Load a new task service image, watch the rollout, then roll it back. The Deployment’s rolling strategy keeps an available replica count while the version changes.

### Persistent data

Restart the PostgreSQL pod and reload the browser. The task remains because the database uses a PersistentVolumeClaim.

The exact commands are in the “Evaluation demo” section of the README. Rehearse each scenario once before presenting; the optional HPA demo requires metrics-server and additional setup.

## Closing, about 20 seconds

“TaskFlow demonstrates the full path from a containerized application to a Kubernetes deployment. The main cloud design ideas are independent services, service discovery, horizontal scaling, self-healing, controlled updates, and persistent data. For a production version, I would add managed secrets, TLS, database migrations and backups, and stronger deployment automation.”

## Likely questions

**Why use microservices for a small task app?**
The app is intentionally small so the deployment concepts are easy to see. Separate services make independent deployment and scaling visible without a large codebase.

**How does the frontend find the APIs?**
NGINX routes `/api/users` and `/api/tasks`. In Kubernetes, each service is reached through its stable DNS name; the pod IP can change.

**What happens if a task pod crashes?**
The Deployment controller notices that a replica is missing and creates another pod. Readiness and liveness probes help Kubernetes decide when a pod can receive traffic and when it should be restarted.

**Does the database also scale to multiple replicas?**
No. The classroom version uses one PostgreSQL instance with persistent storage to keep the project understandable. A production architecture would use a managed database or a database operator with a tested backup and failover plan.

**Are the checked-in passwords production-ready?**
No. The repository contains local classroom demo values so the project can be run easily. They must be replaced and managed outside source control for a shared or production deployment.

## Before submission

- Fill in the real student ID in the assignment form; the brief contains a masked placeholder.
- Create the GitHub repository or replace the placeholder repository URL. Do not present a not-yet-created URL as a live repository.
- Run through the local walkthrough and Kubernetes scenarios once so the demo environment and commands are familiar.
