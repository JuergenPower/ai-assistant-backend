# Applied AI Lab Backend

## Agent tools

The agent includes `web_search`, `web_extract`, and `paper_search`.
`paper_search` uses OpenAlex semantic search and requires `OPENALEX_API_KEY`.
The application validates its required environment variables before accepting
requests and exits with a configuration error when one is missing.

## Requirements

- Python 3.14 (developed and tested with Python 3.14.3)
- Git
- An OpenAI API key

## Setup on Windows (PowerShell)

1. Clone the repository and enter its folder:

   ```powershell
   git clone https://github.com/JuergenPower/ai-assistant-backend.git
   cd ai-assistant-backend
   ```

2. Check that Python 3.14 is installed:

   ```powershell
   py -3.14 --version
   ```

3. Create and activate a project virtual environment:

   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   The prompt should start with `(.venv)`. Activate the environment again in
   each new terminal session.

4. Install the project dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

5. Make the source modules importable in this PowerShell session:

   ```powershell
   $env:PYTHONPATH = (Join-Path $PWD "src")
   ```

   Repeat this in each new terminal session before running the backend or tests.

6. Create a local environment file from the example:

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` and set:

   - `OPENAI_API_KEY` to your OpenAI API key.
   - `OPENAI_ADMIN_KEY` (optional) to a read-only API Platform Admin key used
     to retrieve OpenAI organization usage and spend limits.
   - `OPENAI_MODEL` to a model available to your OpenAI project. example: gpt-5.6-luna
   - `TAVILY_API_KEY` to your Tavily API key for web search.
   - `OPENALEX_API_KEY` to your OpenAlex API key for paper search and usage
     reporting.
   - `DB_PASSWORD` to a URL-safe random password for PostgreSQL.
   - `DATABASE_URL` to the SQLAlchemy connection URL. For a local backend, use
     `postgresql+psycopg://app:<password>@db:5432/applied_ai_lab`.
   - `SESSION_COOKIE_SECURE` to `false` for local HTTP development; set it to
     `true` when the backend is served over HTTPS.

   Keep `.env` private; it is excluded from Git.

   To include full inputs and outputs in LangSmith traces during testing, set
   `LANGSMITH_HIDE_INPUTS=false` and `LANGSMITH_HIDE_OUTPUTS=false` in `.env`
   or the server environment, then restart the backend. LangSmith will receive
   the full conversation data, so use only non-sensitive test inputs. Restore
   both values to `true` when you no longer want to record inputs and outputs.

   Alternative to hide OPENAI_API_KEY from your dev AI:

   ```powershell
   $secureKey = Read-Host "OpenAI API key" -AsSecureString
   $env:OPENAI_API_KEY = (New-Object System.Net.NetworkCredential("", $secureKey)). Password
   $env:OPENAI_MODEL = "MODEL_NAME"
   $env:DATABASE_URL = "postgresql+psycopg://app:URL_SAFE_DB_PASSWORD@localhost:5432/applied_ai_lab"
   $env:SESSION_COOKIE_SECURE = "false"
   ```

## Database migrations

Create new migration files from the repository without a local database:

```powershell
python -m alembic revision -m "describe the schema change"
```

Edit the generated `upgrade()` and `downgrade()` operations, then deploy the
image containing that file. Apply it to the Compose database with:

```powershell
docker compose -f docker-compose.dev.yml exec -it backend python -m alembic upgrade head
```

## (Admin) User Creation

For Docker Compose, run the commands in the backend service container:

```powershell
docker compose -f docker-compose.dev.yml exec -it backend python -m auth.create_admin
docker compose -f docker-compose.dev.yml  exec -it backend python -m auth.create_user
```

These are operator commands; public signup is not available. Administrators
can manage accounts through the admin-only user management API below.
Login uses a database-backed session cookie; the browser must send the returned
`X-CSRF-Token` header with state-changing authenticated requests.

## User management API

An authenticated administrator can manage users through:

- `GET /api/users` lists users.
- `POST /api/users` creates a user. The JSON body contains `username`,
  `password`, and optional `is_admin` (defaults to `false`).
- `DELETE /api/users/{user_id}` deletes a user. Administrators cannot delete
  their own account.

All endpoints require an active administrator session. `POST` and `DELETE`
also require the session's `X-CSRF-Token` header. User responses contain
`id`, `username`, `is_active`, `is_admin`, and `created_at`; they never include
passwords or password hashes.

## Run the development server

With the virtual environment activated and `.env` configured, run:

```powershell
python -m uvicorn main:app --reload --env-file .env
```

or if you set the secrets manually in the powershell session just run

```powershell
python -m uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API documentation.
`GET /health` checks that the backend is running.

Use `POST /api/auth/login` with the admin username and password to establish a
session. The login response contains the CSRF token needed for authenticated
state-changing requests.

Press `Ctrl+C` in the terminal to stop the server.

## Build and publish the backend image

Build and run the image locally from the repository root:

```powershell
docker build -t ai-assistant-backend:local .
docker run --rm --env-file .env -p 8000:8000 ai-assistant-backend:local
```

The image does not contain `.env` or application secrets. Pass configuration
such as `OPENAI_API_KEY`, `OPENAI_ADMIN_KEY`, `OPENAI_MODEL`, `TAVILY_API_KEY`,
`OPENALEX_API_KEY`, `DATABASE_URL`, and `SESSION_COOKIE_SECURE` when the
container is run. Apply Alembic migrations before starting the application.

To publish an image manually, open **Actions**, select **Build and publish
backend image**, and choose **Run workflow**. The workflow publishes
`ghcr.io/juergenpower/ai-assistant-backend` with both a `latest` tag and a
commit-SHA tag. The workflow does not run on pushes.

After the first successful publish, change the package visibility to **Public**
in the package settings on GitHub if the VPS should pull the image without
authenticating.
