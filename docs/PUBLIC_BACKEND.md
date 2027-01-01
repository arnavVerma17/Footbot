# Phase 29: Historical public service — deployment candidate

The owner chose a historical portfolio demo first. This is a separate, small FastAPI application backed by the same six CC0-only models and archive as Phase 28. The original `app.py`, local provider integration, private prepared artifacts, live ledger, scheduler, tournament and other advanced private workspaces remain local. They are **not** made public by this service. Phase 30 targets integration of the public frontend with these server APIs and deployment after the release gates, not unconditional exposure of the private application.

**Observed local evidence:** all ten new backend/runtime tests passed (21.39 seconds): all six competition APIs and prediction modes, independent permutation-oracle explanations, neutral symmetry, head-to-head, startup/shutdown readiness, asset and route allowlists, host/origin/body/query restrictions, peer pacing and package tamper/path checks. The generated `public-runtime-phase29` package passed exact source verification (33 files, 788,290 bytes). The startup preflight executed from that package, using the existing local Python environment, returned `ready: true`, `live: false` with all seven checks and six static files (699,671 bytes). After the transitive pins were tightened to the installed Python 3.12 versions, the six runtime/source-policy tests also passed (3.00 seconds). A fresh install and full source-only regression are still required. No automated public listener, Linux dependency scan, hosted service, server-integrated frontend, or live provider scope is claimed.

## Runtime boundary

- `src/public_api.py` loads the verified historical snapshots and fits the six public models at startup. It precomputes the existing six-file static showcase in memory, checks both prediction modes, neutral orientations and additive explanations, then reports readiness. No raw private files, model deserialization, HTTP provider calls, databases, uploads, user accounts, background jobs, or `.env.local` loading. An accidentally injected nonempty `FOOTBALL_DATA_TOKEN` or enabled private pipeline causes launch to fail without logging the credential. No public `app.py` import.
- `src/public_runtime.py` creates and verifies a small, explicit runtime tree from the two public archives, the required Python modules, the four static templates and the public requirements, with SHA-256/size manifest. It rejects extra files/directories, links and changed content. The existing Dockerfile is for the private prepared-artifact demo and is **not** the Dockerfile for this public backend. The runtime package limits the files used by the public application; it is not an OS sandbox around the host checkout. Host only from the reviewed public Git commit, without private mounts, caches or secret environment values.
- `requirements-public.txt` pins the two direct dependencies and their Python 3.12 runtime dependencies based on the installed development environment. It omits the private numerical/ML stack, provider client, YAML parser, packaging build tools and test dependencies. FastAPI's declared OpenTelemetry API dependency alone is not a telemetry exporter; none is configured by this app. A fresh isolated Linux install, package consistency check, advisory review and startup check are required (pins do not prove vulnerability absence, platform wheel availability or identical transitive resolution).
- `src/public_guard.py` uses exact path/method allowlists, an exact host allowlist, explicit loopback-only local mode, no forwarding-header trust or CORS, rejects cross-origin API calls, duplicate sensitive headers, advertised request bodies, unexpected/duplicate query parameters and oversized queries. Security response headers include a self-only resource policy, no framing, no sniffing, no-store, referrer/permission restrictions and HSTS only in hosted mode behind Render's HTTPS edge. No API docs, `/admin`, generic static mount, private routes or write operations. Per-process global/transport-peer fixed-window budgets and active request cap cover API/assets; health probes are cheap and excluded. Render's proxy may cause legitimate clients to share a peer quota. These are defense-in-depth, not distributed per-user rate limiting, DDoS protection or an Internet security certification. Uvicorn disables proxy-header trust, request access logs, server banner and websockets, uses one process and bounds concurrency/keep-alive.
- Existing `web/showcase` remains the tested Phase 28 browser-only interface, including its `connect-src 'none'` HTML policy. Serving that exact bundle from the backend proves same-origin hosting, not that the UI calls the API. Phase 30 must wire the UI to server inference via a specifically reviewed hosted build/policy and preserve the standalone GitHub Pages mode. Do not silently claim a browser prediction is server-generated.

## Read-only API (version 1.0.0)

All calls are GET, all inputs validated against the chosen competition's archive. `neutral` accepts `true` or `false`; `mode` accepts `standard` (three outcomes) or `decisive` (conditional on a 90-minute winner). Unknown/duplicate query fields or clubs return a generic 422. Probabilities are in fixed order `home_win`, `draw`, `away_win`; winner-only sets draw to zero and returns the original unconstrained probabilities separately. The feature effects use identical probability-space Shapley math as the browser (reference: equally matched clubs, neutral venue). Reliability is based on the held-out top-outcome probability bin, including count/accuracy; it does not indicate actual confidence for the current hypothetical match. Head-to-head is a descriptive regulation-time aggregate, not an additional feature.

| Route | Query |
| --- | --- |
| `/healthz`, `/readyz` | none; readiness requires all six fitted models and static assets |
| `/api/public/status` | none; responds `mode: historical`, `live: false`, archive summary |
| `/api/public/competitions` | none; labels, club lists, source/license and snapshot dates |
| `/api/public/model` | `competition` (ucl/en/es/de/it/fr); model version, historical metrics and reliability bands |
| `/api/public/team` | `competition`, `club`; form/rating context |
| `/api/public/predict` | `competition`, `home`, `away`, optional `neutral`, `mode`; probabilities, explanation, matchup, historical reliability |
| `/api/public/season` | `season` such as `2025-26`; UCL archive season |

## Local release candidate (Windows Command Prompt)

From the project root and existing environment:

```cmd
python -m src.source_release
python -B -m src.public_runtime --output public-runtime-phase29
python -B -m src.public_runtime --verify-only --output public-runtime-phase29
cd public-runtime-phase29
..\.venv\Scripts\python.exe -B -m src.public_api --check
..\.venv\Scripts\python.exe -B -m src.public_api
```

If the verified package already exists, skip creation; do not overwrite a mixed output directory. The `-B` flag prevents Python caches from changing its exact file allowlist. The server binds only `127.0.0.1:8014`; existing port 8000 private app and 8013 preview do not need to be stopped. No credential is required; if a provider variable was explicitly exported in this terminal, use a new terminal with no provider or pipeline environment variables. Do not paste a token into a command or the conversation. In a second terminal:

```cmd
curl.exe http://127.0.0.1:8014/readyz
curl.exe http://127.0.0.1:8014/api/public/status
curl.exe -G "http://127.0.0.1:8014/api/public/predict" --data-urlencode "competition=ucl" --data-urlencode "home=Real Madrid" --data-urlencode "away=Liverpool" --data-urlencode "mode=decisive"
curl.exe -i http://127.0.0.1:8014/api/live
```

Require readiness true, historical mode, live false, valid probabilities with five feature contributions, and HTTP 403 for the old private/live endpoint. The home page opens at `http://127.0.0.1:8014/`. Stop the preview with Ctrl+C in its terminal. Review source-only test results and Git inventory; do not push generated runtime directories.

## Proposed Phase 30 host (no service created)

Render's native Python web service is a reasonable portfolio-preview candidate; its free plan has cold starts and resource limits, and Render does not recommend free instances for production. This bypasses the private prepared-artifact image path, **not** the need for dependency and host risk reviews. See [web services](https://render.com/docs/web-services), [free instance constraints](https://render.com/docs/free), [environment variables](https://render.com/docs/environment-variables), [Python version](https://render.com/docs/python-version), [health checks](https://render.com/docs/health-checks), [manual deployments](https://render.com/docs/deploys). Current official docs were checked during Phase 29; review current availability, plan and costs before actual setup.

After exact-commit source CI and explicit owner approval, configure a **new** service for `arnavVerma17/Footbot`, not an existing unrelated service. Prefer the public repo URL/manual deploy, or set auto-deploy Off. Use the Python 3.12 family (select a supported, audited patch release; the current default is not 3.12). Use a new service with no persistent disk, no provider secret and no private artifacts. Proposed build command from repo root:

```sh
python -B -m src.public_runtime --output public-runtime-phase29 && python -B -m src.public_runtime --verify-only --output public-runtime-phase29 && python -m pip install -r public-runtime-phase29/requirements-public.txt && python -m pip check && (cd public-runtime-phase29 && python -B -m src.public_api --check)
```

Start command:

```sh
cd public-runtime-phase29 && python -B -m src.public_api --hosted
```

`--hosted` only accepts Render's documented `RENDER=true`, exact `RENDER_EXTERNAL_HOSTNAME` under `onrender.com`, and valid `PORT`; it explicitly binds `0.0.0.0`. Use `/readyz` as the HTTP health check with the assigned Render hostname. HTTPS is terminated by the platform. Custom domains require a separate allowlist/health-check review; do not work around host validation. Fresh build cache if a previous nonempty package directory exists. The free plan's build/start timings and Linux package compatibility are not yet measured. Do not enable live access or expose the old local app through a proxy.

Before hosting: isolated Linux install and dependency scan on the exact public requirements (e.g. pip-audit from a separate scanner env), inspect and address high/critical or otherwise material findings, verify all pins, retest request guard and startup, and test server JSON/browser parity on all six competitions after Phase 30 integration. Require exact-commit CI, owner-supported free/paid plan and final deployment approval. Confirm the deployment is actually live, then test the public HTTPS endpoint, health, response headers, API denials, mobile UI, resource limits and logs. No public service or billable resource has been created by Phase 29.

## Live integration gate

The existing local provider integration remains unchanged and isolated. Football-Data.org [terms](https://www.football-data.org/about) section 2.3 assigns a key to its registered application/domain; attribution and subscription conditions also apply. The owner chose historical-first, so the provider key, live fetch routes, caching and forecast ledger are absent from this public runtime. On an approved final domain, separately verify subscription scope, caching/display permissions, data coverage, API pacing, secret rotation and server-only credential storage before designing a limited scheduled fetch, last-known/expired state, stale-data labels and prospective forecasts. Do not expose a token or a user-triggered arbitrary provider proxy. This is not legal certification or a claim that current live data is available.
