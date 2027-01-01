# Phase 30: Historical full-stack service - deployment candidate

The owner chose a historical portfolio demo first. This is a separate FastAPI application backed by the same six CC0-only models and archive as the offline Pages showcase. The original `app.py`, local provider integration, private prepared artifacts, live ledger, scheduler, tournament and other advanced private workspaces remain local. They are **not** made public by this service.

**Phase 29 evidence:** owner verified 98 isolated source tests, the Git safety inventory, commit `62f6580`, and seven startup checks on `/readyz` (version 1.0.0, `live: false`).

**Phase 30 evidence:** the generated 34-file `public-runtime-phase30` package passed exact source verification (798,124 bytes). The local isolated package preflight with the existing Python environment returned version 1.1.0, `ready: true`, `live: false`, seven checks and seven UI files. The owner ran all 102 source-only tests successfully and the targeted Git safety checks passed. After restarting the Phase 30 server, browser QA verified actual FastAPI inference on all six competitions in both outcome modes (12 combinations), integer-display probability sums of 100%, five explanation effects and two matchup profiles per prediction, neutral-venue swap symmetry, and identical-team rejection. At the tested mobile width (375 CSS pixels of usable document space), the document and prediction section did not overflow; no browser warnings/errors were observed. The automated DOM lifecycle regression covers failed, superseded and retried requests. The separate Linux runtime CI audit and actual public deployment remain pending. No live-provider access is included.

## Runtime boundary

- `src/public_api.py` loads the verified historical snapshots and fits the six public models at startup. It derives a seven-file server UI bundle in memory from the verified static archive, strips the fitted weights/column mapping and model club feature/head-to-head states from the client archive, checks both prediction modes, neutral orientations and additive explanations, then reports readiness. No raw private files, model deserialization, HTTP provider calls, databases, uploads, user accounts, background jobs, or `.env.local` loading. An accidentally injected nonempty `FOOTBALL_DATA_TOKEN` or enabled private pipeline causes launch to fail without logging the credential. No public `app.py` import.
- `src/public_runtime.py` creates and verifies a small, explicit runtime tree from the two public archives, the required Python modules, the five static templates and the public requirements, with SHA-256/size manifest. It rejects extra files/directories, links and changed content. The existing Dockerfile is for the private prepared-artifact demo and is **not** the Dockerfile for this public backend. The runtime package limits the files used by the public application; it is not an OS sandbox around the host checkout. Host only from the reviewed public Git commit, without private mounts, caches or secret environment values.
- `requirements-public.txt` pins the two direct dependencies and their Python 3.12 runtime dependencies based on the installed development environment. It omits the private numerical/ML stack, provider client, YAML parser, packaging build tools and test dependencies. FastAPI's declared OpenTelemetry API dependency alone is not a telemetry exporter; none is configured by this app. A fresh isolated Linux install, package consistency check, advisory review and startup check are required (pins do not prove vulnerability absence, platform wheel availability or identical transitive resolution).
- `src/public_guard.py` uses exact path/method allowlists, an exact host allowlist, explicit loopback-only local mode, no forwarding-header trust or CORS, rejects cross-origin API calls, duplicate sensitive headers, advertised request bodies, unexpected/duplicate query parameters and oversized queries. Security response headers include a self-only resource policy, no framing, no sniffing, no-store, referrer/permission restrictions and HSTS only in hosted mode behind Render's HTTPS edge. No API docs, `/admin`, generic static mount, private routes or write operations. Per-process global/transport-peer fixed-window budgets and active request cap cover API/assets; health probes are cheap and excluded. Render's proxy may cause legitimate clients to share a peer quota. These are defense-in-depth, not distributed per-user rate limiting, DDoS protection or an Internet security certification. Uvicorn disables proxy-header trust, request access logs, server banner and websockets, uses one process and bounds concurrency/keep-alive.
- The static Pages bundle keeps `connect-src 'none'` and runs the existing offline model. The server-only template marker, `server-prediction.js`, and `connect-src 'self'` are added only in `src/public_api.server_bundle`; the HTTP CSP still denies other origins. The UI requests `/api/public/predict` using encoded competition, club, venue and mode values. It checks selection, snapshot hash, model version, probability normalization, conditional semantics, additive explanations, team and head-to-head data, and the historical reliability band. Rendering uses the response, not independent browser predictions. It aborts superseded requests, discards late results, times out after 12 seconds, hides previous results during loading/failure and offers retry; the explanation selector reuses the current verified result. There is no silent fallback or provider call. The archive and model evaluation evidence are preloaded historical data (not live APIs). Browser validation is defense in depth, not authentication or cryptographic verification of the server.
- `.github/workflows/public-runtime-ci.yml` runs separately from source CI and Pages publishing: exact runtime packaging, fresh Linux Python 3.12 venv, pinned binary-only runtime installation without additional dependencies, `pip check`, a separate pip-audit 2.10.1 scanner over the **installed** runtime path (strict, no vulnerability ignores), startup and syntax checks, loopback readiness/prediction/live-route-denial smoke. It neither deploys nor uploads private artifacts. Require both workflow runs for the exact main SHA to pass. Advisory databases and OS/base runtime coverage have limits; a successful audit is not a comprehensive vulnerability certification. See [pip-audit usage](https://github.com/pypa/pip-audit#usage).

## Read-only API (version 1.1.0)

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
python -B -m src.public_runtime --output public-runtime-phase30
python -B -m src.public_runtime --verify-only --output public-runtime-phase30
cd public-runtime-phase30
..\.venv\Scripts\python.exe -B -m src.public_api --check
..\.venv\Scripts\python.exe -B -m src.public_api
```

If the verified package already exists, skip creation; do not overwrite a mixed output directory. The `-B` flag prevents Python caches from changing its exact file allowlist. The server binds only `127.0.0.1:8014`; stop the old Phase 29 process on 8014 first; existing port 8000 private app and 8013 preview do not need to be stopped. No credential is required; if a provider variable was explicitly exported in this terminal, use a new terminal with no provider or pipeline environment variables. Do not paste a token into a command or the conversation. In a second terminal:

```cmd
curl.exe http://127.0.0.1:8014/readyz
curl.exe http://127.0.0.1:8014/api/public/status
curl.exe -G "http://127.0.0.1:8014/api/public/predict" --data-urlencode "competition=ucl" --data-urlencode "home=Real Madrid" --data-urlencode "away=Liverpool" --data-urlencode "mode=decisive"
curl.exe -i http://127.0.0.1:8014/api/live
```

Require readiness true, version 1.1.0, historical mode, live false, valid probabilities with five feature contributions, and HTTP 403 for the old private/live endpoint. In the browser at `http://127.0.0.1:8014/`, verify the status reads **FastAPI inference**, all six competitions, both outcome modes, neutral/swap behavior, result/driver/matchup data, identical-team rejection and retry. Use DevTools Network to confirm `/api/public/predict` requests and no external calls. Test API failure and mobile layout. Stop the preview with Ctrl+C in its terminal. Review source-only tests and Git inventory from the project root; do not push generated runtime directories.

## Proposed Phase 30 host (no service created)

Render's native Python web service is a reasonable portfolio-preview candidate; its free plan has cold starts and resource limits, and Render does not recommend free instances for production. This bypasses the private prepared-artifact image path, **not** the need for dependency and host risk reviews. See [web services](https://render.com/docs/web-services), [free instance constraints](https://render.com/docs/free), [environment variables](https://render.com/docs/environment-variables), [Python version](https://render.com/docs/python-version), [health checks](https://render.com/docs/health-checks), [manual deployments](https://render.com/docs/deploys). Current official docs were checked during Phase 29; review current availability, plan and costs before actual setup.

After exact-commit source CI, public-runtime CI (including advisory audit) and explicit owner approval, configure a **new** service for `arnavVerma17/Footbot`, not an existing unrelated service. Prefer the public repo URL/manual deploy, or set auto-deploy Off. Use the Python 3.12 family (select a supported, audited patch release; the current default is not 3.12). Use a new service with no persistent disk, no provider secret and no private artifacts. Proposed build command from repo root:

```sh
python -B -m src.public_runtime --output public-runtime-phase30 && python -B -m src.public_runtime --verify-only --output public-runtime-phase30 && python -m venv .venv-public && .venv-public/bin/python -m pip install --only-binary=:all: --upgrade pip==26.3.1 && .venv-public/bin/python -m pip install --only-binary=:all: --no-deps -r public-runtime-phase30/requirements-public.txt && .venv-public/bin/python -m pip check && (cd public-runtime-phase30 && ../.venv-public/bin/python -B -m src.public_api --check)
```

Start command:

```sh
cd public-runtime-phase30 && ../.venv-public/bin/python -B -m src.public_api --hosted
```

`--hosted` only accepts Render's documented `RENDER=true`, exact `RENDER_EXTERNAL_HOSTNAME` under `onrender.com`, and valid `PORT`; it explicitly binds `0.0.0.0`. Use `/readyz` as the HTTP health check with the assigned Render hostname. HTTPS is terminated by the platform. Custom domains require a separate allowlist/health-check review; do not work around host validation. Fresh build cache if a previous nonempty package directory exists. The free plan's build/start timings and Linux package compatibility are not yet measured. Do not enable live access or expose the old local app through a proxy.

Before hosting: review the exact-commit public-runtime CI audit and source CI, address any advisory findings without bypassing failures, verify pins and startup, and test server JSON/browser parity on all six competitions. Require owner-supported free/paid plan and final deployment approval. The CI scan checks installed Python packages, not Render's OS or Python interpreter. Select a supported audited Python patch version and review platform security and free-plan limits. Confirm the deployment is actually live, then test the public HTTPS endpoint, health, response headers, API denials, mobile UI, resource limits and logs. No public service or billable resource has been created in Phase 30.

## Live integration gate

The existing local provider integration remains unchanged and isolated. Football-Data.org [terms](https://www.football-data.org/about) section 2.3 assigns a key to its registered application/domain; attribution and subscription conditions also apply. The owner chose historical-first, so the provider key, live fetch routes, caching and forecast ledger are absent from this public runtime. On an approved final domain, separately verify subscription scope, caching/display permissions, data coverage, API pacing, secret rotation and server-only credential storage before designing a limited scheduled fetch, last-known/expired state, stale-data labels and prospective forecasts. Do not expose a token or a user-triggered arbitrary provider proxy. This is not legal certification or a claim that current live data is available.
