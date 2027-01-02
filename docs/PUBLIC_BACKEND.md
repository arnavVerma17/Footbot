# Public backend: historical full-stack service

## Phase 36 - Multi-page dashboard (v1.6.0 candidate, not deployed)

Public navigation now serves fixed pages rather than anchor sections in one document: `/`, `/predict`, `/leagues`, `/leagues/en`, `/leagues/es`, `/leagues/de`, `/leagues/it`, `/leagues/fr`, `/champions-league`, `/teams`, `/fixtures`, `/tactics`, `/tournaments`, `/models`, `/monitoring`. The generated HTML includes only the relevant workspace; shared assets use absolute same-origin paths. `/index.html` remains an overview alias. Known legacy hosted hashes redirect to their corresponding workspace. Arbitrary paths and write methods remain denied. The static showcase keeps its separate single-page files.

`GET /api/public/team-intelligence?competition=en&home=...&away=...` returns archived profiles, matching head-to-head totals and all archived Elo ratings for one verified competition, with snapshot identity and cutoff. It rejects unknown or identical clubs and does not return model weights or provider state. The page is separate from UCL history and does not imply a shared cross-competition Elo scale or current form.

Run validation in the owner's disconnected environment (the agent's local preflight encountered an unauthorized outbound telemetry request):

```cmd
python -m src.source_release
python -m src.public_runtime --output public-runtime-phase36
python -m src.public_runtime --output public-runtime-phase36 --verify-only
cd public-runtime-phase36
..\.venv\Scripts\python.exe -B -m src.public_api --check
..\.venv\Scripts\python.exe -B -m src.public_api --local-port 8019
```

Use a new empty output directory, stop on any error, and keep the final terminal open while using `http://127.0.0.1:8019/`. Verify all pages, direct deep-link loads, browser back/forward, models, table filters, simulations, team comparisons, error and disabled fixture states, viewport widths and keyboard navigation. The 15-page layout, full regression and Linux CI are unverified; publication is blocked until validation and explicit approval.

## Phase 33 - Fixture-linked historical predictions and model performance

v1.3.0 (local release candidate) adds no provider requests, results, credentials, dependencies or databases. The owner selected fixture-linked historical predictions and performance first; completed-result feature use and forecast/result history permission are not confirmed. The existing schedule credential, domain, request pacing and in-memory expiry remain unchanged. The approved public display scope does not establish permission for durable result retention or model training from provider data. See [provider terms](https://www.football-data.org/about) and [API policies](https://docs.football-data.org/general/v4/policies.html).

Each fixture from `/api/public/fixtures` now has `archive_link` with two exact archive club names and model snapshot date, or `null` for unknown/ambiguous clubs. Only exact names and previously reviewed UCL/French source aliases are accepted, within the fixture's competition. This is name linkage, not independently verified stable-provider identity reconciliation. No fuzzy matching, cross-league substitution or invented history. The new GET `/api/public/fixture-predict?competition=en&fixture_id=123&observed_at=2027-01-02T12%3A00%3A00Z&mode=standard` accepts only a current fresh observation and a future fixture with distinct linked clubs (the URL is illustrative). An outdated/disabled/waiting/stale/expired observation is 409; missing fixture 404; unknown club, bad identity or mode 422. No user-triggered provider refresh. The response binds all fixture identifiers and archive snapshot metadata to the same ordinary `/api/public/predict` probabilities/explanations. Listed home advantage is assumed, not venue verified. Client validates fixture ID, participants, mode, kickoff and snapshot provenance and hides superseded results. Winner-only removes the draw by conditioning on a decisive regulation-time outcome, not extra time or penalties. The displayed model age is calculated from the archive date, not the fixture cache time.

Model performance is rendered from the same verified archive reports in both hosted and offline modes: per-competition held-out accuracy, training-frequency baseline, accuracy lift, log loss, Brier score, test seasons and sample sizes; selectable calibration bands for three-way and decisive-only tests. Empty bands report no estimate. No retrospective claim is presented as prospective live accuracy. The model weights and source archives remain unchanged. Current-result form/Elo, real-time predictions, live scores, persistent forecast ledgers and settlement remain out of scope. Because domestic archives end in different years, simply appending a recent week would create an invalid chronology. Any later result-updating phase must verify uninterrupted coverage, identities, rights, result finality, state parity and durable storage before claiming live performance.

Local verification: 109 isolated source-only tests passed (including synthetic fixture links for all six competitions in both outcome modes, expired/changed/unknown fixture cases, client response binding and stale-request cancellation), all five targeted Git safety checks passed, and the 35-file isolated runtime package verified (841,205 bytes). The local service returned eight ready checks, `version: 1.3.0`, `fixtures_enabled: false`, and 409 for a fixture prediction with the feed disabled. Browser inspection at 571 CSS pixels showed six performance rows, seven calibration bands, successful mode/competition changes, horizontally scrollable tables without document overflow, and zero captured browser warnings/errors. Live fixture forecasts use mocked schedules in tests; the actual provider-backed Phase 33 flow must be verified after deployment.

### Phase 33 release sequence

```cmd
python -m src.source_release
python -B -m src.public_runtime --output public-runtime-phase33
python -B -m src.public_runtime --verify-only --output public-runtime-phase33
cd public-runtime-phase33
..\.venv\Scripts\python.exe -B -m src.public_api --check
..\.venv\Scripts\python.exe -B -m src.public_api --local-port 8016
```

The local preview is historical/offline and fixture-disabled by design. Test fixture-link paths with synthetic schedules, never move the production credential to the local runtime. Require both exact-commit CI workflows before manually deploying the existing service. Keep the existing authorized configuration and Free plan; verify `/readyz` v1.3.0 with eight historical checks and `fixtures_enabled: true`, cache freshness, actual fixture-linked standard/conditional predictions and unknown-club/stale handling. A public deployment is not implied by this candidate. Do not expose tokens, provider raw responses, or credentials in Git or chat.

## Phase 32 - Domestic season intelligence and upcoming fixture feed

The owner confirmed provider-domain registration and public display permission for `https://footbot-historical.onrender.com`. This is an owner attestation, not independent confirmation of the provider account or plan. The current historical service is deployed at that address (v1.1.0, commit `8ce9de6`); [source CI](https://github.com/arnavVerma17/Footbot/actions/runs/53155440089) and [runtime CI](https://github.com/arnavVerma17/Footbot/actions/runs/53155439934) passed. Hosted browser checks verified all six competitions in both inference modes, seven readiness checks, and denied private routes. Render Free startup took about 80 seconds.

Phase 32 prepares v1.2.0: the same six models, plus 24 domestic completed season views from 8,602 verified public results, including result-derived standings, win/draw rates, home/away PPG and last-five season results. Standings use points, goal difference and goals scored, with shared ranks on exact ties; missing sanctions/official tie-breakers are explicitly disclosed. `/api/public/league-season?competition=en&season=2024-25` exposes the same verified season data as the offline/hosted archive. No underlying model coefficients or training inputs change.

Local validation: 25 focused tests passed, followed by all 108 isolated source-only tests and all five targeted Git safety checks. The generated runtime package passed exact verification (35 files, 825,648 bytes), and the loopback server completed application startup on port 8015. JavaScript syntax and automated browser-contract tests passed. After commit `75865b7`, [source CI](https://github.com/arnavVerma17/Footbot/actions/runs/53178668064) and [runtime CI](https://github.com/arnavVerma17/Footbot/actions/runs/53178667939) passed. Production v1.2.0's `/readyz` and domestic API were verified. After the owner configured the dedicated token in Render, the fixture endpoint reported six fresh competition snapshots and 59 matches (PL 20, La Liga 10, Serie A 20, Ligue 1 9; UCL and Bundesliga 0) as of 1 January 2027, UTC. The hosted UI displayed the cached Premier League rows; no runtime error log entries were returned during the post-deploy check. This is not an ongoing availability or current-form guarantee.

`src/public_fixtures.py` adds a separate upcoming-fixture cache, not a live predictor. It is disabled by default including local previews and Pages. It can run only on the exact authorized Render hostname, with `FOOTBOT_PUBLIC_FIXTURES_ENABLED=true` and a dedicated `FOOTBOT_PUBLIC_FIXTURES_TOKEN`; private `FOOTBALL_DATA_TOKEN`/pipeline settings remain forbidden. The worker reads only the six fixed competition match endpoints over HTTPS, paces requests two seconds apart, waits at least 15 minutes between cycles, stops the cycle on HTTP 429 (respecting numeric Retry-After), caps raw bodies and rows, checks competition and response counts, and projects only upcoming scheduled/timed club matchups. No redirect, user-supplied URL, forced refresh, live score, raw response retention, persistent cache, external browser call or identity/forecast integration is permitted. Each competition reports fresh, stale, unavailable, waiting, expired or disabled independently. Expired (one hour) and past fixtures are hidden; the client can only re-read the cache. Provider names are rendered as text. The model readiness `live: false` remains intentional; `fixtures_enabled` reports the separate opt-in. A failed fixture fetch must not take historical predictions offline.

Provider references checked for the candidate: [terms and attribution](https://www.football-data.org/about), [rate limits](https://docs.football-data.org/general/v4/policies.html), and [competition match endpoint](https://docs.football-data.org/general/v4/competition.html). Confirm active subscription scope for all six competitions before enabling. The free-plan server can sleep, so scheduled refreshes are best-effort when awake. The system is deliberately not a durable scheduler or prospective forecasting platform. Stop provider display and remove the credential if permission/subscription ends. Do not reuse previously chat-exposed keys; rotate and configure a new authorized key directly in the Render dashboard, never in Git, chat, command history or a browser bundle.

### Phase 32 release sequence

```cmd
python -m src.source_release
python -B -m src.public_runtime --output public-runtime-phase32
python -B -m src.public_runtime --verify-only --output public-runtime-phase32
cd public-runtime-phase32
..\.venv\Scripts\python.exe -B -m src.public_api --check
..\.venv\Scripts\python.exe -B -m src.public_api --local-port 8015
```

The new port allows the old 8014 preview to continue untouched. At `http://127.0.0.1:8015/readyz`, expect v1.2.0, eight historical checks, `live: false`, and `fixtures_enabled: false`. Verify all domestic season and club controls, offline and hosted UI, and the fixture-disabled message. Keep the previous deployment serving until source CI and Linux runtime CI both pass for the reviewed commit. After manually deploying that commit to the existing Free service, verify `/readyz`, prediction and league-season responses, and `/api/public/fixtures` disabled state/denials. Only then use the Render Environment dashboard to set both new fixture variables in one saved configuration (existing `PYTHON_VERSION` unchanged); do not expose or paste the token into chat. Deploy/restart, check readiness, allow the paced first refresh to complete, and inspect `/api/public/fixtures` for all six coverage states. Confirm attribution, timestamps, genuine provider responses, and no credentials/raw data in UI or logs. If any provider scope/authorization or real response validation fails, remove both fixture variables and redeploy historical-only. No Phase 32 deployment or provider-secret configuration is implied by local tests.

## Phase 30: historical release design (deployment completed in Phase 31)

The owner chose a historical portfolio demo first. This is a separate FastAPI application backed by the same six CC0-only models and archive as the offline Pages showcase. The original `app.py`, local provider integration, private prepared artifacts, live ledger, scheduler, tournament and other advanced private workspaces remain local. They are **not** made public by this service.

**Phase 29 evidence:** owner verified 98 isolated source tests, the Git safety inventory, commit `62f6580`, and seven startup checks on `/readyz` (version 1.0.0, `live: false`).

**Phase 30 evidence:** the generated 34-file `public-runtime-phase30` package passed exact source verification (798,124 bytes). The local isolated package preflight with the existing Python environment returned version 1.1.0, `ready: true`, `live: false`, seven checks and seven UI files. The owner ran all 102 source-only tests successfully and the targeted Git safety checks passed. After restarting the Phase 30 server, browser QA verified actual FastAPI inference on all six competitions in both outcome modes (12 combinations), integer-display probability sums of 100%, five explanation effects and two matchup profiles per prediction, neutral-venue swap symmetry, and identical-team rejection. At the tested mobile width (375 CSS pixels of usable document space), the document and prediction section did not overflow; no browser warnings/errors were observed. The automated DOM lifecycle regression covers failed, superseded and retried requests. The separate Linux runtime CI audit and actual public deployment remain pending. No live-provider access is included.

## Phase 35 - Tactical scenarios, tournament lab and retrospective monitoring

Public API v1.5.0 packages `src/public_scenarios.py` with the same verified historical data and no additional installed packages. It serves a separate eight-file hosted UI bundle and four exact read-only routes:

| Route | Parameters |
| --- | --- |
| `/api/public/score-scenario` | competition, home, away; optional neutral, home_intensity, away_intensity (80/90/100/110/120) |
| `/api/public/knockout` | comma-separated distinct 4/8/16 club indices in the snapshot-specific sorted UCL list, snapshot SHA; optional trials (250/500/1000), seed (unsigned 32-bit) |
| `/api/public/league-simulation` | season (verified modern-format archive), snapshot SHA; optional trials, seed as above |
| `/api/public/monitoring` | competition |

Scoreline probabilities are independent Poisson distributions, computed on 0–16 goals and renormalized; the chronological evaluation separately uses the exact observed joint-score log probability and mean absolute goal error. The goal-rate heuristic uses a trailing 12-match form, eight pseudo-matches of competition prior, non-neutral scoring-share shrinkage and bounded rates (0.15–5). Test-day state excludes all results on that date. It does not use current players, injuries or shot-level xG. Intensity controls are explained as hypothetical multipliers only. The knockout simulation combines Poisson aggregate and extra-time probabilities before sampling seeded trials; its sample bracket is one trial, not a forecast of exact scorelines. The league-stage simulation freezes all model input data before the selected season, then uses its fixture identities without target-season scores and reports top-8/play-off/elimination shares (simplified tiebreaks). Bounded trials are Monte Carlo estimates, not exact probabilities. A dedicated 20-global/12-peer per-minute simulation budget, overall API limits, read-only route allowlist, exact snapshot binding, bounded query/data values and stale-response cancellation remain in force.

The historical monitoring view compares fixed training-reference feature histograms (quartile-derived bucket boundaries; total variation 0 to 1) and per-season held-out model metrics. This is retrospective and sample size is disclosed; no threshold was calibrated for claiming actionable drift. Current team states and provider result history are still deliberately absent.

Local isolated runtime: `python -B -m src.public_runtime --output public-runtime-phase35-r2` (corrected package already packed and exact-byte verified: 41 files, 901,731 bytes). `--check` in that directory passed 11 readiness checks without starting a listener. The owner's offline source regression passed 114 tests and all five targeted Git safety checks. The remaining browser/HTTP preview can be started in a verified egress-isolated environment using `..\.venv\Scripts\python.exe -B -m src.public_api --local-port 8018` from the corrected package directory; stop it when finished. Require both Phase 34/35 browser/HTTP validation, source safety review, exact-commit CI, advisory audit and Free host resource checks before deploying. No credentials, cloud settings, provider requests or private endpoints were changed.

## Phase 34 - Public workstation and model lab

The v1.4.0 candidate builds a workstation skin into the existing seven-file **server** bundle (the Pages bundle remains separate). `src/public_model_lab.py` fits six additional vector-valued gradient-boosted stump models, each with 24 bounded rounds using multiclass softmax residuals, fixed shrinkage and training-feature quantile splits. A logistic/tree probability ensemble is selected from tree weights 0.25/0.5/0.75 on the same earlier validation slice. The validation recommendation compares the original logistic, boosted and ensemble models on three-way log loss, not the test slice. The models use precisely the existing Elo/form features, training/test windows, same-day leakage protection and frozen club states. No external numerical dependency or serialized private-model artifact is loaded. These are **new public-safe equivalents**, not the private XGBoost/Random Forest models or a measured accuracy improvement everywhere.

- `/api/public/predict` now accepts optional `model=logistic|boosted|ensemble` (default logistic); selections and snapshot/version are checked by the browser. All use 32 probability-space feature coalitions, including neutral swap averaging and conditional non-draw inference. `/api/public/model-lab?competition=...` returns only comparison metadata and historical metrics, not fitted tree values or private team states.
- The hosted model selector and Model Lab support both three-way and winner-only views, validation recommendation, held-out sample counts, accuracy, log loss and Brier scores. Existing Performance and linked fixture estimates continue using logistic models to preserve previous contracts; their metrics are not mixed with alternative models. No current-form or prospective accuracy claims.
- The final local exact-runtime candidate was built with `python -B -m src.public_runtime --output public-runtime-phase34-final` and `--verify-only --output public-runtime-phase34-final` (38 files, 858,837 bytes). Start its isolated preview from that directory with `..\.venv\Scripts\python.exe -B -m src.public_api --local-port 8017` only after the unexpected telemetry issue is resolved. Production retains its existing packaging/start command and authorized fixture settings. A nine-check startup gate and explicit alternate-model HTTP smoke tests run in CI. Require exact-commit source/runtime CI and successful resource/readiness verification before updating Render.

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
