# Secure Tool-Calling Agent Service

A small FastAPI service demonstrating authenticated tool calling, per-user rate limiting, and explicit boundaries around untrusted tool output. The tools are registered with LangChain Core's `@tool` decorator, which provides tool descriptions and input schemas. The included `StubModel` is deterministic and free: it dispatches `search notes: <query>` or `read file: <name>` requests without an external provider. Replace the model adapter in `app/agent.py` to connect a provider; keep tool authorization and path checks outside model prompts.

## Run and test (under five minutes)

Requirements: Python 3.12+ for local runs, or Docker Compose.

### Docker Compose

From this directory, make a local environment file and generate its signing key:

```powershell
Copy-Item .env.example .env
$secret = python -c "import secrets; print(secrets.token_urlsafe(48))"
(Get-Content .env) -replace '^JWT_SECRET=.*$', "JWT_SECRET=$secret" | Set-Content .env
docker compose up --build
```

In another terminal, mint a regular-user token and try the service:

```powershell
$env:JWT_SECRET = (Select-String '^JWT_SECRET=' .env).Line.Split('=', 2)[1]
$token = python -m app.token --user alice --role user
Invoke-RestMethod http://localhost:8000/chat -Method Post `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType 'application/json' -Body '{"message":"search notes: welcome"}'
```

To try the restricted file tool, mint an admin token instead (`--role admin`) and request `{"message":"read file: <filename>"}`. The sandbox starts empty; add only trusted demo files to `sandbox/` before starting the service. Compose mounts that directory read-only into the container. `/docs` exposes the local OpenAPI UI.

### Local Python

Run these steps in PowerShell from the project directory. Python 3.12 or later is required.

#### Step 1: Create and activate a virtual environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

#### Step 2: Install the project and development dependencies

```powershell
python -m pip install -e ".[dev]"
```

#### Step 3: Configure the signing secret

Create `.env` and generate a secret only if the file does not already exist:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    $secret = python -c "import secrets; print(secrets.token_urlsafe(48))"
    (Get-Content .env) -replace '^JWT_SECRET=.*$', "JWT_SECRET=$secret" | Set-Content -Encoding ascii .env
}
```

If `.env` already exists, make sure `JWT_SECRET` contains your own secret of at least 32 bytes, not the example placeholder. Keep the secret private.

The app does not load `.env` automatically. Set the environment variables for this terminal:

```powershell
$env:JWT_SECRET = (Select-String '^JWT_SECRET=' .env).Line.Split('=', 2)[1]
$env:JWT_ISSUER = 'adish-agent'
$env:JWT_AUDIENCE = 'adish-agent-api'
```

#### Step 4: Start the service

```powershell
uvicorn app.main:app --reload
```

Leave this terminal running. API documentation is available at http://localhost:8000/docs.

#### Step 5: Generate a token

Open a second PowerShell terminal in the project directory. Activate the environment and set the same authentication variables:

```powershell
.\.venv\Scripts\Activate.ps1
$env:JWT_SECRET = (Select-String '^JWT_SECRET=' .env).Line.Split('=', 2)[1]
$env:JWT_ISSUER = 'adish-agent'
$env:JWT_AUDIENCE = 'adish-agent-api'
$token = python -m app.token --user alice --role user
```

#### Step 6: Send a request

In the second terminal, call the chat endpoint:

```powershell
Invoke-RestMethod http://localhost:8000/chat -Method Post `
  -Headers @{ Authorization = "Bearer $token" } `
  -ContentType 'application/json' -Body '{"message":"search notes: welcome"}'
```

The response contains the welcome note and the tool call. To read a sandbox file, mint a token with `--role admin` and send `read file: <filename>` instead.

#### Step 7: Run checks

```powershell
pytest
ruff check .
```

## Security and threat model

Assets: User identities, JWT signing secret, sandbox files, and service availability.
Untrusted inputs: HTTP requests, tokens, file paths, and tool output.
Authentication: Requests require a signed JWT. Invalid tokens are rejected; the signing secret comes from the environment.
Authorization: Only users with the admin role can call read_file.
File access: Path checks restrict reads to the sandbox. Parent-directory traversal is tested.
Prompt injection: The stub plans only from the original message, not tool output. A test confirms a hostile note cannot trigger a second tool call.
Availability: Per-user rate limiting and message-length limits reduce basic abuse.
Logging: Application logs are structured and omit tokens and message content. Optional external tracing requires separate control.
Not defended: The file checks are vulnerable to concurrent sandbox changes; rate limits are process-local. TLS, key rotation, account management, and production monitoring are not provided.

## What I'd do with another week

1. Connect a real LLM provider instead of the scripted planner. Define clear tool inputs, limit how many times tools can be called, require approval for sensitive actions, and test against malicious prompts.
2. Move rate limiting to Redis so it works across multiple instances. Add limits for requests and concurrent work, along with timeouts for provider calls.
3. Use managed storage for signing keys and rotate them regularly. Add proper user and role management, TLS, and network restrictions.
4. Run the file tool in an isolated worker with read-only mounts and file descriptor-based path checks. Give each user access only to their own sandbox.
5. Add metrics and tracing that removes sensitive data. Scan dependencies and containers, and test the service under load and failure conditions.

## Deliberate scope cuts

- Uses a scripted, zero-cost model instead of a paid provider to make behavior reproducible and tests deterministic.
- Implements only two local tools and no conversation persistence, frontend, streaming, or external network access by default; avoids adding SSRF and data-retention risks to a short exercise.
- Keeps JWT minting as a local CLI utility rather than a public endpoint, and uses an in-memory limiter rather than adding Redis infrastructure.
