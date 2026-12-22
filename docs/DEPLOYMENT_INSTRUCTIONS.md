# Deployment Instructions for Wikikracja

This document contains instructions for developers setting up the development environment and deploying the Wikikracja application.

## Table of Contents
1. [Development Setup](#development-setup)
2. [Running the Application](#running-the-application)
3. [Database Management](#database-management)
4. [Deployment](#deployment)
5. [Chat Notification Worker](#chat-notification-worker)
6. [General Notification Worker](#general-notification-worker)
7. [Common Issues and Fixes](#common-issues-and-fixes)
8. [Chat Room Categorization](#chat-room-categorization)

## Development Setup

### Prerequisites
- Python 3.14+ (the repository and CI currently target Python 3.14)
- SQLite3 (the application and the Kubernetes deployment use SQLite)
- Redis (for Channels, cache and notification delivery)
- Docker and Docker Compose (recommended for local development)
- Node.js 22+ and npm (for the Tailwind and Jest checks)

### Local Development Setup

1. Clone the repository and create a virtual environment:

   ```bash
   git clone https://github.com/soma115/Wikikracja.git
   cd wikikracja
   python -m venv .venv
   ```

   Activate it with `.venv\Scripts\activate` on Windows or
   `source .venv/bin/activate` on Linux/macOS.

2. Start Redis 7. For example, with Docker:

   ```bash
   docker run -d -p 6379:6379 redis:7
   ```

3. Copy `.env.example` to `.env`. For Django running directly on the host, set
   `REDIS_HOST=redis://127.0.0.1:6379/1`; `host.docker.internal` is for Docker
   containers.

4. Run the setup script:

   ```bash
   python scripts/start_dev.py --full
   ```

   It installs Python dependencies and pre-commit hooks, creates/applies development
   migrations, updates Polish translations, collects static files and starts the server.
   On later runs,
   activate `.venv` and use `python scripts/start_dev.py`; migrations still run.
   The default port is `8006`; change it with `--port`. This script is for development only; production migrations run through the GitOps migration Jobs.

## Development Scripts

- `scripts/run_tests.py` runs the complete verification pipeline. See [Running Tests](#running-tests) for prerequisites and side effects.
- `scripts/pre_push_tests.py` runs a change-aware subset of pytest; it is not a replacement for the full CI gate.
- `scripts/update_translations.ps1` updates and compiles Polish translations on Windows.

### Docker Scripts

#### `build_docker_localy_on_windows.ps1` (Windows)
Creates `.env` from the sample when needed, stops existing local containers, builds
images, applies migrations and starts the app. Redis remains external and must be
reachable through `REDIS_HOST` in `.env`.

```powershell
.\scripts\build_docker_localy_on_windows.ps1 [-Detached]
.\scripts\build_docker_localy_on_windows.ps1 -Stop
.\scripts\build_docker_localy_on_windows.ps1 -ResetDb
```

`-ResetDb` requires typing `RESET` and then deletes the local SQLite database files.

#### `build_and_push_docker_image.sh` (Linux)
Builds and pushes an image for a fork or custom registry. Production images for the
main deployment are built by GitHub Actions; do not use this helper to deploy or
update Flux-managed production workloads.

```bash
REGISTRY_IMAGE=ghcr.io/username/wikikracja TAG=v1.2.3 PUSH_LATEST=0 ./scripts/build_and_push_docker_image.sh
```

### Utility Scripts

#### `repair_file_rights.sh`
Permission helper. It recursively changes ownership and permissions; do not
run it on a live deployment without reviewing the target and confirming the service
user/group first.

```bash
sudo ./scripts/repair_file_rights.sh /path/to/app user group
```

#### `update_translations.ps1` (Windows)
Update translation files on Windows.
```powershell
./scripts/update_translations.ps1

# With specific Python binary
./scripts/update_translations.ps1 -PythonBin .venv\Scripts\python.exe
```

## Localization and Language Defaults

Set the instance-wide default language with the `LANGUAGE_CODE` environment variable:

```env
LANGUAGE_CODE=pl
```

The value is the fallback language for the web interface, system notifications and
emails. Each user may select a personal language in their profile. A non-empty
`Uzytkownik.language` overrides `LANGUAGE_CODE`; selecting `Auto` clears that value
and restores inheritance from the instance default.

The application does not write the default language to every user profile at
startup. This means changing `LANGUAGE_CODE` affects users who have not selected
a personal language while preserving explicit user preferences. Digest and
personal system emails are rendered using the recipient's effective language.

Only language codes listed in `zzz.settings.LANGUAGES` are supported.

## Running the Application

### Using Docker Compose

For Windows, use `scripts/build_docker_localy_on_windows.ps1`; it builds, migrates and
starts the services. Elsewhere, run:

```bash
docker compose down
docker compose build
docker compose run --rm web python manage.py migrate --noinput
docker compose up
```

Add `-d` to `up` to run in the background; stop the containers with `docker compose down`.
Compose does not start Redis, so the web, scheduler and worker services need a reachable
`REDIS_HOST` in `.env`. The compose stack mirrors the production process split: Daphne
serves HTTP/WebSockets, `scheduler` runs `run_scheduler`, and the two workers consume
their Redis Streams. This stack is for local development, not production.

### Running Tests
Run focused checks from the activated virtual environment, for example:

```bash
python -m pytest chat -q
python -m ruff check .
python -m ruff format --check .
npm test
```

For the complete verification pipeline, use:

```bash
python scripts/run_tests.py
```

The runner leaves `.env` unchanged, uses temporary database and media paths for
the Django checks, and runs `collectstatic --clear` only in a temporary static directory.
It uses the same regression scan, architecture import guard and Tailwind build freshness check as CI.

For Playwright, install Node dependencies with `npm ci` and Chromium with
`npx playwright install chromium`. Start a dedicated local E2E server without
the development file watcher (for example `python manage.py runserver 127.0.0.1:8006 --noreload`),
set `E2E_BASE_URL` in the environment or `.env.local`, and set `E2E_EMAIL` and
`E2E_PASSWORD` in the ignored `.env.local` for its dedicated, non-admin account.
The watcher-backed `django-browser-reload` intentionally reloads the document
when files change and can make browser tests nondeterministic.
Use `--no-playwright` if the E2E server is not set up.

## Database Management

### Creating New Migrations
```bash
python manage.py makemigrations <app_name>
```

### Applying Migrations
```bash
python manage.py migrate
```

### Database Backup

Wikikracja uses SQLite3. Create a consistent backup with the SQLite Backup API;
do not copy only `db.sqlite3` while its WAL sidecar may be active.

```bash
# Create a timestamped backup in SQLITE_BACKUP_DIR (or ./backups)
python scripts/sqlite_maintenance.py backup

# Create a backup at an explicit destination
python scripts/sqlite_maintenance.py backup backups/db-20260915-040000.sqlite3
```

The cluster's `backup-to-nas` CronJob runs this tool against every active instance
PVC and transfers the completed backup to the configured NAS. It is the production
backup path; the local commands above are for development or controlled recovery.

### Database Restore

Stop the application, scheduler and worker for the affected instance before
restoring SQLite. Move the current database and its `-wal`/`-shm` sidecars to a
quarantine directory instead of deleting them. Do not let the restored database
reuse old sidecars.

```bash
mkdir -p restore-quarantine
mv db.sqlite3 db.sqlite3-wal db.sqlite3-shm restore-quarantine/ 2>/dev/null || true
cp backup.sqlite3 db.sqlite3
python scripts/sqlite_maintenance.py integrity-check
```

For a Kubernetes restore, use the cluster's restore runbook and stop the relevant
per-instance HTTP, scheduler and worker workloads before touching the PVC. Never
restore a production database by copying files into a live mounted volume.

### SQLite Maintenance

The application and container image use the same database path:

```env
SQLITE_DATABASE_PATH=/app/db/db.sqlite3
```

`SQLITE_BACKUP_DIR` is available for local or explicitly configured maintenance
jobs, but the current Kubernetes backup CronJob writes a staged backup to NAS and
does not rely on a backup PVC or on this variable. For an active SQLite database,
use the SQLite Backup API:

```bash
# Verify the database
python scripts/sqlite_maintenance.py integrity-check

# Run a non-blocking WAL checkpoint
python scripts/sqlite_maintenance.py checkpoint --mode PASSIVE
```

Run `VACUUM` or a `TRUNCATE` checkpoint only as a controlled maintenance operation
after checking active processes and confirming a current backup.

## Deployment

### Official Docker Images

GitHub Actions publishes the image to GitHub Container Registry after the CI workflow
succeeds. The cluster consumes the public image
`ghcr.io/soma115/wikikracja`.

The important tags are:

- `latest` — convenience tag for the default branch;
- `main-<UTC timestamp>` — sortable tag consumed by Flux ImagePolicy;
- branch, pull-request, SHA and semver tags — auxiliary build tags.

Do not use `latest` as the deployment reference in GitOps manifests. Flux updates
all Wikikracja workloads, migration Jobs and the backup CronJob from the sortable
`main-<timestamp>` tag.

The GitHub Actions workflow is defined in `.github/workflows/docker-build.yml`.
It builds multi-architecture images (`linux/amd64` and `linux/arm64`) and pushes
them to GHCR. A fork must configure its own package permissions and image name.

### Kubernetes deployment (GitOps)

The production-like deployment is managed in the separate `flux-cluster`
repository. Do not deploy the cluster by running `docker compose`, `gunicorn`,
`systemctl` or `manage.py migrate` manually on a node. Push the application
change to `main`; CI builds the image and Flux Image Automation updates the
sortable image tag in the GitOps repository.

The declarative deployment is split into the following Flux layers:

- `apps-wikikracja-base` — namespace, shared ConfigMaps, Redis and per-instance PVCs;
- `apps-wikikracja-shared` — middleware, Firebase secret reference and the NAS backup CronJob;
- `apps-wikikracja-instance-N-migrations` — one migration Job per active instance;
- `apps-wikikracja-instance-N` — one HTTP, scheduler and chat-notification-worker Deployment per active instance.

Active instances are `1`, `2`, `3` and `5–14` (there is no instance 4). Each
instance has one SQLite PVC (`ReadWriteOnce`, currently requested size `1Gi`),
one HTTP replica, one scheduler replica and one notification-worker replica.
The workloads are intentionally kept at one replica because each instance writes
to its own SQLite database.

The runtime image is `ghcr.io/soma115/wikikracja:main-<timestamp>` and the
workloads use the `wikikracja` namespace. The HTTP container runs Daphne on port
`8000`; the scheduler runs `python manage.py run_scheduler`; the worker runs
`python manage.py run_chat_notifications_worker`. HTTP pods have the scheduler
disabled. Migration Jobs run `python manage.py migrate --noinput` before the
corresponding runtime layer is reconciled.

For the current domains, PVC names, Redis logical databases and resource limits,
treat the manifests in `flux-cluster/clusters/apps/wikikracja-base/` and
`flux-cluster/clusters/apps/wikikracja-instance-*/` as the source of truth.

### Canonical runtime process model

A fully deployed instance consists of separate, single-purpose processes:

| Process | Command | Responsibility |
| --- | --- | --- |
| HTTP/WebSocket | image default Daphne command | user requests, HTMX pages and WebSocket consumers |
| Scheduler | `python manage.py run_scheduler` | periodic management commands for this instance |
| Chat notification worker | `python manage.py run_chat_notifications_worker` | personal chat notifications from the chat Redis Stream |
| General notification worker | `python manage.py run_notification_worker` | digest, broadcast and payment-reminder jobs enabled for the instance |
| Migration Job | `python manage.py migrate --noinput` | one-shot schema migration before runtime rollout |

Only the scheduler workload may set `SCHEDULER_ENABLED=true`. The shared
`wikikracja-common-config` ConfigMap sets it to `"false"`, and each production
`scheduler.yaml` deliberately overrides it to `"true"` together with
`SCHEDULER_INSTANCE` and `SCHEDULER_LOCK_FILE`. HTTP pods run Daphne, do not
override that flag and therefore never start APScheduler. The application also
keeps a code-level guard: `should_start_scheduler()` accepts only the dedicated
`run_scheduler` command or the Django development server's `runserver` child.
Do not broaden that guard for Daphne, migration Jobs, workers or ordinary
management commands.

`run_scheduler` uses the per-instance file lock (in production
`/app/db/.wikikracja_scheduler.lock`) as a local accident guard. It is not a
distributed multi-node scheduler lock and does not need to be one while every
instance is operated as one independent deployment.

Scheduler observability is intentionally log-based:

- `Acquired scheduler lock path=... instance=... pid=...` — this process owns the instance lock;
- `Scheduler already running in another worker/process - skipping initialization path=... instance=... pid=...` — a second process refused to take over;
- `APScheduler started successfully instance=... pid=... command=run_scheduler` — jobs were registered and the scheduler thread started;
- `Wikikracja scheduler is running instance=... pid=... lock=...` — the dedicated command entered its main loop;
- `Scheduler command finished command=... duration=... wal_size=...` — a scheduled management command completed, with timing and SQLite WAL size;
- `Scheduler command failed command=... error=...` — the latest command failure, logged with a traceback before the timing line.

To verify one instance on the MicroK8s control-plane host, replace `1` with the
instance number and inspect both the workload and its startup/error lines:

```bash
microk8s kubectl get deployment -n wikikracja wikikracja-instance-1-scheduler -o wide
microk8s kubectl logs -n wikikracja deployment/wikikracja-instance-1-scheduler --since=24h |
  grep -E 'Acquired scheduler lock|APScheduler started successfully|Wikikracja scheduler is running|Scheduler command (finished|failed)'
```

A ready scheduler Deployment plus the lock/startup lines confirms that the
correct dedicated process started. The failure lines are the operator-facing
record of the most recent scheduled-command errors; investigate the traceback in
the same log stream instead of adding a second scheduler replica.

## Chat Notification Worker

Chat message delivery is split into two parts:

1. the web process saves the message, updates unread state and broadcasts the message
   to the room immediately;
2. personal WebSocket notifications, push notifications and mention notifications are
   queued in Redis Streams and delivered by `chat_notifications_worker`.

The worker uses an at-least-once delivery model. It acknowledges a Redis Stream entry
only after delivery succeeds and reclaims entries left pending by a stopped worker.
A short-lived delivery marker prevents normal redelivery of an already completed job.
A crash between external delivery and the marker can still produce a duplicate, so
consumers must remain tolerant of duplicate notification IDs.

### Docker Compose

The worker is included in the Compose stack; use the [Docker Compose setup](#using-docker-compose) above.

Inspect worker logs with:

```bash
docker compose logs -f chat_notifications_worker
```

Restart only the worker with:

```bash
docker compose restart chat_notifications_worker
```

### Manual worker

When running Django outside Docker, start Redis first and run the worker in a separate
terminal using the same environment as Django:

```bash
.venv/Scripts/python.exe manage.py run_chat_notifications_worker
```

On Linux/macOS use `.venv/bin/python` instead. The worker must run continuously; it is
not started by Daphne automatically.

## General Notification Worker

The general queue currently handles activity digest email, low-volume FCM/WebSocket
broadcast notifications and payment-due reminders. Each job kind uses the same
separate `run_notification_worker` process and is enabled independently. Enable
`DIGEST_EMAIL_QUEUE_ENABLED=true`, `NOTIFICATION_BROADCAST_QUEUE_ENABLED=true`
and/or `PAYMENT_REMINDER_QUEUE_ENABLED=true` only after deploying this worker
alongside the scheduler and HTTP process for that instance. Docker Compose includes
the worker; production GitOps deployment is a separate change and is not part of
this code change.

Pending digest content is held in Redis and deleted from the stream after acknowledgment.
Broadcast jobs hold the rendered notification payload, delivery-channel flags and the
recipient-selection rule, then are deleted after acknowledgment. Payment-reminder jobs
hold only delivery, due and recipient IDs; the worker reloads the current database
state, skips a paid/cancelled due or inactive recipient, and recomputes the localized
notification before sending it. The failed stream stores job metadata and an error
class, not email bodies or notification payloads. This queue does not contain raw
referendum ballots, vote codes, or voter choices; keep Redis RAM-only as required
below. Delivery is at-least-once, so an SMTP or FCM success followed by a process
crash before acknowledgment may cause a duplicate notification.

Run it manually with:

```bash
.venv/Scripts/python.exe manage.py run_notification_worker
```

The default `DIGEST_EMAIL_QUEUE_ENABLED=false`,
`NOTIFICATION_BROADCAST_QUEUE_ENABLED=false` and `PAYMENT_REMINDER_QUEUE_ENABLED=false`
preserve direct synchronous delivery until the worker is deployed and the instance is
deliberately opted into the queue. Fire-and-forget notification threads were removed:
when a queue is disabled, delivery happens in the originating process and errors are
logged there instead of disappearing with a detached thread. If broadcast or
payment-reminder enqueueing itself fails, the originating process logs the error
and falls back to the same synchronous delivery path for that notification. If Redis
loses a queued payment reminder, the database-backed `PaymentReminderDelivery` row
remains in a stale sending state and the next scheduler run can enqueue it again.

### Kubernetes

The current manifests deploy one shared Redis 7 instance as `redis-1` in the
`wikikracja` namespace. It is scheduled on node `k8s` and has one replica. Redis
must be RAM-only: disable RDB snapshots with `--save ""` and the append-only file
with `--appendonly no`, and do not mount a data volume. This is important because
Redis temporarily holds referendum vote codes and choices as well as cache and
queue data. Each Wikikracja instance selects a separate logical Redis database
(`1`, `2`, `3` and `5` through `14`) and a separate `REDIS_CHANNEL_PREFIX`.

Both the HTTP and chat-notification-worker Deployments receive the same Redis
endpoint from the instance ConfigMap. The worker runs:

```yaml
command: ["python", "manage.py", "run_chat_notifications_worker"]
```

A Redis restart can lose queued personal notifications and Channels presence state;
messages and other durable application data remain in the instance SQLite PVCs.
Do not add a second Redis per instance or move SQLite databases to Redis.

The cluster manifests also provide:

- HTTP → HTTPS redirection and TLS through Traefik `IngressRoute` resources;
- `/healthz/live/` for liveness and `/healthz/ready/` for SQLite and Redis readiness;
- a dedicated migration Job before each instance runtime layer;
- one scheduler Deployment per instance with `SCHEDULER_ENABLED=true`;
- one notification-worker Deployment per instance;
- a daily `backup-to-nas` CronJob at `04:10 UTC` with `180` days of retention;
- Firebase Admin credentials through the cluster secret used for push delivery.

The source of truth is the `flux-cluster` repository, not a hand-written Secret
copied from this document. Keep credentials in the repository's secret-management
process and never put them into application documentation.

### Cluster placement

The declared placement relevant to Wikikracja is:

- `k8s` is the control-plane worker and hosts all Wikikracja HTTP, scheduler,
  notification-worker, migration, Redis and backup workloads;
- `k8s1` is a plain worker used by selected Jitsi workloads, not Wikikracja;
- `traefik` is the tainted, dedicated public-facing worker for Traefik, JVB and
  TURN, not Wikikracja.

The node role labels and the `traefik` taint are applied by
`flux-cluster/clusters/infrastructure/node-labels.yaml`. The live snapshot confirms
the expected node labels and that Wikikracja workloads run on `k8s`; the taint
still requires an explicit `get nodes -o yaml` or `describe node` check.

### Live cluster verification

The live output supplied on 2026-09-15 confirms the following:

- all listed Flux Kustomizations are `Ready=True`; application layers use
  `main@sha1:48dc738c`, while `infrastructure-secrets` is at
  `main@sha1:29bf8638`;
- all displayed Wikikracja application, migration and backup workloads use image
  `ghcr.io/soma115/wikikracja:main-20260915113429`;
- Redis `redis-1` is `1/1` and runs on `k8s`;
- every active instance (`1`, `2`, `3` and `5–14`) has HTTP, scheduler and
  chat-notifications-worker Deployments with `1/1` available, all on `k8s`;
- all migration Jobs are `Complete` (`1/1`); instance 1 uses the historical Job
  name `wikikracja-instance-1-migrate`, while the remaining instances use
  `wikikracja-instance-N-migrate-new`;
- every instance PVC is `Bound`, `1Gi`, `RWO` and uses `microk8s-hostpath`;
- the latest displayed `backup-to-nas` Job completed successfully;
- nodes `k8s`, `k8s1` and `traefik` are `Ready`; the expected control-plane,
  worker and `traefik` labels are present, and Wikikracja workloads run on `k8s`.

The supplied `get nodes --show-labels` output does not independently confirm the
`NoSchedule` taint on `traefik`. It also does not confirm backup transfer and
integrity, free disk space, application logs, smoke tests, SQLite filesystem
semantics or the absence of alerts. Those checks remain operational follow-ups.

For a later read-only verification on the MicroK8s control-plane host:

```bash
flux get kustomizations -n flux-system
microk8s kubectl get deployments -n wikikracja -o wide
microk8s kubectl get jobs -n wikikracja -l app.kubernetes.io/part-of=wikikracja-new -o wide
microk8s kubectl get pvc -n wikikracja
microk8s kubectl get pods -n wikikracja -o wide
microk8s kubectl get nodes --show-labels

# Check one migration separately.
microk8s kubectl get jobs -n wikikracja -l instance=instance-14 -o wide
```

### Redis availability and durability

The worker uses the existing `REDIS_HOST` setting and does not require or create a
second Redis server. In local Docker, configure the endpoint in `.env`. In the
current cluster, the endpoint is declared in each instance ConfigMap and points to
the shared `redis-1` Service with an instance-specific logical database.

Redis is a runtime dependency of both the web process and the worker, and must
remain RAM-only in every deployment: do not enable RDB snapshots or AOF, and do not
add persistent storage. In Kubernetes, `redis-1` explicitly starts with
`--save ""` and `--appendonly no`. A Redis restart loses its in-memory state,
including queued notifications, Channels presence and any pending vote buffer;
Wikikracja detects a lost vote buffer and restarts that referendum. Durable chat
messages and other application data remain in SQLite.

## Common Issues and Fixes

### Multiple Users with Same Email Error

**Problem**: `django.contrib.auth.models.User.MultipleObjectsReturned: get() returned more than one User`

**Solution**: The authentication backend in `obywatele/auth_backends.py` automatically handles duplicate emails:
- Catches `MultipleObjectsReturned` exceptions
- Falls back to authenticating with the single active user if exactly one exists
- Logs errors for unresolved cases

The issue is resolved at the source - no manual migration required.

### Chat Room Categorization Issues

See the dedicated section below for the current room-title contracts and deployment path.

### Static Files Not Loading

For local development, `python scripts/start_dev.py --full` collects static files.
Production images collect them during the Docker build; rebuild and roll out through
CI/Flux rather than running `collectstatic` on a production node.

### Permission Issues

Check the owner and required access for the specific path. Avoid blanket recursive
`chmod`; `scripts/repair_file_rights.sh` changes ownership and permissions recursively
and should only be used after reviewing its target.

## Chat Room Categorization

Chat rooms are linked to their source object through `source_app` and
`source_object_id`; categorization must not depend only on translated room names.
The current application uses these title contracts:

- tasks: `Task #<id>: <title>`;
- decisions/votes: `<id>. <title>`;
- surveys: `Survey #<id>: <title>`;
- documents: `Document #<id>: <title>`.

The code also derives notification and display names from the source relation.
There is no current `fix_room_titles` management command and no supported
procedure that rewrites all production room names. Do not copy old instructions
that restart Gunicorn/UWSGI or run that nonexistent command. Deploy chat changes
through the normal image build and Flux rollout, then verify the relevant room
links and notification names in the affected instance.

## Configuration

Technical and deployment configuration is supplied through environment variables; `.env.example` lists the repository-supported options. User-governed site parameters are stored separately in the `SiteParameters` database singleton and are changed through referenda.

### Map tile and geocoding providers

With `DEBUG=True`, the map uses Stadia Alidade Smooth for local development. With `DEBUG=False`, it defaults to OpenStreetMap tiles; `MAP_TILES_URL` and `MAP_TILES_ATTRIBUTION` can select and attribute another provider. Use HTTPS, show the provider's required attribution, honor tile-cache headers, and do not prefetch tiles or bypass caching. If a provider does not supply suitable cache headers, use a compliant cache/proxy. Review the [OSM tile policy](https://operations.osmfoundation.org/policies/tiles/) and the selected provider's current terms and projected traffic before scaling; switch providers if the expected usage exceeds their limits.

Nominatim geocoding is disabled by default through `MAP_GEOCODING_ENABLED`. When enabled, follow the [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/), use a recognizable `User-Agent`, limit requests to at most one per second, and cache results so the same location is not geocoded repeatedly. Exact-address misses may also use a separate street-level lookup before falling back to the city; include that additional first-time lookup when estimating request volume. Reassess the number of unique locations and expected request volume before enabling or increasing use.

If map tiles load but markers do not, check the response to `/obywatele/mapa/data/` in the browser's Network panel. An active member receives `markers` and `unmapped`; a guest receives only `points`. Empty arrays for both roles usually mean there are no cached coordinates: with `MAP_GEOCODING_ENABLED=False`, neither role makes geocoder requests, and guests never initiate geocoding even when it is enabled. Check the effective production setting, Redis connectivity and whether entries have both country and city before changing providers. Do not publish member JSON responses, which contain names and addresses. Once provider terms and expected volume are verified, enable geocoding for the web service with a recognizable contact-bearing `MAP_GEOCODER_USER_AGENT`; an active member's request populates the shared cache and later guest requests can use it. Large numbers of distinct locations may exceed a web request timeout; do not bulk-query the public Nominatim service.

### Essential Settings in `.env`

The following values illustrate configuration; do not use placeholders as production
secrets. In production, keep credentials in the deployment platform's secret manager.

```env
# Security
SECRET_KEY=<unique-secret-value>
# Optional during SECRET_KEY rotation; comma-separated previous values.
# SECRET_KEY_FALLBACKS=<previous-secret-key>
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
CSRF_TRUSTED_ORIGINS=https://yourdomain.com

# Canonical site and absolute URLs
SITE_DOMAIN=yourdomain.com
SITE_NAME=Your Site Name

# Federation peer secrets are entered in Group settings and stored encrypted in the database.

# SMTP (required for outbound registration and account emails)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=<smtp-user>
EMAIL_HOST_PASSWORD=<smtp-password>
SERVER_EMAIL=noreply@yourdomain.com
DEFAULT_FROM_EMAIL=noreply@yourdomain.com

# Redis (Channels, cache and chat notification queue)
# Local Django process:
REDIS_HOST=redis://127.0.0.1:6379/1
# Docker Desktop container connecting to Redis exposed by the host:
# REDIS_HOST=redis://host.docker.internal:6379/1
# Kubernetes: use the instance-specific endpoint from the GitOps ConfigMap.

# SQLite database path (the production deployment mounts persistent storage here)
SQLITE_DATABASE_PATH=/app/db/db.sqlite3
```

Adding a peer generates this group's outbound secret, shown in Group settings. Share
it with the other group over a secure channel; they enter it as their inbound secret.
The other group separately generates its own outbound secret, which this group enters
as its inbound secret. Both values are needed for two-way messaging. Regenerating an
outbound secret requires updating that value in the peer's inbound field. The migration
copies an existing shared key into both directional fields for compatibility; rotate the
outbound keys separately after deployment. Secrets are encrypted at rest using
`SECRET_KEY`. When rotating `SECRET_KEY`, retain the old key
in `SECRET_KEY_FALLBACKS`, re-enter both directional secrets in the UI on both
instances, and remove the fallback only after that is complete.

Firebase credentials are optional for deployments that need push notifications; use
the supported `FIREBASE_CERT_*` or `GOOGLE_APPLICATION_CREDENTIALS` options from
`.env.example` and store server credentials outside the repository.

### Generate SECRET_KEY

```bash
# Using Django
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# Using OpenSSL
openssl rand -base64 50
```

### Additional Environment Variables

Key configuration options in `.env`:

- **Logging**: `LOGGING_DESTINATION` (console/file), `LOG_LEVEL` (DEBUG/INFO/WARNING/ERROR)
- **Sessions**: `SESSION_EXPIRE_AT_BROWSER_CLOSE`, `SESSION_COOKIE_AGE`, `REMEMBER_ME_DAYS`
- **Voting, chat, group and membership rules**: referendum-managed values are stored in `SiteParameters` and changed through the referendum workflow; they are not environment variables. The current votable fields are listed in [the technical parameter guide](Glosowanie_nad_parametrami_systemu-dla_developerow.md).
- **Uploads**: `UPLOAD_IMAGE_MAX_SIZE_MB`, `UPLOAD_ATTACHMENT_MAX_SIZE_MB`, `DATA_UPLOAD_MAX_MEMORY_SIZE`
- **Transcription analysis**: optional `NVIDIA_API_KEY` and `NVIDIA_LLM_*` tuning variables; empty key disables the nightly job. See [AUDIO.md](AUDIO.md) for privacy and behavior details.

## Management Commands

Custom management commands available:

```bash
# Chat management
python manage.py chat_rooms         # Manage chat rooms
python manage.py run_chat_notifications_worker  # Deliver Redis Stream notifications
python manage.py run_notification_worker  # Deliver queued email digests (feature-flagged)

# User management
python manage.py count_citizens     # Count registered citizens

# Voting system
python manage.py vote               # Voting-related operations

# Transcription processing
python manage.py analyze_transcription  # Smooth and analyze the latest meeting transcript

# Site configuration
python manage.py update_site        # Update site domain and name from environment variables
```

## Architecture

```
┌─────────────────────────────────────────────────┐
│  Web Browser (User)                             │
└────────────────┬────────────────────────────────┘
                 │ HTTPS
                 ▼
┌────────────────────────────────────────────────────────┐
│  Web / Daphne ASGI                                     │
│  HTTP views + Django Channels WebSocket                │
└──────────────┬───────────────────────┬─────────────────┘
               │                       │
               ▼                       ▼
┌─────────────────────┐      ┌──────────────────────────┐
│       SQLite        │      │          Redis            │
│   per-instance PVC  │      │ Channels + notification  │
└──────────┬──────────┘      │ Stream / cache           │
           │                 └────────────┬─────────────┘
           │                              │
           ▼                              ▼
┌─────────────────────┐      ┌──────────────────────────┐
│      scheduler      │      │ chat_notifications_worker│
│ one per instance    │      │ one per instance         │
└─────────────────────┘      └──────────────────────────┘
                               ┌──────────────────────────┐
                               │ notification_worker      │
                               │ optional; digest flag    │
                               └──────────────────────────┘
```
