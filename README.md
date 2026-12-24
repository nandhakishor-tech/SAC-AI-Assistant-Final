# SAC AI Assistant

An SAP Analytics Cloud (SAC) custom widget backed by a separately hosted Flask
service. The browser will communicate with Flask over HTTPS; LLM and SAC
credentials and API calls will remain on the backend.

## Project status

**Confirmed in Phases 1-4:** Git repository initialized, Python environment and
Flask dependencies set up, health and chat endpoints implemented, and a Shadow
DOM chat widget configured to call the backend. `/chat` uses Groq through its
official Python SDK. No SAC integration or tool calling is implemented.

**Proposed for later phases:** the custom widget will call the backend; the
backend will mediate approved, read-only SAC API calls. GitHub Pages will host
only the widget, while Flask will be deployed separately. The Groq service is
isolated so an approved future phase can replace it with another provider.

## Structure

```text
chat-bot-widget/
  manifest.json        SAC Custom Widget manifest
  chat-widget.js       Shadow DOM component and Flask request client
  styles.css           Isolated chat interface styles
  index.html           Local UI preview
backend/
  app.py               Flask application and health endpoint
  config.py            Local environment configuration
  requirements.txt     Python dependencies
  .env.example         Local configuration template
  routes/              Flask route modules
  services/
    groq_service.py    Backend-only Groq API client
    sac_service.py     SAC integration (later phase)
  verify_groq_model.py Checks model availability for the configured key
  tools/               Validated tool definitions (later phase)
  utils/               Shared response and error helpers (later phase)
  tests/               Backend request and CORS tests
.gitignore
README.md
```

## Phase 1: run the backend locally

Requires Python 3.12 or later and Git. From the project root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
python -m flask --app backend.app run
```

Alternatively, from the `backend` directory, run `python app.py`.

Then request `http://127.0.0.1:5000/health`. Expected JSON:

```json
{
  "status": "success",
  "message": "SAC AI Assistant backend is running"
}
```

The health endpoint confirms only that Flask is running; it does not demonstrate
connectivity to Groq or SAC.

## Phase 2: preview the widget

From the project root, run:

```powershell
python -m http.server 8000 --directory chat-bot-widget
```

Open `http://127.0.0.1:8000/`. The widget can be configured with the `apiUrl`,
`title`, `width`, `height`, and `timeoutMs` manifest properties. For local connectivity, set
`apiUrl` through the preview URL:

```text
http://127.0.0.1:8000/?apiUrl=http%3A%2F%2F127.0.0.1%3A5000
```

`apiUrl` is the Flask backend base URL without `/chat`; the widget appends that
route. In SAC, set `apiUrl` to the deployed backend base URL. The widget requires
HTTPS for non-local backend URLs.

## Phase 3: chat connectivity

`POST /chat` accepts a JSON object with a non-empty string `message` and
returns a JSON `status` and `reply`. Malformed JSON and invalid messages return
JSON errors with an appropriate 4xx status.

Local CORS is limited to `http://localhost:8000` and
`http://127.0.0.1:8000` by default. Set `CORS_ORIGINS` in the backend
environment to a comma-separated list of approved origins when deploying; do
not use a wildcard for production.

Run the built-in backend tests from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend\tests
```

## Phase 4: Groq integration

The backend uses Groq's official Python SDK. Install the updated dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Edit the existing `backend\.env` in place; do not copy the example over it.
Set `GROQ_API_KEY` there only, never in the widget or a checked-in file.
`GROQ_MODEL` selects the model, `GROQ_TIMEOUT_MS` sets the request timeout
(default `15000` ms), and `GROQ_MAX_OUTPUT_TOKENS` caps replies (default
`256`). `GROQ_CACHE_TTL_SECONDS` controls the in-memory cache of identical
successful questions (default `120` seconds; `0` disables it). Restart Flask
after changing settings.

The example model `openai/gpt-oss-20b` is listed in Groq's supported model
catalog and model documentation. Verify that it is available to your API key
before making a generation request:

```powershell
.\.venv\Scripts\python.exe -m backend.verify_groq_model
```

This verification calls Groq's model-list endpoint only; it does not generate
text or print the API key. Choose an available model by changing `GROQ_MODEL`
in `backend\.env` if necessary. The model listing can vary by account.

The Groq service reuses SDK clients, retains the bounded 64-entry response
cache, and makes one attempt per uncached request (automatic SDK retries are
disabled). Successful and failed chat responses retain `Cache-Control:
no-store` and `X-Response-Time-Ms`; upstream status is reported in
`X-Groq-Status`. `/chat` keeps the same JSON contract and the widget requires
no architecture changes. The system instruction remains concise and prevents
fabricating tenant-specific SAC data. No SAC API integration or tool calling is
implemented.

The backend test suite uses mocked provider responses and makes no live Groq
generation requests. A configured Groq key and model are required for manual
live testing; the local `.env` is not included in this project change.

The manifest's GitHub Pages URL is a placeholder
(`https://github-username.github.io/repository-name/...`). Replace the owner
and repository with the actual GitHub Pages address before importing it into
SAC. No repository identity or published JavaScript URL has been provided, so
publication is not yet verified.

## Open questions requiring approval

1. May SAC business data be sent indirectly through Flask to an external LLM?
2. Which cloud platform will host Flask?
3. Which approved authentication method will be used for SAC API access?
4. How will access to multiple SAC tenants and clients be authorized?
5. What audit logging is required?
6. Who will manage billing for the approved LLM provider?
7. What data security and retention policies apply?

No choice has been made for these items. SAC API endpoints and authentication
must be verified against official SAP documentation and tenant configuration
before implementing the integration.
