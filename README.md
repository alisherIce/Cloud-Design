# TaskFlow

**A cloud-native task manager built to demonstrate Docker, microservices, and Kubernetes.**

TaskFlow separates the browser interface, user authentication, and task API into independently deployable services. PostgreSQL stores accounts and tasks; Kubernetes supplies service discovery, health checks, self-healing, rolling updates, and persistent storage.

```mermaid
flowchart LR
  B[Browser] -->|HTTP| F[Frontend<br/>NGINX · TaskFlow UI]
  F -->|/api/users| U[Users API<br/>FastAPI]
  F -->|/api/tasks| T[Tasks + Calendar API<br/>FastAPI · 3 replicas]
  U --> P[(PostgreSQL)]
  T --> P
  P --- V[(Persistent volume)]
```

## Project presentation

[Download the 11-slide TaskFlow presentation (PPTX)](presentation/TaskFlow-Presentation-Final.pptx). It includes speaker notes and a stage demo outline. The slide deck and this repository show the project as it currently stands, including unfinished setup for Google OAuth credentials, HPA metrics, and registry publishing.

See [PRESENTATION_GUIDE.md](PRESENTATION_GUIDE.md) for the speaking script, demo commands, and likely questions.

## What the project demonstrates

- **Microservices:** a static NGINX frontend, a users/authentication API, and a task-management API.
- **Containerization:** small service-specific Docker images and a repeatable Docker Compose stack. The screenshot-inspired TaskFlow workspace includes Inbox, Today, Upcoming, projects, labels, priorities, natural-language quick add, and editable task details.
- **Kubernetes:** Deployments, Services, Ingress, ConfigMaps/Secrets, readiness and liveness probes, resource requests and limits, and a PostgreSQL PersistentVolumeClaim.
- **Scalability and availability:** three task API replicas, a Horizontal Pod Autoscaler, pod recovery, and rolling update/rollback demonstrations.
- **Task workflow:** fast Inbox, Today and Upcoming views, projects, labels, priorities, task editing and quick add with English date/time phrases.
- **Calendar integration:** optional Google OAuth connection, read-only display of other events, and opt-in synchronization for scheduled TaskFlow tasks.
- **Security basics:** password hashing, signed expiring tokens, per-user task ownership, and secrets supplied through configuration.

## Run locally with Docker Compose

### Requirements

- Docker Desktop (or Docker Engine) with Docker Compose v2
- A modern browser

### Start the stack

From this folder, run:

```bash
docker compose up --build
```

Open **http://localhost:8082**. Sign in with the existing classroom account or create one. The warm, focused workspace supports Inbox, Today, Upcoming, projects, labels, priority, task editing and natural-language quick add. Compose starts three task replicas and keeps PostgreSQL data in the existing named volume.

To stop the app while keeping its database data, press **Ctrl+C** and run:

```bash
docker compose down
```

To remove the local demo data too, run `docker compose down --volumes` only when you are ready to erase the saved PostgreSQL volume.

### Local demo credentials

Compose includes clearly labeled development-only fallback values so the first launch works without extra setup. For your own local settings, copy `.env.example` to `.env` and replace the sample signing and database values; Google OAuth values are optional until you connect Calendar. **Never use the sample credentials or commit `.env` for a public or production deployment.**

## Deploy to a local Kubernetes cluster

These manifests run on Docker Desktop Kubernetes, which is already enabled on your Mac. Select the `docker-desktop` context and deploy to the `taskflow` namespace. The easiest local preview uses port-forwarding at **http://localhost:8083**.

### 1. Select Docker Desktop Kubernetes

In Docker Desktop, enable Kubernetes if needed. Confirm the active context:

```bash
kubectl config use-context docker-desktop
kubectl cluster-info
```

### 2. Build the images

From the TaskFlow project folder, run:

```bash
docker build -t taskflow-users:1.0 ./users
docker build -t taskflow-tasks:2.4 ./tasks
docker build -t taskflow-frontend:2.2 ./frontend
```

Docker Desktop Kubernetes uses these local images directly.

### 3. Deploy and open the app

```bash
kubectl apply -f k8s/00-namespace-config.yaml \
  -f k8s/10-postgres.yaml -f k8s/20-users.yaml \
  -f k8s/30-tasks.yaml -f k8s/40-frontend.yaml -f k8s/50-hpa.yaml
kubectl rollout status deployment/users -n taskflow
kubectl rollout status deployment/tasks -n taskflow
kubectl rollout status deployment/frontend -n taskflow
kubectl get pods,services,pvc -n taskflow
kubectl port-forward -n taskflow service/frontend 8083:80
```

Open **http://localhost:8083**. PostgreSQL data is stored in the `pgdata` PVC and is not removed by these commands.

## Google Calendar OAuth setup

Calendar remains optional until OAuth credentials are configured. In Google Cloud Console, enable the Google Calendar API, create an OAuth **Web application** client, and add the exact redirect URI for the environment you use:

- Compose: `http://localhost:8082/api/tasks/calendar/google/callback`
- Kubernetes port-forward: `http://localhost:8083/api/tasks/calendar/google/callback`

For Compose, copy `.env.example` to `.env`, enter `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, generate a stable Fernet key, and set the matching callback URI. Generate the key with:

```bash
openssl rand -base64 32 | tr '+/' '-_'
```

Restart the services with `docker compose up -d --build`. For Kubernetes, create a separate `taskflow-google` Secret with keys `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_TOKEN_ENCRYPTION_KEY`; set the redirect URI in `k8s/30-tasks.yaml` to your chosen browser callback URL, then restart the tasks deployment. Example (run locally, replacing placeholders):

```bash
kubectl create secret generic taskflow-google -n taskflow \
  --from-literal=GOOGLE_CLIENT_ID=YOUR_CLIENT_ID \
  --from-literal=GOOGLE_CLIENT_SECRET=YOUR_CLIENT_SECRET \
  --from-literal=GOOGLE_TOKEN_ENCRYPTION_KEY=YOUR_FERNET_KEY
kubectl rollout restart deployment/tasks -n taskflow
```

Keep the same encryption key across restarts so saved refresh tokens remain readable. TaskFlow requests read access to calendar events and write access only to events it owns. Other events are displayed read-only.

The UI has Connect calendar, Sync now, and Sync scheduled tasks controls. Syncing is opt-in.

## Troubleshooting: login returns 502

The Kubernetes frontend uses NGINX's internal DNS resolver. Its upstream targets must be fully qualified Kubernetes Service names (for example, `users.taskflow.svc.cluster.local:8000`) because NGINX does not apply the pod DNS search suffix to bare service names. The frontend manifest sets the Docker Desktop cluster DNS Service IP to `10.96.0.10`; adjust `DNS_RESOLVER` if your cluster uses a different DNS Service IP.

## Evaluation demo

Start each scenario from a signed-in browser session. `kubectl get` commands make the cluster behavior visible to your audience.

### 1. Self-healing after pod failure

```bash
kubectl get pods -n taskflow -l app=tasks
kubectl delete pod -n taskflow -l app=tasks --field-selector=status.phase=Running --wait=false
kubectl get pods -n taskflow -l app=tasks --watch
```

Kubernetes replaces the deleted pod to restore the Deployment's desired replica count. Stop the watch with **Ctrl+C**.

### 2. Scale the task service from three to five replicas

```bash
kubectl scale deployment/tasks -n taskflow --replicas=5
kubectl get pods -n taskflow -l app=tasks --watch
```

The Service continues routing requests to ready pods while the new replicas start.

### 3. Roll out a new version and roll it back

Build and load a new image tag after making a small change to `tasks/app/main.py`:

```bash
docker build -t taskflow-tasks:1.1 ./tasks
kubectl set image deployment/tasks tasks=taskflow-tasks:1.1 -n taskflow
kubectl rollout status deployment/tasks -n taskflow
kubectl rollout undo deployment/tasks -n taskflow
kubectl rollout status deployment/tasks -n taskflow
```

The Deployment uses a rolling strategy with zero unavailable replicas during an update.

### 4. Verify data survives a database pod restart

Create a task in the browser, then restart only the database pod:

```bash
kubectl delete pod -n taskflow -l app=db
kubectl get pods -n taskflow -l app=db --watch
```

After PostgreSQL is ready again, refresh TaskFlow. The task remains because the database uses a PersistentVolumeClaim.

### Optional: observe Horizontal Pod Autoscaler behavior

The HPA needs the Kubernetes metrics API. Install metrics-server in Docker Desktop Kubernetes if it is not already available. For a local classroom demo only, enable kubelet TLS skipping:

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch -n kube-system deployment metrics-server --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl wait -n kube-system --for=condition=available deployment/metrics-server --timeout=180s
kubectl top pods -n taskflow
kubectl get hpa -n taskflow --watch
```

Generate traffic from inside the cluster in a separate terminal:

```bash
kubectl run load -n taskflow --image=busybox:1.36 --restart=Never -- \
  sh -c 'while true; do wget -q -O- http://tasks:8000/info >/dev/null; done'
```

Stop the load generator with `kubectl delete pod load -n taskflow`.

## Repository layout

```text
frontend/       NGINX reverse proxy and responsive TaskFlow interface
users/          FastAPI registration, login, token signing, and user lookup
tasks/          FastAPI task CRUD, ownership checks, and replica identity
k8s/            Kubernetes manifests for Docker Desktop Kubernetes
.github/        GitHub Actions CI workflow
compose.yaml    Local multi-container development stack
```

## Configuration and production scope

This is a classroom demonstration, not a production service. The checked-in Kubernetes Secret contains local classroom database and signing values. Add Google OAuth credentials only to a local ignored `.env` or an operator-managed Kubernetes Secret; never commit real credentials. The Compose and Kubernetes databases are separate stores, each with persistent storage. The services share one PostgreSQL instance with separate tables to keep the solo project small; production systems should add schema migrations, automated backups, TLS, stronger session management, and managed secret storage.

## Student submission details

The assignment brief lists **Alisher** and GitHub user ID **alisherIce**. Before presenting or submitting, replace the masked student ID in the assignment form and create or update the repository link when the GitHub repository is ready.
