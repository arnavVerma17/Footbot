# Footbot

**Football match prediction and analytics engine** — a Python ML project covering Europe's top five domestic leagues and the UEFA Champions League.

Footbot estimates pre-match home-win, draw, and away-win probabilities using chronological match histories. It combines model benchmarking, interactive analytics, tournament simulation, and a prospective prediction ledger in a local FastAPI web application. The separate public portfolio service currently runs six historical competition models and a gated upcoming-fixture cache. Phase 33 adds fixture-linked archive estimates and a historical performance dashboard without collecting provider results. The combined Phase 34–35 local candidate prepares a hosted workstation with three public-safe model choices per competition (logistic, gradient-boosted trees, and ensemble), historical scoreline and hypothetical goal-intensity scenarios, UCL tournament simulations, and retrospective model monitoring. All eleven preflight checks and 114 isolated source tests passed; browser QA and Linux deployment checks remain pending. This candidate is not yet deployed.

**Private application:** 1.19.3 | **Python:** 3.12 | **Live portfolio:** [Footbot full-stack historical lab](https://footbot-historical.onrender.com/) · [Offline GitHub Pages](https://arnavverma17.github.io/Footbot/). Phase 33 (public API v1.3.0) is deployed on Render Free with domestic season analytics, authorized upcoming fixtures, linked historical predictions and performance comparisons. Phase 35 (v1.5.0) is the combined local feature-parity candidate. Model inputs remain historical. The free server may sleep and take over a minute to wake.

## What it can do

**Phase 36 (local v1.6.0 candidate):** The public app now has dedicated URLs for the overview, prediction, five domestic leagues, Champions League, team profiles/Elo/head-to-head, fixtures, tactics, tournaments, model lab and monitoring. This replaces the hosted long-page layout with distinct workspaces; the static GitHub Pages showcase stays separate. No new provider-result permissions or private model artifacts are assumed. The new candidate still requires offline regression, browser and CI verification; it has not been deployed. The Phase 35 browser smoke gate passed on the owner-started r3 preview, but its evidence is not a test of the new Phase 36 interface.

- **Match Lab:** Logistic regression, random forest, XGBoost, calibrated probability ensembles, Poisson score estimates, and head-to-head history.
- **Team analytics:** Elo rankings, team profiles, recent form, and tactical scoreline scenarios.
- **Champions League:** A dedicated model, historical standings, 11 season archives, club ratings, and knockout/league-stage Monte Carlo simulations.
- **Model Lab & monitoring:** Time-based backtests, log loss, Brier score, calibration, class recall, per-league metrics, and distribution-drift analysis.
- **Live Center:** Validated season sync, ratings replay, upcoming fixtures, and immutable pre-kickoff forecasts which are settled against subsequent regulation-time results.
- **Pipeline Monitor:** Opt-in backend scheduling, persistent run history, feed-health diagnostics, provider backoff, and prospective evaluation grouped by exact model version and recording policy.
- **Live validation:** On-demand admission audit across all six competitions, required season coverage, exact provider identity gaps, current-model fingerprints and policy-specific prospective sample progress.
- **Deployment profile:** Isolated historical-only demo, startup inference and fingerprint checks, protected private APIs, and a prepared-artifact Docker build.

## Results

Domestic historical data: **18,011 matches** across 2015/16–2024/25. Models are selected using chronological validation data, not test accuracy.

| Model | Historical test accuracy | Log loss |
| --- | ---: | ---: |
| Training outcome-frequency baseline | 42.55% | 1.07759 |
| Global Hybrid (Phase 4) | 53.71% | 0.97611 |
| Score-only Elo + form (Live Center) | 53.05% | 0.98005 |

Test set: 3,504 matches from 2023/24–2024/25. Lower log loss is better. These are retrospective results, **not** measured live performance. Draw prediction remains difficult. The score-only model is separate because the live provider does not supply the historical shot-statistics features.

The Champions League model uses 1,497 main-tournament matches (2015/16–2025/26) and is evaluated separately.

## Technology

Python, pandas, NumPy, SciPy, scikit-learn, XGBoost, Joblib, FastAPI, Uvicorn, SQLite, HTML/CSS/JavaScript, and pytest.

## Run locally

**Phase 30 public full-stack candidate:** a separately packaged read-only FastAPI service (1.1.0) with server-side six-competition predictions, exact feature explanations and matchup intelligence. Its server UI calls `/api/public/predict` and omits fitted weights/client team states; offline Pages predictions remain separate. Follow [public backend setup](docs/PUBLIC_BACKEND.md) to verify the runtime and launch on `127.0.0.1:8014`. Public Linux dependency audit, exact-commit CI, browser preview and hosting approval are required before deploying. The full private application below remains separate.

The public repository includes source code and attributed CC0 Champions League snapshots. Phase 27 adds separately sourced CC0 domestic result extracts. It deliberately excludes the original restricted domestic raw data, private derived features, trained binaries, local databases, and API credentials. The full private backend requires authorized historical input files and model generation.

### Check the source without private artifacts

Phase 27 deployed six CC0-trained competition models and a winner-only mode conditional on a decisive 90-minute result. Phase 28 adds exact probability-space feature contributions, matchup form/ratings and head-to-head comparisons, model margin, Brier score and historical reliability by probability band. There is no live API or private model artifact. See [Phase 28](docs/PUBLIC_SHOWCASE.md#phase-28--explainable-match-intelligence-local-candidate). Build locally with `python -m src.public_showcase --output public-showcase-phase28` (new or empty output), verify the same folder, then preview on loopback (e.g. port 8013). The manually triggered Pages workflow defaults to build verification without upload; publication requires successful source CI for the exact main commit. The main private prediction application and its hosting gates remain separate.

After installing `requirements-dev.txt`, the source-only release command described in [source release](docs/SOURCE_RELEASE.md) checks a temporary copy containing only allowed Git candidates. It runs a synthetic/CC0-archive test subset without using private datasets, private models or a provider token. The full pytest suite and the prepared Docker build still require authorized local historical artifacts. Run the inventory-only mode first (`python -m src.source_release --inventory-only`). Phase 25's source CI passed 73 tests and the static site was deployed. Phase 26 adds five regression tests, including Python/JavaScript numerical parity (Node.js required for that test). The amended 78-test suite and public deployment passed in Phase 26. Phase 27 adds domestic and winner-only regression coverage.

### Windows PowerShell

```powershell
git clone https://github.com/arnavVerma17/Footbot.git
cd Footbot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Place authorized domestic CSVs in data/raw first (see Data and limitations).
# Recreate domestic datasets, models, and monitoring reports.
.\.venv\Scripts\python.exe run_pipeline.py --all

# Build dedicated Champions League and live-score artifacts.
.\.venv\Scripts\python.exe -m src.ucl.model
.\.venv\Scripts\python.exe -m src.live.model

# Verify and launch.
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe app.py
```

On macOS/Linux, use `python3.12 -m venv .venv` and replace the Windows interpreter path with `.venv/bin/python`.

Open **http://127.0.0.1:8000/**. The local API schema is at **http://127.0.0.1:8000/openapi.json** (the external-script Swagger/ReDoc pages are intentionally disabled). If port 8000 is already in use, stop the old Footbot server before restarting. Initial training may take time. The historical pipeline expects authorized league CSVs in `data/raw/`, named using league codes E0, SP1, I1, D1 and F1 and season codes 1516 through 2425 (for example `E0_1516.csv`). Use the automated downloader only if you have permission under the source terms.

### Optional live data

Register with [Football-data.org](https://www.football-data.org/client/register) and check access to the required seasons. In the same PowerShell session that launches the server:

```powershell
$env:FOOTBALL_DATA_TOKEN = "YOUR_TOKEN"
.\.venv\Scripts\python.exe app.py
```

Never commit the token. For repeat local launches, an optional git-ignored `.env.local` may contain only `FOOTBALL_DATA_TOKEN=YOUR_TOKEN`. Both `python app.py` (including `start_footbot.cmd`) and `python -m src.live ...` load that token if the process environment does not already define it. Other environment settings still need to be exported separately. This is local plaintext configuration, not a production secret store. In Live Center, choose a competition and sync required seasons. Forecasts stay locked when history, mapping, or freshness checks fail. No provider token or live data is bundled.

### Phase 14: optional automatic backend pipeline

Enable the worker in the same PowerShell session as the API server:

```powershell
$env:FOOTBOT_PIPELINE_ENABLED = "true"
$env:FOOTBOT_PIPELINE_INTERVAL_MINUTES = "60"
# Optional: restrict the worker to specific competitions (default: all six).
# $env:FOOTBOT_PIPELINE_COMPETITIONS = "Premier_League,La_Liga,Champions_League"
# Optional: explicitly enable recording of real eligible forecasts.
# $env:FOOTBOT_PIPELINE_AUTO_FORECAST = "true"
# $env:FOOTBOT_PIPELINE_FORECAST_HOURS = "24"
.\.venv\Scripts\python.exe app.py
```

The backend schedules each configured competition every 30–1,440 minutes (default 60), independent of the browser, **only while Footbot's server is running**. It serializes tracked synchronization runs through a SQLite lease, paces scheduled attempts at least 60 seconds apart, persists the next due time, and records success, degraded, failed, or interrupted runs. Failures retry with bounded exponential backoff; HTTP 429 also pauses other tracked competitions, respecting a supported numeric Retry-After hint. An abandoned lease can be recovered after 15 minutes. Manual Live Center/CLI sync participates in the same tracking and rate-limit backoff. This is not an OS service or external task scheduler.

Automatic recording is off by default and only runs after a successful scheduled sync and passing coverage checks. It uses confirmed eligible fixtures **15 minutes to 24 hours before kickoff** by default (upper bound configurable 1–48 hours), caps capture at 20 per run, and retains the existing write-once ledger. Manual synchronization does not auto-record. The worker never retrains or changes model probabilities.

The Pipeline Monitor reports per-competition feed age, last sync, worker heartbeat, next attempt, and recent run results. Prospective scores use only settled, immutable records, grouped by competition, complete model/data/code fingerprints and capture policy. Accuracy, log loss, multiclass Brier score, top-label calibration error and outcome recall are shown beside fixed same-sample references. Results with fewer than 100 settled matches are labeled limited samples; this threshold is not a significance test. No results are invented when the ledger is empty. Manual generation and diagnostic export remain available:

```powershell
.\.venv\Scripts\python.exe -m src.live sync --competition Premier_League
.\.venv\Scripts\python.exe -m src.live status
```

API: `GET /api/pipeline`, `GET /api/pipeline/export`, `POST /api/live/sync`. `FOOTBOT_PIPELINE_ENABLED=false` disables the server worker. The `.env.example` documents configuration but is not loaded automatically; the local launchers optionally read only the provider token from `.env.local`.

### Phase 15: live validation checklist

Visit Pipeline Monitor → **Run local audit** or use the CLI:

```powershell
.\.venv\Scripts\python.exe -m src.live doctor
.\.venv\Scripts\python.exe -m src.live doctor --competition Champions_League
```

The audit checks the current archive/model, required season schedules, cache age, completed-match coverage, and unmapped provider identities (including exact provider IDs). It distinguishes future-only identity gaps from completed-match gaps and reports the exact current model fingerprint. No provider requests, forecast writes, or retraining occur; a configured token is not proof of access. Audit output shows a 100-settled-match descriptive sample target **per competition, model fingerprint, and capture policy/horizon**. The target is not a statistical significance or quality guarantee. Historical holdouts and other model versions do not count.

For genuine validation: (1) configure the provider token locally, (2) run a tracked sync per competition, (3) resolve explicit identity or history gaps without weakening coverage controls, (4) rerun the audit, (5) enable the separately opt-in worker/recording policy if desired, and (6) accumulate settled records for the exact policy. Provider access may be restricted by account plan. Do not upload credentials, private cache, or local databases. Export a local diagnostic JSON using `GET /api/pipeline/readiness/export` (optional `competition` query parameter); the matching inspection endpoint is `GET /api/pipeline/readiness`.

### Phase 16: historical-only deployment profile

Two server modes separate local research from a prospective hosted demonstration. The default `local` profile binds only `127.0.0.1:8000` through the launcher and retains Live Center, Pipeline Monitor and private fixture workflows. `demo` mode exposes historical analytics only; live/fixture/pipeline APIs (including their read/export endpoints), documentation and unknown API routes are denied. A demo never creates the backend pipeline or loads `.env.local`, even if token/scheduler environment variables are present. The demo UI hides local-only tabs. Its analytical API has a process-wide concurrency cap of four, 240 requests per minute, a 16 KiB POST body limit and basic security headers. These are bounded demo protections, not a replacement for a trusted reverse proxy, TLS, production security assessment or edge rate limiting.

Run the offline release checks with prepared artifacts (no provider calls):

```powershell
.\.venv\Scripts\python.exe -m src.release_check --git-safety
```

The preflight exercises all seven domestic model variants and the UCL model, checks the Phase 5/6 fingerprints and historical options. The optional Git check inspects release candidates, index and reachable history for excluded local paths and the configured provider token without printing it. This is a targeted check, not a complete secret scanner. Both app modes expose `GET /healthz` (process alive) and `GET /readyz` (HTTP 200 or 503 using the startup artifact audit). Restart after replacing resources. Neither endpoint certifies live provider access.

To preview the safe historical demo on your computer:

```powershell
$env:FOOTBOT_MODE = "demo"
.\.venv\Scripts\python.exe app.py
# Restore local mode in the terminal after stopping the demo:
Remove-Item Env:FOOTBOT_MODE
```

The Dockerfile is a **prepared-artifact** build, not a fresh-clone training service. First generate the historical dataset and Phase 1–6/UCL artifacts using the setup instructions. With Docker Desktop running, build and preview **locally**:

```powershell
docker build --pull -t footbot:1.19.3 .
docker run --rm --name footbot-preview --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges=true -p 127.0.0.1:8000:8000 footbot:1.19.3
```

The image runs as a non-root user in demo mode with a readiness health check. `.dockerignore` uses a narrow allowlist for historical source and specific prepared artifacts, excluding live databases, `.env.local`, Git metadata, raw domestic CSVs and development requirements. The image installs runtime-only packages and removes build packaging tools from the serving filesystem; use `requirements-dev.txt` for local tests. A fresh clone must regenerate the excluded artifacts **before** the build. Do not push the built image, historical derived datasets, or a hosted service until the relevant data redistribution rights, hosting resource limits and vulnerability findings have been reviewed. See [the dependency audit](docs/DEPENDENCY_AUDIT.md). The container uses port 8000 by default, with `PORT` or `FOOTBOT_PORT` supported in demo mode. No hosted deployment is performed by these commands.

### Phase 17: release candidate

Run the historical release checks locally with prepared artifacts:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m src.release_check --git-safety
.\.venv\Scripts\python.exe -m src.release_smoke
```

The HTTP smoke command starts a temporary loopback demo on an assigned port, probes the historical workspaces and checks blocked private routes. It does not require a provider token, make external requests, or confirm browser rendering. Demo Champions League data now excludes locally imported fixture records and provider configuration. Reviewed, provider-ID-specific identity rules resolve Hull City and admit Coventry City as a new club with neutral initial Elo; prior-day observed matches establish its history. Existing snapshots must be synchronized again to use the rules. A preview using the existing Premier League cache passed coverage without rewriting it. Fresh provider synchronization, actual browser checks, container execution and data-use rights remain separate release gates. See [the release checklist](docs/RELEASE_CHECKLIST.md).

### Phase 18: audited live identity corrections

When the live audit exposes a reviewed provider identity that was previously unmapped, re-syncing with the current code applies the exact competition/ID/name/season mapping. Alternatively, preview the explicit offline correction using the already imported season snapshots. Stop the server/worker before applying revisions and restart it afterwards:

```powershell
.\.venv\Scripts\python.exe -m src.live review-identities --competition La_Liga
.\.venv\Scripts\python.exe -m src.live review-identities --competition La_Liga --apply
.\.venv\Scripts\python.exe -m src.live doctor --competition La_Liga
```

The operation only fills missing canonical names using reviewed rules. It appends a new immutable snapshot linked to its parent SHA-256 and records the rules' code fingerprint, while retaining the original provider observation timestamp, scores, match identifiers and statuses. It neither extends the 48-hour freshness window nor records predictions. Existing canonical names cannot be overwritten, and contradictory identities abort the transaction. The regular coverage audit still applies; Pipeline Monitor's old persisted sync verdict cannot certify a revised snapshot. A future fresh tracked synchronization can establish a new persisted verdict. For an official awarded match with no regulation score, coverage stays blocked pending verified resolution; no score is invented or counted as a played result.

### Phase 19: security audit and local release

See [the 14-point security audit](docs/SECURITY_AUDIT.md) for applicability, concrete file/line evidence, fixes and remaining gates. Both profiles deny unknown routes and unexpected static files, enforce request bounds and JSON schemas, and return defensive HTTP headers. The local profile requires an actual loopback peer, approved Host, and same-origin browser API requests; this is not a multi-user authentication system. The demo has bounded process-wide and per-client budgets, including a lower simulation quota. CSV imports validate a bounded UTF-8 text structure rather than trusting an uploaded filename. No ecommerce or user accounts are present. The targeted Git safety scan is improved but is not an exhaustive secret or dependency scan. Rebuild and verify the corrected image before release and rotate any credentials previously shared outside the local environment.

## Architecture

```mermaid
flowchart LR
    A[Authorized historical inputs] --> B[Validation and cleaning]
    B --> C[Pre-match features]
    C --> D[Chronological training and calibration]
    D --> E[Frozen models]
    E --> F[FastAPI historical endpoints]
    F --> G[Local dashboard]
    F --> H[Historical-only demo]
    I[Optional live provider] --> J[Validated SQLite snapshots]
    J --> K[Rating replay]
    K --> L[Write-once prediction ledger]
    L --> M[Regulation-time settlement]
    M --> G
```

| Path | Purpose |
| --- | --- |
| `src/data/` | Acquisition, cleaning, historical refresh |
| `src/features/` | Leakage-aware Elo, form, strength and rolling statistics |
| `src/models/` | Training and calibrated ensembles |
| `src/evaluation/` | Backtests, benchmark reports, drift monitoring |
| `src/ucl/` | Champions League data, forecasts, rankings and simulations |
| `src/fixtures/`, `src/live/` | Provider ingestion, snapshot and prediction ledgers |
| `app.py`, `web/` | FastAPI and browser dashboard |
| `tests/` | Regression, model, validation and API tests |
| [docs/MILESTONES.md](docs/MILESTONES.md) | Detailed Phase 1-22 research and reproducibility notes |
| [docs/SOURCE_RELEASE.md](docs/SOURCE_RELEASE.md) | Source-only publication scope and validation gates |

## Data and limitations

- Domestic historical CSVs: [Football-Data.co.uk](https://www.football-data.co.uk/data.php). The provider states restrictions on use, including certain automated/AI and commercial uses. Obtain permission for your intended use before acquiring, training on, publishing derived data or hosting a demo with those inputs. The source repository excludes those CSVs, derived features, and trained model files.
- Champions League: [OpenFootball Champions League](https://github.com/openfootball/champions-league), CC0-1.0; original source URLs and hashes are recorded in [the manifest](data/ucl/raw/manifest.json).
- Optional current fixtures/results: [Football-data.org](https://www.football-data.org/). Follow its [account and API terms](https://www.football-data.org/client/register), keep your token private, and preserve the visible local attribution.
- No player injury, lineup, tracking, or shot-location data is included. Expected goals are statistical estimates, not event-derived xG.
- This project is a research and educational tool, not a betting system or guaranteed forecast. The local server must not be exposed publicly; the demo profile is a historical-only starting point, not production certification.

## Roadmap

Next: complete the [public showcase](docs/PUBLIC_SHOWCASE.md) offline validation, review its static bundle, and obtain approval before public hosting. The Phase 23 source release and CI passed. Separately, complete the [hosting release checklist](docs/RELEASE_CHECKLIST.md), verify provider access for all six competitions, validate the prepared Docker build and browser experience, and clarify data-use rights. Collect sufficient independently settled prospective forecasts before changing the models or claiming live performance. Neither source-code publication nor hosted deployment is performed by the release checks.
