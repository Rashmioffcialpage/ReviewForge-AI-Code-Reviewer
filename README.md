# ReviewForge — AI Code Reviewer

[![CI](https://github.com/Rashmioffcialpage/ReviewForge-AI-Code-Reviewer/actions/workflows/ci.yml/badge.svg)](https://github.com/Rashmioffcialpage/ReviewForge-AI-Code-Reviewer/actions/workflows/ci.yml)

Review uploaded diffs or public GitHub pull requests, inspect findings with validated file and line references, and reopen saved results.

## Features

- Next.js interface for diff uploads and public PR imports.
- FastAPI input validation and Redis/RQ background processing.
- Gemini analysis with a mock mode for local testing.
- Strict review schema and exact added-line citation checks.
- Server-sent events for job progress and completed results.
- PostgreSQL review history and finding feedback.
- Password login, HTTP-only session cookies, and server-side logout.
- Ownership checks for uploads, reviews, progress streams, and feedback.
- Per-user daily submission quotas and a usage dashboard.
- Token usage and request latency reporting.
- One SDK retry for eligible temporary provider failures.
- GitHub Actions for Python tests, mock evaluation, frontend builds, and PostgreSQL ownership/concurrent-quota checks.

## Architecture

The Next.js frontend proxies requests to FastAPI. FastAPI validates the diff and queues a review in Redis. The worker calls Gemini, validates the returned review, and persists completed results in PostgreSQL.

Progress events report job state; the validated review is delivered when complete. This is not token-by-token model streaming.

## Local setup

Requires Python 3.12, Node.js 22, and Docker.

```bash
git clone https://github.com/Rashmioffcialpage/ReviewForge-AI-Code-Reviewer.git
cd ReviewForge-AI-Code-Reviewer

python3.12 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt

cp .env.example .env
```

Mock mode does not call Gemini. For AI reviews, edit `.env` locally:
set `REVIEW_MODE=gemini` and provide `LLM_API_KEY`.
Never commit the real key.

Start PostgreSQL and initialize its schema:

```bash
docker compose -f compose.database.yaml up -d --wait

docker compose -f compose.database.yaml exec -T postgres \
  psql -v ON_ERROR_STOP=1 -U reviewforge -d reviewforge \
  < services/api/schema.sql
```

Apply the account and ownership migration:

```bash
docker compose -f compose.database.yaml exec -T postgres \
  psql -v ON_ERROR_STOP=1 -U reviewforge -d reviewforge \
  < services/api/migrations/002_user_accounts.sql
```

Create a local account from the repository root:

```bash
./.venv/bin/python scripts/create_user.py
```

Enter an email and a password containing 12–128 characters.
Passwords are stored as salted PBKDF2-SHA256 hashes.
Account creation is currently a local CLI operation; there is no public signup or password-reset flow.

Start Redis once:

```bash
docker run -d --name reviewforge-redis \
  -p 127.0.0.1:6380:6379 \
  -v reviewforge-redis-data:/data \
  redis:7-alpine redis-server --appendonly yes
```

For later sessions, use `docker start reviewforge-redis`.

### Terminal 1 — API

From the repository root:

```bash
./.venv/bin/python -m uvicorn services.api.app.main:app \
  --host 127.0.0.1 --port 8020
```

### Terminal 2 — Worker

From the repository root:

```bash
./.venv/bin/rq worker reviews \
  --url redis://127.0.0.1:6380/0 \
  --worker-class rq.worker.SimpleWorker \
  --serializer json
```

### Terminal 3 — Frontend

```bash
cd apps/web
npm ci
npm run build
npm run start -- --port 3001
```

Open http://localhost:3001/login and sign in with your local account.
Use http://localhost:3001/usage to view quotas and recorded token totals.
API documentation: http://127.0.0.1:8020/docs.

## Try a review

After signing in, upload `evals/cases/division_by_zero.diff`, or choose public GitHub PR import and paste a real PR URL.

In Gemini mode, the division-by-zero example can produce a finding at `calculator.py:2`. Mock mode performs no AI analysis and returns no findings.

Use Review history to reopen completed reviews without another model request.

## Checks and evaluation

From the repository root:

```bash
./.venv/bin/python -m pytest -q
./.venv/bin/python evals/evaluate.py --mode mock
```

Optional live evaluation makes Gemini requests:

```bash
./.venv/bin/python evals/evaluate.py --mode gemini
```

The three development cases cover a division-by-zero regression, a clean change, and an instruction embedded in a comment.

Schema, citation, and expected-location checks do not establish semantic correctness. Findings still require developer review. This small suite does not establish performance on unseen repositories.

## Limits and scope

- Upload limit: 1 MB. Gemini review and PR import limit: 40 KB.
- Public GitHub PRs only; GitHub access limits can affect imports.
- Findings cite added lines and quote their exact text.
- No findings does not guarantee defect-free code.
- Completed results persist in PostgreSQL; queue state depends on Redis.
- This is a local portfolio application with session authentication and per-user ownership checks.
- Daily submission limits: 10 Gemini and 50 mock reviews per user, resetting at midnight UTC.
- Reserved submissions count toward quotas even if queueing or processing fails.
- Token totals cover persisted completed reviews; failed attempts and unreported retry usage are excluded.
- Submission limits are not dollar spending caps.
- For HTTPS deployment, configure `SESSION_COOKIE_SECURE=true` in the frontend environment.
- The PostgreSQL image includes pgvector; embedding retrieval is not implemented.
- GitHub CI checks tests and builds; it does not deploy the application.
- Diff content is sent to Gemini when Gemini mode is enabled.

## Screenshots

### Review findings and evidence

![Review findings and evidence](docs/images/review.png)

### Review history

![Saved review list](docs/images/review_history.png)

### Saved review details

![Saved review details](docs/images/history.png)

## PostgreSQL integration checks

With PostgreSQL running and the schema and migrations applied, run these
from the repository root:

```bash
./.venv/bin/python scripts/check_ownership.py
./.venv/bin/python scripts/check_quota.py
```

The ownership check uses temporary users and rolls back its database changes.
The quota check exercises concurrent reservations and removes its temporary
test records afterward. Neither check calls Gemini.

## Docker Compose demo

Requires Docker with Compose. From the repository root:

```bash
docker compose -p reviewforge-demo -f compose.yaml up --build -d

docker compose -p reviewforge-demo -f compose.yaml exec api   python scripts/create_user.py
```

Open http://localhost:3002/login and sign in with the account you created.

Compose runs the Next.js frontend, FastAPI API, RQ worker, PostgreSQL,
and Redis. A one-time initialization service applies the schema and SQL
migrations before the API and worker start.

This demo uses mock mode: no Gemini requests are made. Upload
`evals/cases/division_by_zero.diff` to test background processing and saved
history. A mock review returns no findings and explicitly states that no
AI analysis was performed.

The demo has a separate database from the manual local setup. Accounts
and reviews from that setup are not copied. Named volumes retain database
data, Redis data, and uploads across container recreation.

`APP_ORIGIN=http://localhost:3002` configures the browser origin accepted
by login, logout, and proxied POST requests. Use localhost consistently.
The API is available at http://127.0.0.1:8021/docs; PostgreSQL and Redis
have no published host ports in this Compose setup.

Inspect services and logs:

```bash
docker compose -p reviewforge-demo -f compose.yaml ps -a
docker compose -p reviewforge-demo -f compose.yaml logs --tail=50 api worker web
```

The initialization service exiting with code 0 is expected.

Stop the demo while retaining its volumes:

```bash
docker compose -p reviewforge-demo -f compose.yaml down
```

The database password in Compose is for local demonstration only.

## Docker integration smoke test

With the Compose demo running, execute:

    python3 scripts/smoke_stack.py

The test checks anonymous access rejection, foreign-origin rejection,
login, diff upload, background mock processing, saved history, rendered
review details, and logout session revocation.

It creates a temporary account and removes its account, review, and
upload records afterward. It requires mock mode and makes no Gemini
requests.

The Docker integration smoke test GitHub Actions workflow builds and
starts the stack, runs these checks, and stops the CI containers.
