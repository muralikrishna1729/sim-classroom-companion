# Team Demo Deployment

This guide deploys the current demo branch without changing `main` or the local PostgreSQL database.

## Hosting layout

- Frontend: Cloudflare Pages (React + Vite static site)
- API: Render Docker web service (FastAPI)
- Database: Neon PostgreSQL
- Git branch: `feature/frontend-demo`

This is a free-tier team demo setup, not a production SLA. Render free web services sleep after 15 minutes without inbound traffic and may take about a minute to wake. Neon Free currently includes 1 GB storage per project and 100 CU-hours per project/month; compute scales to zero after inactivity. Check provider limits before inviting the whole team.

## 1. Create the shared Neon database

1. Create a Neon account and a new PostgreSQL project.
2. Create/use a database for this app (for example, `classroom_companion`).
3. In the Connect dialog, select the database and role.
4. Select the **direct** connection (turn connection pooling off) for the migration and this low-traffic single-instance demo.
5. Keep the connection string private. Do not paste it into GitHub, issues, screenshots, or chat.

The app uses SQLAlchemy's `asyncpg` driver. Convert the Neon direct URL for this app by:
- changing the scheme from `postgresql://` to `postgresql+asyncpg://`;
- using the asyncpg TLS query option `ssl=require`;
- do not include the libpq-only `channel_binding` parameter.

Shape (placeholders only):
```text
postgresql+asyncpg://<role>:<password>@<direct-host>/<database>?ssl=require
```

If your password contains URL-reserved characters, use the URL-encoded password from a correctly encoded connection URL.

## 2. Apply migrations and seed the hosted demo database

Run this from a local PowerShell terminal in the repository. This connects your local Python tooling to the **new Neon database**; it does not change your local Docker PostgreSQL database.

```powershell
cd backend
$env:PYTHONPATH = "."
$env:APP_ENV = "development"
$env:DATABASE_URL = Read-Host "Paste the converted Neon direct DATABASE_URL"
python -m alembic upgrade head
python -m scripts.seed_demo
```

The seed script is additive/idempotent and creates the documented demo school, classrooms, memberships, assignments and demo accounts. It resets passwords only for its reserved `@sim-demo.test` accounts. Run it only against the new, empty team-demo database—not against a production database.

After both commands succeed, remove the remote URL from this terminal session:

```powershell
Remove-Item Env:DATABASE_URL
Remove-Item Env:APP_ENV
Remove-Item Env:PYTHONPATH
```

Do not send the connection URL or database password to anyone. The hosted database is now the shared source of truth; your local Docker database remains separate.

## 3. Deploy the API on Render

The repository contains a root-level `render.yaml` blueprint. The backend Dockerfile reads Render's injected `PORT`.

1. Sign in to Render and connect GitHub.
2. Choose **New → Blueprint** and select this repository.
3. Select branch `feature/frontend-demo`.
4. Review the `sim-classroom-api` service and create it on the Free plan.
5. Supply the requested environment values:
   - `DATABASE_URL`: the converted Neon direct asyncpg URL (same hosted database used for migrations).
   - `CORS_ORIGINS`: `https://sim-classroom-companion.pages.dev,http://localhost:5173` (adjust the Pages hostname if you choose a different project name).
   - `JWT_SECRET_KEY`: Render generates this value from the Blueprint; do not replace it with a public/demo secret.
6. Wait for the service deploy to finish. Copy its HTTPS URL, e.g. `https://<service>.onrender.com`.

Verify:
- `https://<service>.onrender.com/health` returns `{"status":"ok"}`.
- `https://<service>.onrender.com/health/ready` returns a ready response and database connectivity.
- `https://<service>.onrender.com/docs` opens the API documentation.

If readiness fails, inspect Render logs and verify the Neon URL and TLS option. Never expose environment-variable values in screenshots.

## 4. Deploy the frontend on Cloudflare Pages

1. Open Cloudflare Dashboard → Workers & Pages → Create → Pages → Connect to Git.
2. Select this repository and branch `feature/frontend-demo`.
3. Set:
   - Project name: `sim-classroom-companion` (or another name, then update Render CORS)
   - Root directory: `frontend`
   - Build command: `npm install && npm run build`
   - Build output directory: `dist`
4. Add the build environment variable:
   - `VITE_API_BASE_URL` = `https://<service>.onrender.com/api/v1`
5. Deploy and copy the resulting `https://<project>.pages.dev` URL.
6. In Render, confirm `CORS_ORIGINS` includes the exact Pages origin (scheme + hostname, no trailing path). Save and redeploy/restart the API if you changed it.

The Vite API URL is compiled into the frontend at build time, so changing it in Cloudflare requires a new frontend deployment.

## 5. Verify the team demo

Use the demo accounts in `backend/DEMO_ACCOUNTS.md`. All seeded demo accounts share the documented demo password. Do not use real student or personal data.

Suggested smoke test:
1. Coordinator login: confirm school and classroom administration access.
2. Teacher 1 login: confirm Class 8-A and Class 9-A; create an assignment in one of those classes.
3. Student 1 login: confirm the assignment appears and test the available student progress/submission workflow.
4. Teacher login again: confirm the teacher sees the class assignment/progress.
5. Open the site from a second browser/device to confirm all users see the same hosted database state.

Do not grant coordinator accounts teacher memberships automatically. Backend role and classroom membership checks remain authoritative.

## Current demo limitations

- Render Free API service sleeps after 15 minutes of inactivity; first request may be slow.
- Neon Free has usage/storage quotas and compute scale-to-zero.
- The reminder worker is a separate process and is not deployed by this API Blueprint. Do not promise Telegram deadline delivery in this demo.
- Telegram account linking and the complete submission/review frontend are still follow-up work.
- This setup is for team evaluation, not sensitive student data or production use.
- Keep secrets in provider environment settings only. Never commit `.env` files or real credentials.

## Branch and data safety

- All deployment configuration is committed to `feature/frontend-demo`.
- `main` is not modified.
- The local Docker PostgreSQL volume is not touched by these steps.
- The Neon database is a separate shared team-demo database.
