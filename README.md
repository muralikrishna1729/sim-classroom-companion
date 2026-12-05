# SIM Classroom Companion

A classroom coordination platform for school coordinators, teachers, and students. SIM Classroom Companion brings school and classroom membership, assignment distribution, individual student progress, submissions, teacher feedback, and notifications into one application.

The repository contains a **React web client and a FastAPI modular-monolith backend backed by PostgreSQL**. The backend also includes a separately run reminder worker that can deliver due-date reminders through the Telegram Bot API when a student has a linked Telegram identity.

## Demo

| Component | Link | Purpose |
|---|---|---|
| Web application | [Open the classroom demo](https://sim-classroom-companion.pages.dev) | Explore the React interface, sign in, and view the teacher/student workspaces |
| Backend API | [Open the API service](https://sim-classroom-api.onrender.com) | Check that the FastAPI service is responding |
| API health | [Health check](https://sim-classroom-api.onrender.com/health) | Basic service health |
| Database readiness | [Readiness check](https://sim-classroom-api.onrender.com/health/ready) | Confirms the API can connect to its configured database |
| Interactive API reference | [Swagger / OpenAPI](https://sim-classroom-api.onrender.com/docs) | Inspect and try the available API endpoints |
| Source code | [GitHub repository](https://github.com/muralikrishna1729/sim-classroom-companion) | Browse implementation and project history |

**Demo hosting:** Cloudflare Pages (frontend), Render (API), and Neon PostgreSQL (hosted database), as documented by the deployment configuration. The public demo is intended for evaluation, not production use. Free-tier services may sleep or be subject to provider quotas. Do not enter real student or sensitive personal data.

The frontend URL above is the Cloudflare Pages hostname specified in the deployment runbook. If it is unavailable, the Pages deployment may need to be published or its hostname updated. The API links are the recorded Render service URLs.

## What is implemented

### Backend capabilities

- **Authentication:** registration, login, password hashing, JWT access tokens, and authenticated current-user lookup.
- **School management:** school creation and coordinator membership.
- **Classroom management:** classroom creation and teacher/student membership management.
- **Assignment distribution:** class-wide, individual, and group targeting in the backend, with a separate recipient record for each student.
- **Student progress:** validated recipient status transitions, including acknowledgement, in-progress, blocked, submitted, needs-revision, and completed states.
- **Submissions:** authenticated text and file submissions, multiple attempts, and student submission history.
- **Teacher review:** classroom submission listing, feedback creation, and decisions to complete work or request a revision.
- **Student feedback:** endpoints for students to view feedback on their own submissions and their assignment attempt history.
- **In-app notifications:** notification creation, listing, unread counts, and read-state operations.
- **Deadline reminders:** persisted reminder records and a separate worker with row-lock-based claiming, retry handling, stale-claim recovery, and Telegram message delivery.
- **Database lifecycle:** SQLAlchemy async persistence, Alembic migrations, and demo-data seeding for development.

### Web application capabilities

The React + TypeScript + Vite frontend currently provides:

- Registration and login, with the authenticated user loaded from the API.
- Teacher/student workspace presentation and navigation.
- Classroom and assignment listings.
- Class-wide assignment creation with a deadline interpreted using the selected school's timezone.
- School creation, classroom creation, teacher activation, and adding an already registered student by user ID.
- Notification display.
- Responsive layouts for desktop and mobile.

**Important UI/API distinction:** the backend submission, teacher-review, student-feedback/history, and progress capabilities are present, but the corresponding end-to-end web screens are not yet fully connected. The Submissions and Feedback views are placeholders, and the current assignment form exposes class-wide targeting rather than every backend targeting mode. Switching the visible teacher/student workspace does not grant permissions; backend authentication and membership checks remain authoritative.

## Architecture

SIM Classroom Companion is structured as a modular monolith. The web client calls the FastAPI API; API routes authenticate and validate requests, then delegate business rules to domain services. PostgreSQL is the source of truth for application state.

```text
React + TypeScript + Vite
          |
          | HTTP / Bearer JWT
          v
     FastAPI API
          |
          +---- Authentication and authorization
          |
          +---- Domain services
          |       +---- Schools and classrooms
          |       +---- Assignments and recipients
          |       +---- Submissions and reviews
          |       +---- Notifications
          |
          +---- SQLAlchemy async ---- PostgreSQL
          |
          +---- Local submission-file storage

Separate reminder worker
          |
          +---- PostgreSQL reminder queue
          |
          +---- Telegram Bot API
```

### Technology stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, React Router, Axios |
| Backend | Python, FastAPI, Pydantic |
| Authentication | JWT access tokens, Argon2 password hashing |
| Database | PostgreSQL, SQLAlchemy 2.x async |
| Migrations | Alembic |
| File uploads | FastAPI multipart uploads and local filesystem storage |
| Reminders | Separate Python async worker and Telegram Bot API |
| Local infrastructure | Docker Compose, PostgreSQL 16 |
| Hosted demo | Cloudflare Pages, Render, Neon PostgreSQL |

### Key design decisions

- **Shared assignment, individual progress:** assignment details live on the assignment; each assigned student has their own recipient record and status.
- **Backend authorization:** school and classroom membership are checked by backend services. A frontend role switch is only a presentation control.
- **School timezone:** assignment deadlines are interpreted using the school's configured IANA timezone and stored as UTC instants.
- **Database-backed reminders:** reminders are persisted and claimed with database row locks, so worker restarts do not erase the queue.
- **Transactional workflows:** routes own commit/rollback boundaries; domain services enforce business rules.
- **AI boundary:** no completed Groq-powered workflow is confirmed in the current implementation. The presence of Groq environment-variable placeholders is not evidence of a working AI integration.

## Current limitations and work in progress

The following should not be presented as completed product functionality:

1. **Frontend submission and review experience:** the API supports submission and review, but the complete student upload, teacher review, and student feedback/history screens remain unfinished.
2. **Telegram onboarding:** the reminder worker can send messages when a Telegram identity is already linked. A complete user-facing Telegram account-linking and verification flow is not confirmed.
3. **Reminder deployment:** the reminder worker is a separate process. The current Render API Blueprint deploys the API service; it does not automatically deploy or run the worker. Do not assume hosted Telegram reminders are active.
4. **File persistence:** uploads are stored on the backend filesystem with a 10 MB limit and a restricted set of file types. This is not a durable shared object-storage solution for production deployments.
5. **Groq / natural-language workflows:** a working Groq adapter and validated natural-language classroom workflow are not present in the inspected implementation.
6. **Production hardening:** review token storage, file-download authorization, object storage, rate limiting, monitoring, and privacy/security controls before handling real school data.

For deeper implementation details, workflow diagrams, API behavior, testing notes, and the remaining-work list, see [Technical Documentation](docs/TECHNICAL_DOCUMENTATION.md). Also see [Architecture](docs/ARCHITECTURE.md), [Domain Rules](docs/DOMAIN_RULES.md), [Decision Log](docs/DECISIONS.md), and [Team Demo Deployment](docs/TEAM_DEMO_DEPLOYMENT.md).

## Repository layout

```text
.
├── backend/
│   ├── app/
│   │   ├── api/             # FastAPI route handlers
│   │   ├── core/            # Settings and security
│   │   ├── db/              # SQLAlchemy models and sessions
│   │   ├── dependencies/    # Authentication and request dependencies
│   │   ├── domains/         # Application/domain rules
│   │   ├── schemas/         # Pydantic request/response schemas
│   │   ├── storage/         # Submission file storage
│   │   └── workers/         # Reminder worker
│   ├── alembic/             # Database migrations
│   ├── scripts/             # Development utilities and demo seeding
│   ├── tests/               # Backend tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   └── src/                 # React app, API client, and styles
├── docs/                    # Architecture, domain, deployment, and technical docs
├── docker-compose.yml
└── render.yaml
```

## Run locally

### Prerequisites

- Python 3.12 or newer (use the version supported by the backend Dockerfile/runtime).
- Node.js and npm.
- Docker Desktop / Docker Engine with Compose.
- Git.

### 1. Clone and configure the backend

```powershell
git clone https://github.com/muralikrishna1729/sim-classroom-companion.git
cd sim-classroom-companion
git checkout feature/frontend-demo

Copy-Item backend/.env.example backend/.env
```

Review `backend/.env` and set the local database URL and any optional integration credentials. Never commit the real `.env` file.

### 2. Start PostgreSQL

For the database only:

```powershell
docker compose up -d db
```

To start both PostgreSQL and the API in containers, create `backend/.env` first and run:

```powershell
docker compose up --build
```

The Compose database is exposed on host port `5432` by default. If that port is already occupied, change the host-side port mapping in `docker-compose.yml` and use the matching port in your local database URL.

### 3. Install backend dependencies and run migrations

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

$env:PYTHONPATH = "."
python -m alembic upgrade head
```

If you started the API using Docker Compose, do not start a second local API on the same port. For a local Python API, run:

```powershell
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API is available at:

- `http://localhost:8000/health`
- `http://localhost:8000/health/ready`
- `http://localhost:8000/docs`

### 4. Seed development demo data (optional)

Run only against a development database. The script refuses to run unless `APP_ENV` is set to a development/local value.

```powershell
# From backend/
$env:APP_ENV = "development"
$env:PYTHONPATH = "."
python -m scripts.seed_demo
```

This creates the SIM Demo Academy, three classrooms, coordinator/teacher/student accounts, memberships, and starter assignments. The script is additive/idempotent and resets passwords only for its reserved `@sim-demo.test` accounts.

See [Demo Accounts](backend/DEMO_ACCOUNTS.md) for the local-only account list. Do not use these accounts or their shared password in a public or production environment.

### 5. Run the frontend

In a separate terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

Set `VITE_API_BASE_URL` in `frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Then start Vite:

```powershell
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

### 6. Run the reminder worker (optional)

The worker is independent of the API process. Configure a valid `TELEGRAM_BOT_TOKEN` and ensure the relevant student has a valid Telegram identity before expecting delivery.

```powershell
cd backend
$env:PYTHONPATH = "."
python -m app.workers.reminders
```

The worker is not required to use the web application or API.

## Tests and frontend build

From the repository root:

```powershell
$env:PYTHONPATH = "backend"
python -m pytest backend/tests -q
```

Build the frontend:

```powershell
cd frontend
npm install
npm run build
```

## Deployment

The current demo deployment is described in [docs/TEAM_DEMO_DEPLOYMENT.md](docs/TEAM_DEMO_DEPLOYMENT.md).

- **Frontend:** Cloudflare Pages, root directory `frontend`, build command `npm install && npm run build`, output directory `dist`.
- **Backend:** Render Docker web service, configured by the root `render.yaml` Blueprint.
- **Database:** Neon PostgreSQL.
- **Demo branch:** `feature/frontend-demo`.

The frontend build variable must point to the hosted API:

```env
VITE_API_BASE_URL=https://sim-classroom-api.onrender.com/api/v1
```

The Render `CORS_ORIGINS` setting must contain the exact deployed frontend origin. The frontend API URL is embedded at build time, so changing it requires a new frontend build/deployment.

This is a demonstration deployment, not a production architecture. In particular, the reminder worker is not included in the API Blueprint and local filesystem uploads should not be treated as durable production storage.

## Contribution and branch notes

The demo implementation documented here is on `feature/frontend-demo`. The README update should be kept aligned with that branch's source. Review the implementation and tests before describing a feature as complete; distinguish backend endpoints from finished frontend workflows and deployed services from code that only exists locally.

Never commit:

- `backend/.env` or `frontend/.env`
- Database URLs/passwords
- JWT secrets
- Telegram bot tokens
- Groq API keys
- Real student records or uploaded student work

---

**Project goal:** make classroom coordination, assignment follow-through, and teacher/student communication easier to manage—with clear boundaries between what is implemented, what is exposed in the UI, and what still needs to be completed.
