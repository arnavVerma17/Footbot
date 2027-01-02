# Footbot v1.19.3 release checklist

**Phase 30 public service gate is separate:** see [PUBLIC_BACKEND.md](PUBLIC_BACKEND.md) for the historical-only runtime package, server-integrated UI, local preflight, exact-commit Linux dependency audit and prospective hosting plan. The prepared-artifact gates below still govern the private app. Do not deploy the private `app.py` or its Docker image as the new public service.

Phase 23 successfully published the source at `875ad20` and passed the GitHub Actions source check. Phase 27 deployed the six-competition [CC0-only static prediction showcase](PUBLIC_SHOWCASE.md) and Phase 28 prepares explainable predictions and matchup analytics. These prepared-artifact and full backend hosting gates are still required before exposing the private prediction server. Static hosting does not remediate its remaining vulnerabilities. Phase 29 targets backend hosting readiness; Phase 30 is the conditional full-stack deployment target.

Phase 22 is **source-only release preparation**, not an announced public deployment. See [source release](SOURCE_RELEASE.md) for the separate source inventory, isolated tests and publication approval gates. Run the following hosting/prepared-artifact commands from the project directory in PowerShell, using the existing Python 3.12 virtual environment and authorized prepared historical artifacts. See [dependency audit](DEPENDENCY_AUDIT.md) for the baseline scan, fixes and unresolved findings.

## 1. Offline validation

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m src.release_check --git-safety
.\.venv\Scripts\python.exe -m src.release_smoke
```

Require all tests and both reports to pass. The HTTP runner launches its own loopback demo, not the long-running application. Neither check certifies actual browser rendering, provider access or production security.

## 2. Fresh private-provider validation

Keep the token in the local ignored `.env.local` or process environment. Never add it to a command history, commit, screenshot, or release artifact. Run the following individually, continuing only if each command succeeds **and** its JSON `pipeline_run.status` is `success`. Pause between requests; obey provider retry/backoff and account limits. A degraded result or error must be diagnosed, not counted as a pass.

```powershell
.\.venv\Scripts\python.exe -m src.live sync --competition Premier_League
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition La_Liga
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Serie_A
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Bundesliga
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Ligue_1
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Champions_League
.\.venv\Scripts\python.exe -m src.live doctor
```

All six competitions have been imported at least once in the owner’s environment. A reviewed canonical-name correction can be previewed with `python -m src.live review-identities --competition La_Liga` and applied with the additional `--apply` flag after stopping the server/worker. It appends a revision and does not refresh data age or resolve missing scores; restart before predicting, and rerun `doctor`. Inspect each audit's coverage, required seasons, freshness and exact identity gaps. Manual sync does not enable automatic prediction recording. Do not use historical results as prospective forecasts; keep all private data and diagnostics local.

## 3. Browser verification

**Observed on the running v1.16.2 Docker demo (30 December 2026):** all nine historical workspaces loaded; Liverpool–Chelsea prediction, Champions League historical dominance view, both 1,000-trial tournament simulations and tactical analysis returned results. Ratings, profile, head-to-head, model and monitoring reports rendered. At 320px and 390px the navigation had its own horizontal scroll and the document width stayed within the client width; at 1440px the document width also fit. The demo hid private navigation and the UCL imported-fixture panel. No console error was observed during the checked interactions. Full accessibility, keyboard, error/empty-state, export download and private local-mode browser verification remain outstanding.

Start `.\.venv\Scripts\python.exe app.py`. Open `http://127.0.0.1:8000/`. Verify each workspace, actual prediction inputs, tournament simulations, keyboard navigation, CSV exports where applicable, and the local data-provider credit. Inspect at desktop and at 390px and 320px mobile widths: all navigation buttons should be reachable, with the nav itself scrollable rather than widening the page. Test loading, errors and empty data. In demo mode confirm private tabs and the UCL imported-fixture panel are absent. Record screenshots only after confirming they contain no private data. Only the interactions recorded above are verified; do not infer the remaining checks passed.

## 4. Local container verification

**Observed in the owner's terminal on 30 December 2026:** `docker build -t footbot:1.16.2 .` finished all 18 build steps. The named `footbot-preview` container ran with its health status `healthy` and loopback-only port `127.0.0.1:8000`; `/readyz` returned `ready:true`, `mode:demo`, `version:1.16.2` and all 13 artifact checks passed. Browser testing used this running container. Inspect the effective runtime user, readonly flag and the private-route HTTP response separately before recording those as verified.

**Phase 20 runtime gate: passed on the owner's terminal (v1.19.0).** The freshly recreated `footbot-preview` container used `footbot:1.19.0`, was healthy, published only `127.0.0.1:8000`, and `python -m src.verify_container` returned `ready: true` with all 19 checks passing. This verifies the current tagged image, non-root process, read-only root, no privileged mode/extra capabilities, no persistent/host mounts or injected provider token, demo mode, all 13 historical artifacts, security headers and historical HTTP availability. The owner's server log independently shows startup completed, the health/readiness/homepage/overview returned HTTP 200, and all seven private/unlisted probes returned HTTP 403. An earlier image-identity failure was resolved by rebuilding and recreating the container; an immediate post-start check failed while it was initializing, then passed once healthy. Browser, advisory, provider and public deployment gates remain separate.

With Docker Desktop running, after successful preparation of authorized historical artifacts and review of data rights:

```powershell
docker build --pull -t footbot:1.19.3 .
docker run --rm --name footbot-preview --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges=true -p 127.0.0.1:8000:8000 footbot:1.19.3
```

Stop any existing server on port 8000 first. Once Docker reports the new container healthy, open a second terminal in the project directory and run:

```powershell
.\.venv\Scripts\python.exe -m src.verify_container
```

This read-only host-side command compares the container against the current tagged image and app version, checks its health, loopback-only port mapping, effective process UID, read-only root, dropped capabilities, no-new-privileges, mounts and absence of a provider token, verifies absence of pip, setuptools/pkg_resources, ensurepip and pytest in the runtime, confirms all 13 artifact readiness checks, and probes historical HTTP access and denied private endpoints (25 checks total for v1.19.3). It exits nonzero if any check fails; it never prints Docker environment variables or HTTP response bodies. Run it on the Docker host, not inside the image. A passing report is local runtime evidence only. Repeat the browser checks separately. Do not push the image or publish the demo merely because a local build passes.

## 5. Phase 21 dependency and security release gates

Review [the fourteen-item audit](SECURITY_AUDIT.md) and [dependency audit](DEPENDENCY_AUDIT.md). The hardened v1.19.0 container passed the owner's 19 runtime checks above but its image scan returned 44 findings (2 critical, 1 high, 13 medium, 28 low). The owner's v1.19.1 and v1.19.2 rescans both found 40 vulnerabilities (2 critical, 2 high, 8 medium, 28 low). The v1.19.2 build and Perl inventory passed; Module::Load and CPAN::Meta::YAML were not found in default search paths, but File::Path was present. The remaining findings are not waived. The patched local pip's vendor inventory still names setuptools 70.3.0; v1.19.3 eliminates the entire unused packaging tools from the serving filesystem rather than altering scanner metadata. It requires a fresh build, runtime check and scan. Use `--pull --no-cache` when explicitly reevaluating available base security updates. Previous detailed browser observations still refer to 1.16.2. Rotate the provider token previously shared outside the local environment; keep the replacement in ignored `.env.local`. Run the targeted Git check. Dependency consistency alone is not a vulnerability scan.

Run the [PyPA pip-audit](https://github.com/pypa/pip-audit) scanner in an isolated temporary environment to avoid changing Footbot's dependencies. These commands require network access to the package and advisory services:

```powershell
$auditEnv = Join-Path $env:TEMP ('footbot-audit-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -m venv $auditEnv
& "$auditEnv\Scripts\python.exe" -m pip install --upgrade -r requirements-bootstrap.txt
& "$auditEnv\Scripts\python.exe" -m pip install pip-audit
$env:PIPAPI_PYTHON_LOCATION = (Resolve-Path .\.venv\Scripts\python.exe).Path
& "$auditEnv\Scripts\python.exe" -m pip_audit --strict --path "$PWD\.venv\Lib\site-packages"
Remove-Item Env:PIPAPI_PYTHON_LOCATION
docker scout cves --exit-code local://footbot:1.19.3
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges=true footbot:1.19.3 python -m src.base_inventory
docker scout recommendations local://footbot:1.19.3
```

For Windows Command Prompt (`cmd.exe`) with the project `.venv` active, use these equivalent commands instead of the PowerShell block:

```cmd
set "FOOTBOT_AUDIT_ENV=%TEMP%\footbot-audit-%RANDOM%-%RANDOM%"
python -m venv "%FOOTBOT_AUDIT_ENV%"
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip install --upgrade -r requirements-bootstrap.txt
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip install pip-audit
set "PIPAPI_PYTHON_LOCATION=%CD%\.venv\Scripts\python.exe"
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip_audit --strict --path "%CD%\.venv\Lib\site-packages"
set "PIPAPI_PYTHON_LOCATION="
docker scout cves --exit-code local://footbot:1.19.3
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges=true footbot:1.19.3 python -m src.base_inventory
docker scout recommendations local://footbot:1.19.3
```

The first audit explicitly targets the installed Windows Python environment; [Docker Scout](https://docs.docker.com/reference/cli/docker/scout/cves) checks the built local Linux image, including its base packages. Confirm the target interpreter and review all findings and skipped packages; scanner errors or ambiguity, missing advisory data, and remaining unfixed findings are **not** passing results. Do not automatically upgrade or ignore findings: review compatibility, rebuild and rerun tests after fixes. Do not upload or publish the container image or raw data to an external service to obtain an audit. If Scout requires an unavailable service or account, keep the image gate pending. The prior reported Perl findings still block public hosting until patched or formally reviewed; source-only release and public hosting are separate decisions.

## 6. Source release and hosting are separate decisions

- Confirm intended use and redistribution permissions for [Football-Data.co.uk historical inputs](https://www.football-data.co.uk/data.php) and [Football-Data.org terms](https://www.football-data.org/about). The historical source describes private use and restrictions on commercial or heavy automated AI training usage; the API terms apply a key to one application. Do not assume free access means unrestricted redistribution, training or hosting. Obtain clarification on the exact training and public demonstration use before expanding downloads or publishing artifacts. The CC0 Champions League archive is separately attributed in its manifest. Do not publish domestic derived data, model artifacts or a hosted image without permission for the intended use. A source-only portfolio release does not grant data-use rights.
- Review the local diff, staged files and targeted Git safety report. Ensure local credentials, SQLite caches, domestic datasets, derived artifacts and model binaries remain excluded. A targeted scan is not a comprehensive security review.
- Commit the tested phase locally. Push only the reviewed source release after the owner explicitly approves it. Hosted deployment is a separate later decision requiring verified data rights, resources, container execution and browser checks.
- Continue gathering actual prospective predictions privately, grouped by version and recording policy. Avoid promising live accuracy on the basis of historical tests.

# Phase 36 public release gate (pending)

**Scope revised:** the user requested a proper multi-page public application rather than the long single-page showcase. v1.6.0 now has 15 allowlisted HTML routes, a domestic league directory and separate league pages, page-specific initialization, team comparisons and archived Elo ratings. Previous Phase 35 evidence below applies to v1.5.0/r3 only. Do not deploy either candidate on the strength of the older passing browser/suite results. The Phase 36 regression and preflight are pending; the latest automated syntax/preflight attempt was blocked by an unexpected external Visual Studio telemetry request. Use the owner's offline procedure in [PUBLIC_BACKEND.md](PUBLIC_BACKEND.md); do not permit or bypass that connection. Validate each route directly, browser back/forward, old shared hash links, mobile navigation, all six team profiles and ratings, fixture-disabled behavior and all existing controls before public release. Current provider-result-derived features and the private pipeline remain excluded.

**Phase 36 source gate update (owner-reported):** `python -m src.source_release` returned `ready: true`, **117 passed in 29.19 s**, 179 source-only candidates (1,956,581 bytes), and all five targeted Git safety checks passed. This supersedes the pending source-regression status above. The exact isolated runtime packaging, new v1.6.0 browser preview, CI and deployment gates remain pending; the external telemetry cause remains unresolved. The report does not certify deployment or comprehensive security.

**Phase 36 functional preview gate passed (owner-started runtime, 2 January 2027):** `http://127.0.0.1:8019/readyz` returned v1.6.0, historical mode, all eleven checks ready and live/fixtures disabled. The serving manifest listed 15 distinct HTML pages and six non-HTML assets; the packed 41 source-file manifest entries matched the working-tree and package SHA-256 hashes, and served `app.js` and `server-prediction.js` hashes matched the packed files. All 15 pages were visited through actual browser navigation. The five domestic league routes showed 20/20/18/20/18 archived standings rows respectively; Premier League season selection and Arsenal search worked. Team intelligence rendered actual server responses for all six competitions (27/27/24/27/26/100 rating rows), rejected same-club comparison, and produced the Real Madrid/Liverpool archived meetings. Predictions succeeded across six competitions, covering three model choices and both outcome modes, with 100% displayed totals and hidden draw cards in decisive mode. Premier League scoreline scenario rendered nine rows and the 120% home-intensity adjustment changed only the selected goal rate. Both maximum-size UCL simulations completed 1,000 trials (16 knockout and 36 league-stage result rows). Model lab rendered three comparisons and six competition performance rows; competition and decisive-mode filters worked. Monitoring rendered three models and five feature-shift metrics. UCL season change and 11 champions rows worked; the fixtures page accurately reported disabled feed with zero fixture rows. Actual browser back/forward and legacy `/#champions` redirection worked. Overview at desktop and 390px, predictor at 390/320px, and Premier League at 320px showed no horizontal document overflow; mobile nav scrolled within its own width. No console warnings or errors were reported in the checked interactions. This is a browser smoke check, not comprehensive keyboard/accessibility testing or production live-provider, concurrency or resource certification. Linux CI, dependency audit, staged review and approved publication/deployment remain outstanding.

The combined Phase 34–35 public candidate is v1.5.0, not the deployed v1.3.0.
Do not publish until the checks below are completed. The existing Render service
and its authorized upcoming-fixture configuration remain unchanged.

- [x] Exact 41-file runtime package and eleven startup checks passed for v1.5.0; JavaScript syntax checked.
- [ ] Resolve the unexpected external Visual Studio telemetry connection before executing the local regression suite or local preview. Read-only inspection found no matching endpoint in tracked application source and a Python virtual environment created with system site packages enabled. On 2 January 2027 the owner disabled VS Code telemetry and closed the editor; the visible settings now report `telemetry.telemetryLevel: off` and no matching IDE process is visible. This does not identify the process responsible or prove that external connections are disabled. The existing Python test network guard is not an operating-system egress controls guarantee. Do not disable sandbox restrictions or allow the unknown transfer. An owner-run, internet-disconnected regression is appropriate because the suite requires no external network or provider access.
- [ ] Re-run the offline source regression for the revised runtime. The owner's preceding `r2` regression passed 114 tests in 28.72 s on 178 candidates and all five targeted Git safety checks. The first combined regression caught a missing fixture model identifier; the common prediction response now derives the identifier from the actual fitted model, preserving the logistic model for fixtures, and the browser validates it even when no model was explicitly selected. Regression assertions cover missing and incorrect identifiers. `public-runtime-phase35-r2` verified (41 files, 901,731 bytes), and its preflight passed all eleven readiness checks (eight served files, 912,194 bytes). The subsequent `public-runtime-phase35-r3` candidate clarifies network failure messages using a shared request adapter and adds a scenario control regression driven by real ASGI payloads. The 41-file r3 package verified (901,886 bytes), JS syntax and the mocked connection failure, recovery and abort contract passed; the new combined regression has not yet run.
- [ ] Inspect the candidate locally at desktop, tablet and 320/390px mobile widths: navigation, both prediction modes, all three classifier variants, six competitions, scoreline controls, max-size knockout and league simulations, model monitoring, stale/malformed response handling, keyboard focus and no horizontal document overflow. Confirm private routes stay denied and no external browser requests are required.
  - The owner approved the look of the corrected preview, then reported nonworking features. Browser inspection of the owner's existing Brave tab reproduced `Failed to fetch` for prediction, tournament and monitoring; a fresh `/readyz` navigation returned connection refused. Thus the page persisted after its loopback backend stopped. This does not establish that every action succeeds once the server is running. Keep the preview server open while testing in an egress-isolated environment and retry after the health endpoint succeeds. The local fixture feed is intentionally disabled. Do not treat visual approval or the disconnected-page diagnosis as an interaction test.
  - **Functional browser smoke gate passed, 2 January 2027:** after the owner restarted the preview, `/readyz` returned v1.5.0, historical mode, all eleven checks ready, live and fixtures disabled. The served build manifest matched the r3 JavaScript assets by SHA-256. Real browser submissions succeeded for all six competitions, covering both prediction modes and all three model choices (not every combination); each displayed probability set totaled 100%, and decisive mode displayed no draw probability. UCL scoreline and tactical adjustment controls returned results; the 16-club knockout and 36-club league stage each completed 1,000 trials; retrospective monitoring rendered all three UCL model rows and five shift metrics. Desktop and 768/390/320px requested viewport widths showed no horizontal document overflow. No console warnings or errors were reported during these interactions. This verifies the checked interactions, not exhaustive keyboard/accessibility, malformed or stale response behavior, live fixture availability or production load. Those checks and the revised source regression remain separate.
- [ ] Review the staged source-only inventory and targeted Git safety results before publication. CI must pass isolated regression, dependency audit, historical runtime, HTTP boundary and the new resource smoke gate. The latter measures Linux process startup time (under 90 s), peak resident memory (at most 384 MiB) and successful maximum-size 1,000-trial simulations (20 s request ceiling each). These deliberately conservative candidate budgets are not measured Render performance or a concurrent-load guarantee. The CI changes have not yet run.
- [ ] Only after validation, publish the reviewed commit and verify the intended version and CI status. Deploy the existing public service only after those gates pass; inspect health, resource metrics, browser behavior and the authorized cached fixtures. Roll back to the last verified version if any production gate fails. Current-result feature updates and prospective forecast storage remain out of scope without explicit rights.
  - Read-only Render confirmation: existing `footbot-historical` is a Free web service backed by the Footbot GitHub `main` branch, automatic deploy disabled, and health check `/readyz`. Keep that service and URL; no new or paid service is needed. Deploy manually only after the exact commit passes CI and the owner approves release.

